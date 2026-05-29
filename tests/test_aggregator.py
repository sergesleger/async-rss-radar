import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
import aiohttp

from src.aggregator import (
    calculate_hash,
    compute_score,
    parse_date,
    process_feed_content,
    fetch_feed,
)

MOCK_RSS_XML = """<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0">
  <channel>
    <title>Mock Tech Feed</title>
    <link>http://example.com</link>
    <description>Mock tech articles</description>
    <item>
      <title>Un article sur Python et asyncio</title>
      <link>http://example.com/article1</link>
      <description>Découvrez les secrets de asyncio pour la performance.</description>
      <pubDate>Fri, 29 May 2026 12:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Security alert in framework</title>
      <link>http://example.com/article2</link>
      <description>A new release fixing a critical security bug.</description>
      <pubDate>Fri, 29 May 2026 14:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


class AsyncContextManagerMock:
    """Mock pour simuler un gestionnaire de contexte asynchrone (async with)."""
    def __init__(self, response_mock):
        self.response_mock = response_mock

    async def __aenter__(self):
        return self.response_mock

    async def __aexit__(self, exc_type, exc, tb):
        pass


class TestAggregator(unittest.IsolatedAsyncioTestCase):
    def test_calculate_hash(self):
        """Vérifie que le hash SHA256 est cohérent et déterministe."""
        h1 = calculate_hash("http://test.com", "Title 1")
        h2 = calculate_hash("http://test.com", "Title 1")
        h3 = calculate_hash("http://test.com", "Title 2")
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, h3)
        self.assertEqual(len(h1), 64)

    def test_compute_score(self):
        """Vérifie le comptage correct des mots-clés correspondants."""
        keywords = ["python", "asyncio", "security"]
        
        score_zero = compute_score("Rust framework update", "Nothing interesting here.", keywords)
        self.assertEqual(score_zero, 0)

        score_two = compute_score(
            "Python performance gains", "Learn how asyncio boosts your Python tasks.", keywords
        )
        self.assertEqual(score_two, 2)

    def test_parse_date_fallback(self):
        """Vérifie que la date retourne une valeur cohérence si non parseable."""
        entry = MagicMock()
        entry.published_parsed = None
        iso_str = parse_date(entry)
        self.assertIsInstance(iso_str, str)
        self.assertTrue(len(iso_str) > 0)

    def test_process_feed_content_parsing(self):
        """Vérifie que le parseur extrait correctement les données XML RSS."""
        keywords = ["python", "asyncio", "security"]
        entries = process_feed_content(MOCK_RSS_XML, "http://mockfeed.com", keywords)

        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["title"], "Un article sur Python et asyncio")
        self.assertEqual(entries[0]["link"], "http://example.com/article1")
        self.assertEqual(entries[0]["score"], 2)
        self.assertEqual(entries[1]["score"], 1)

    @patch("aiohttp.ClientSession.get")
    async def test_fetch_feed_success(self, mock_get):
        """Vérifie le succès d'un téléchargement de flux."""
        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value="xml_data")
        mock_get.return_value = AsyncContextManagerMock(mock_response)

        session = aiohttp.ClientSession()
        semaphore = asyncio.Semaphore(1)
        
        result = await fetch_feed(session, "http://valid-url.com", semaphore)
        self.assertEqual(result, "xml_data")
        await session.close()

    @patch("aiohttp.ClientSession.get")
    async def test_fetch_feed_retry_then_success(self, mock_get):
        """Vérifie le fonctionnement du retry exponentiel sur erreur transitoire."""
        mock_fail = MagicMock()
        mock_fail.status = 500
        
        mock_success = MagicMock()
        mock_success.status = 200
        mock_success.text = AsyncMock(return_value="success_data")

        mock_get.side_effect = [
            AsyncContextManagerMock(mock_fail),
            AsyncContextManagerMock(mock_success),
        ]

        session = aiohttp.ClientSession()
        semaphore = asyncio.Semaphore(1)

        with patch("asyncio.sleep", AsyncMock()) as mock_sleep:
            result = await fetch_feed(session, "http://retry-url.com", semaphore)
            self.assertEqual(result, "success_data")
            mock_sleep.assert_called_once()
        
        await session.close()
