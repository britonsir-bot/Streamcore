import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from crawler_jobs import CrawlerWorker, enqueue_url
from server_core import initialize_db


class PersistentCrawlerTests(unittest.TestCase):
    def test_worker_persists_page_and_completes_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "streamcore.db"
            initialize_db(db_path)
            job_id = enqueue_url(db_path, "https://example.com/watch")
            metadata = {
                "url": "https://example.com/watch",
                "canonical_url": "https://example.com/watch",
                "title": "Example Documentary",
                "description": "A test description",
                "thumbnail": "https://example.com/poster.jpg",
                "media_type": "video.other",
                "provider": "example.com",
            }
            worker = CrawlerWorker(db_path, interval_seconds=2)
            with patch("crawler_jobs.inspect_public_page", return_value=metadata):
                self.assertTrue(worker.run_once())
            with sqlite3.connect(db_path) as con:
                job = con.execute("SELECT status,attempts FROM crawl_jobs WHERE id=?", (job_id,)).fetchone()
                page = con.execute("SELECT title,canonical_url FROM catalogue_pages").fetchone()
            self.assertEqual(job, ("completed", 1))
            self.assertEqual(page, ("Example Documentary", "https://example.com/watch"))

    def test_worker_records_failed_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "streamcore.db"
            initialize_db(db_path)
            job_id = enqueue_url(db_path, "https://example.com/broken")
            worker = CrawlerWorker(db_path, interval_seconds=2)
            with patch("crawler_jobs.inspect_public_page", side_effect=ValueError("robots disallow")):
                self.assertTrue(worker.run_once())
            with sqlite3.connect(db_path) as con:
                job = con.execute("SELECT status,error FROM crawl_jobs WHERE id=?", (job_id,)).fetchone()
            self.assertEqual(job[0], "failed")
            self.assertIn("robots disallow", job[1])


if __name__ == "__main__":
    unittest.main()
