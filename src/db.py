import os
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Dict, List


def get_db_connection(db_path: str) -> sqlite3.Connection:
    """Crée une connexion SQLite et active le mode WAL."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db(db_path: str = "radar.db") -> None:
    """Initialise le schéma de la base de données et les index."""
    # S'assurer que le dossier parent existe
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

    with get_db_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                feed_url TEXT NOT None,
                title TEXT NOT None,
                link TEXT NOT None,
                published TEXT,
                content_hash TEXT UNIQUE NOT None,
                score INTEGER DEFAULT 0,
                fetched_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        # Création des index pour optimiser la déduplication et les requêtes par date
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_entries_hash ON entries(content_hash);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_entries_published ON entries(published);"
        )
        conn.commit()


def upsert_entries(entries: List[Dict[str, Any]], db_path: str = "radar.db") -> int:
    """Insère des entrées. Déduplication automatique via content_hash unique."""
    if not entries:
        return 0

    inserted_count = 0
    with get_db_connection(db_path) as conn:
        cursor = conn.cursor()
        for entry in entries:
            try:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO entries (
                        feed_url, title, link, published, content_hash, score
                    ) VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    (
                        entry["feed_url"],
                        entry["title"],
                        entry["link"],
                        entry["published"],
                        entry["content_hash"],
                        entry.get("score", 0),
                    ),
                )
                if cursor.rowcount > 0:
                    inserted_count += 1
            except sqlite3.Error:
                # Gérer ou logger les exceptions si besoin, mais continuer l'insertion
                continue
        conn.commit()
    return inserted_count


def get_entries(
    since_hours: int = None, min_score: int = 0, db_path: str = "radar.db"
) -> List[Dict[str, Any]]:
    """Récupère les entrées en appliquant des filtres de date et de score minimum."""
    query = "SELECT * FROM entries WHERE score >= ?"
    params: List[Any] = [min_score]

    if since_hours is not None:
        # Calculer le timestamp ISO8601 pour le filtre SQLite
        cutoff = (datetime.utcnow() - timedelta(hours=since_hours)).isoformat()
        query += " AND (published >= ? OR fetched_at >= ?)"
        params.extend([cutoff, cutoff])

    query += " ORDER BY published DESC, fetched_at DESC"

    with get_db_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
