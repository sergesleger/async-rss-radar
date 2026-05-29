import os
import unittest
from datetime import datetime, timedelta

from src.db import init_db, upsert_entries, get_entries, get_db_connection

TEST_DB = "test_radar.db"


class TestDatabase(unittest.TestCase):
    def setUp(self):
        # S'assurer que la base de test est propre au début
        if os.path.exists(TEST_DB):
            os.remove(TEST_DB)
        init_db(TEST_DB)

    def tearDown(self):
        # Nettoyage après le test
        if os.path.exists(TEST_DB):
            try:
                os.remove(TEST_DB)
                # Supprimer également les fichiers WAL résiduels si existants
                if os.path.exists(TEST_DB + "-wal"):
                    os.remove(TEST_DB + "-wal")
                if os.path.exists(TEST_DB + "-shm"):
                    os.remove(TEST_DB + "-shm")
            except OSError:
                pass

    def test_init_db_creates_table_and_indexes(self):
        """Vérifie que la table et les index sont bien créés."""
        with get_db_connection(TEST_DB) as conn:
            cursor = conn.cursor()
            # Vérifier l'existence de la table entries
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='entries';"
            )
            self.assertIsNotNone(cursor.fetchone())

            # Vérifier l'existence des index
            cursor.execute("SELECT name FROM sqlite_master WHERE type='index';")
            indexes = [row["name"] for row in cursor.fetchall()]
            self.assertTrue(any("idx_entries_hash" in idx for idx in indexes))
            self.assertTrue(any("idx_entries_published" in idx for idx in indexes))

    def test_upsert_entries_inserts_records(self):
        """Vérifie l'insertion de base."""
        entries = [
            {
                "feed_url": "http://example.com/rss",
                "title": "Python 3.12 Release",
                "link": "http://example.com/python-312",
                "published": datetime.utcnow().isoformat(),
                "content_hash": "hash1",
                "score": 2,
            }
        ]
        inserted = upsert_entries(entries, TEST_DB)
        self.assertEqual(inserted, 1)

        db_entries = get_entries(db_path=TEST_DB)
        self.assertEqual(len(db_entries), 1)
        self.assertEqual(db_entries[0]["title"], "Python 3.12 Release")

    def test_upsert_entries_deduplication(self):
        """Vérifie que l'upsert est idempotent et déduplique via content_hash."""
        entries = [
            {
                "feed_url": "http://example.com/rss",
                "title": "Duplicate Post",
                "link": "http://example.com/dup",
                "published": datetime.utcnow().isoformat(),
                "content_hash": "same_hash",
                "score": 1,
            }
        ]
        # Première insertion
        inserted1 = upsert_entries(entries, TEST_DB)
        self.assertEqual(inserted1, 1)

        # Deuxième insertion de la même entrée
        inserted2 = upsert_entries(entries, TEST_DB)
        self.assertEqual(inserted2, 0)  # Doit être ignorée

        # Nombre total en base doit être 1
        db_entries = get_entries(db_path=TEST_DB)
        self.assertEqual(len(db_entries), 1)

    def test_get_entries_score_filtering(self):
        """Vérifie le filtrage par score minimum."""
        entries = [
            {
                "feed_url": "http://example.com/rss",
                "title": "Low Score",
                "link": "http://example.com/low",
                "published": datetime.utcnow().isoformat(),
                "content_hash": "hash_low",
                "score": 1,
            },
            {
                "feed_url": "http://example.com/rss",
                "title": "High Score",
                "link": "http://example.com/high",
                "published": datetime.utcnow().isoformat(),
                "content_hash": "hash_high",
                "score": 5,
            },
        ]
        upsert_entries(entries, TEST_DB)

        # Filtrer avec score >= 3
        high_entries = get_entries(min_score=3, db_path=TEST_DB)
        self.assertEqual(len(high_entries), 1)
        self.assertEqual(high_entries[0]["title"], "High Score")

    def test_get_entries_time_filtering(self):
        """Vérifie le filtrage par ancienneté."""
        now = datetime.utcnow()
        entries = [
            {
                "feed_url": "http://example.com/rss",
                "title": "Old Entry",
                "link": "http://example.com/old",
                "published": (now - timedelta(hours=48)).isoformat(),
                "content_hash": "hash_old",
                "score": 0,
            },
            {
                "feed_url": "http://example.com/rss",
                "title": "Recent Entry",
                "link": "http://example.com/recent",
                "published": (now - timedelta(hours=2)).isoformat(),
                "content_hash": "hash_recent",
                "score": 0,
            },
        ]
        upsert_entries(entries, TEST_DB)

        # Mettre à jour fetched_at de l'ancienne entrée pour simuler une insertion passée
        with get_db_connection(TEST_DB) as conn:
            conn.execute(
                "UPDATE entries SET fetched_at = ? WHERE content_hash = ?",
                ((now - timedelta(hours=48)).strftime("%Y-%m-%d %H:%M:%S"), "hash_old")
            )
            conn.commit()

        # Récupérer uniquement les entrées des dernières 24 heures
        recent_entries = get_entries(since_hours=24, db_path=TEST_DB)
        self.assertEqual(len(recent_entries), 1)
        self.assertEqual(recent_entries[0]["title"], "Recent Entry")
