import argparse
import asyncio
import hashlib
import logging
import os
from datetime import datetime
from typing import Any, Dict, List
import aiohttp
import feedparser

from src.db import init_db, upsert_entries

# Configuration basique des logs
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)


def load_keywords(file_path: str = "keywords.txt") -> List[str]:
    """Charge les mots-clés de pertinence depuis un fichier texte."""
    if not os.path.exists(file_path):
        logger.warning(f"Fichier de mots-clés {file_path} introuvable.")
        return []
    with open(file_path, "r", encoding="utf-8") as f:
        return [line.strip().lower() for line in f if line.strip()]


def load_feeds(file_path: str = "feeds.txt") -> List[str]:
    """Charge les URLs des flux RSS depuis un fichier."""
    if not os.path.exists(file_path):
        logger.error(f"Fichier de flux {file_path} introuvable.")
        return []
    with open(file_path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip() and not line.startswith("#")]


def calculate_hash(link: str, title: str) -> str:
    """Génère un hash SHA256 unique pour dédupliquer les entrées."""
    raw_str = f"{link}{title}"
    return hashlib.sha256(raw_str.encode("utf-8")).hexdigest()


def compute_score(title: str, summary: str, keywords: List[str]) -> int:
    """Calcule un score basé sur l'occurrence des mots-clés dans le titre/résumé."""
    if not keywords:
        return 0
    text = f"{title} {summary}".lower()
    score = 0
    for kw in keywords:
        if kw in text:
            score += 1
    return score


def parse_date(entry: Any) -> str:
    """Parse la date d'une entrée RSS et retourne un format ISO8601 textuel."""
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        try:
            dt = datetime(*entry.published_parsed[:6])
            return dt.isoformat()
        except Exception:
            pass
    return datetime.utcnow().isoformat()


async def fetch_feed(
    session: aiohttp.ClientSession,
    url: str,
    semaphore: asyncio.Semaphore,
    max_retries: int = 3,
) -> str:
    """Télécharge le contenu XML d'un flux avec sémaphore et retry exponentiel."""
    async with semaphore:
        attempt = 0
        backoff = 1.0
        timeout = aiohttp.ClientTimeout(total=10.0)

        while attempt < max_retries:
            try:
                async with session.get(url, timeout=timeout) as response:
                    if response.status == 200:
                        return await response.text()
                    else:
                        logger.warning(
                            f"HTTP {response.status} pour {url} (tentative {attempt+1}/{max_retries})"
                        )
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                logger.warning(
                    f"Erreur de connexion pour {url}: {e} (tentative {attempt+1}/{max_retries})"
                )

            attempt += 1
            if attempt < max_retries:
                await asyncio.sleep(backoff)
                backoff *= 2.0

        logger.error(f"Impossible de récupérer le flux après {max_retries} essais : {url}")
        return ""


def process_feed_content(
    xml_data: str, feed_url: str, keywords: List[str]
) -> List[Dict[str, Any]]:
    """Parse le XML d'un flux et extrait/score les entrées structurées."""
    if not xml_data:
        return []

    parsed = feedparser.parse(xml_data)
    processed_entries = []

    for entry in parsed.entries:
        title = getattr(entry, "title", "No Title")
        link = getattr(entry, "link", "")
        summary = getattr(entry, "summary", "")

        if not link:
            continue

        content_hash = calculate_hash(link, title)
        published = parse_date(entry)
        score = compute_score(title, summary, keywords)

        processed_entries.append(
            {
                "feed_url": feed_url,
                "title": title,
                "link": link,
                "published": published,
                "content_hash": content_hash,
                "score": score,
            }
        )

    return processed_entries


async def fetch_all(feed_urls: List[str], keywords: List[str]) -> List[Dict[str, Any]]:
    """Gère le téléchargement concurrent avec limitation de concurrence (Semaphore 20)."""
    semaphore = asyncio.Semaphore(20)
    all_entries = []

    connector = aiohttp.TCPConnector(ssl=False)
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [fetch_feed(session, url, semaphore) for url in feed_urls]
        xml_results = await asyncio.gather(*tasks)

        for xml_data, url in zip(xml_results, feed_urls):
            entries = process_feed_content(xml_data, url, keywords)
            all_entries.extend(entries)

    return all_entries


def main() -> None:
    parser = argparse.ArgumentParser(description="Async RSS Radar Aggregator CLI")
    parser.add_argument("--feeds", default="feeds.txt", help="Fichier contenant les URLs de flux")
    parser.add_argument("--keywords", default="keywords.txt", help="Fichier contenant les mots-clés")
    parser.add_argument("--db", default="radar.db", help="Fichier SQLite")
    parser.add_argument("--since", default="24h", help="Filtre temporel (ex: 24h, 48h)")
    args = parser.parse_args()

    init_db(args.db)

    feed_urls = load_feeds(args.feeds)
    keywords = load_keywords(args.keywords)

    if not feed_urls:
        logger.error("Aucune URL de flux chargée. Arrêt.")
        return

    logger.info(f"Démarrage de l'agrégation de {len(feed_urls)} flux avec {len(keywords)} mots-clés.")

    entries = asyncio.run(fetch_all(feed_urls, keywords))

    inserted = upsert_entries(entries, args.db)
    logger.info(f"Agrégation terminée. {len(entries)} analysés. {inserted} nouvelles entrées insérées.")


if __name__ == "__main__":
    main()
