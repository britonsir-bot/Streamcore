import sqlite3
import tempfile
import unittest
from contextlib import contextmanager


@contextmanager
def sqlite_connection(path):
    con = sqlite3.connect(path)
    try:
        with con:
            yield con
    finally:
        con.close()


from pathlib import Path
from unittest.mock import patch

from crawler_jobs import CrawlerWorker, enqueue_url
from server_core import initialize_db


class PersistentCrawlerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "streamcore.db"
        initialize_db(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_worker_persists_page_and_completes_job(self):
        job_id = enqueue_url(self.db_path, "https://example.com/watch")
        metadata = {
            "url": "https://example.com/watch",
            "canonical_url": "https://example.com/watch",
            "title": "Example Documentary",
            "description": "A test description",
            "thumbnail": "https://example.com/poster.jpg",
            "media_type": "video.other",
            "provider": "example.com",
            "site_name": "Example", "author": "Editorial", "published_at": "2026-01-01",
            "duration_seconds": 91.5, "keywords": "film, science", "language": "en",
            "discovered_links": [],
        }
        worker = CrawlerWorker(self.db_path, interval_seconds=2)
        with patch("crawler_jobs.inspect_public_page", return_value=metadata):
            self.assertTrue(worker.run_once())
        with sqlite_connection(self.db_path) as con:
            job = con.execute("SELECT status,attempts FROM crawl_jobs WHERE id=?", (job_id,)).fetchone()
            page = con.execute("SELECT title,canonical_url,site_name,author,duration_seconds,keywords,language FROM catalogue_pages").fetchone()
        self.assertEqual(job, ("completed", 1))
        self.assertEqual(page, ("Example Documentary", "https://example.com/watch", "Example", "Editorial", 91.5, "film, science", "en"))

    def test_worker_records_failed_job(self):
        job_id = enqueue_url(self.db_path, "https://example.com/broken")
        worker = CrawlerWorker(self.db_path, interval_seconds=2)
        with patch("crawler_jobs.inspect_public_page", side_effect=ValueError("robots disallow")):
            self.assertTrue(worker.run_once())
        with sqlite_connection(self.db_path) as con:
            job = con.execute("SELECT status,error FROM crawl_jobs WHERE id=?", (job_id,)).fetchone()
        self.assertEqual(job[0], "failed")
        self.assertIn("robots disallow", job[1])

    def test_discovery_is_same_origin_depth_and_page_bounded(self):
        with sqlite_connection(self.db_path) as con:
            cur = con.execute(
                "INSERT INTO crawl_sources(url,label,max_depth,max_pages,max_links_per_page,recrawl_interval_hours,next_crawl_at) "
                "VALUES(?,?,?,?,?,?,datetime('now','+1 day'))",
                ("https://example.com/", "Example", 1, 3, 10, 24),
            )
            source_id = cur.lastrowid
        root_job = enqueue_url(self.db_path, "https://example.com/", source_id=source_id)
        metadata = {
            "url": "https://example.com/", "canonical_url": "https://example.com/",
            "title": "Root", "description": "", "discovered_links": [
                "https://example.com/a", "https://example.com/b", "https://evil.example/x",
                "https://example.com/c",
            ],
        }
        worker = CrawlerWorker(self.db_path)
        with patch("crawler_jobs.inspect_public_page", return_value=metadata), \
             patch("crawler_jobs.validate_public_url", side_effect=lambda value: value):
            worker.run_once()
        with sqlite_connection(self.db_path) as con:
            jobs = con.execute(
                "SELECT url,depth FROM crawl_jobs WHERE source_id=? ORDER BY id", (source_id,)
            ).fetchall()
            seen = con.execute(
                "SELECT url,depth FROM crawl_seen_urls WHERE source_id=? ORDER BY url", (source_id,)
            ).fetchall()
            status = con.execute("SELECT status FROM crawl_jobs WHERE id=?", (root_job,)).fetchone()[0]
        self.assertEqual(status, "completed")
        self.assertEqual(len(jobs), 3)  # root plus two children: max_pages=3
        self.assertEqual({row[0] for row in jobs}, {
            "https://example.com/", "https://example.com/a", "https://example.com/b"
        })
        self.assertTrue(all(row[1] == 1 for row in jobs[1:]))
        self.assertEqual(len(seen), 3)

    def test_duplicate_discovery_is_not_queued_twice(self):
        with sqlite_connection(self.db_path) as con:
            source_id = con.execute(
                "INSERT INTO crawl_sources(url,label,max_depth,max_pages,max_links_per_page,recrawl_interval_hours,next_crawl_at) "
                "VALUES(?,?,?,?,?,?,datetime('now','+1 day'))",
                ("https://example.com/", "Example", 2, 20, 20, 24),
            ).lastrowid
        enqueue_url(self.db_path, "https://example.com/", source_id=source_id)
        metadata = {
            "url": "https://example.com/", "canonical_url": "https://example.com/",
            "title": "Root", "description": "",
            "discovered_links": ["https://example.com/a", "https://example.com/a"],
        }
        worker = CrawlerWorker(self.db_path)
        with patch("crawler_jobs.inspect_public_page", return_value=metadata), \
             patch("crawler_jobs.validate_public_url", side_effect=lambda value: value):
            worker.run_once()
        with sqlite_connection(self.db_path) as con:
            count = con.execute(
                "SELECT COUNT(*) FROM crawl_jobs WHERE source_id=? AND url='https://example.com/a'",
                (source_id,),
            ).fetchone()[0]
        self.assertEqual(count, 1)

    def test_due_source_is_scheduled_for_recrawl(self):
        with sqlite_connection(self.db_path) as con:
            source_id = con.execute(
                "INSERT INTO crawl_sources(url,label,max_depth,max_pages,max_links_per_page,recrawl_interval_hours,next_crawl_at) "
                "VALUES(?,?,?,?,?,?,datetime('now','-1 hour'))",
                ("https://example.com/", "Example", 0, 10, 0, 24),
            ).lastrowid
        worker = CrawlerWorker(self.db_path)
        with patch("crawler_jobs.inspect_public_page", return_value={
            "url": "https://example.com/", "canonical_url": "https://example.com/",
            "title": "Root", "description": "", "discovered_links": [],
        }):
            self.assertTrue(worker.run_once())
        with sqlite_connection(self.db_path) as con:
            row = con.execute(
                "SELECT status,depth FROM crawl_jobs WHERE source_id=? ORDER BY id DESC LIMIT 1",
                (source_id,),
            ).fetchone()
            next_at = con.execute(
                "SELECT next_crawl_at FROM crawl_sources WHERE id=?", (source_id,)
            ).fetchone()[0]
        self.assertEqual(row, ("completed", 0))
        self.assertIsNotNone(next_at)

    def test_due_source_refreshes_all_stale_discovered_pages(self):
        with sqlite_connection(self.db_path) as con:
            source_id = con.execute(
                "INSERT INTO crawl_sources(url,label,max_depth,max_pages,max_links_per_page,recrawl_interval_hours,next_crawl_at) "
                "VALUES(?,?,?,?,?,?,datetime('now','-1 hour'))",
                ("https://example.com/", "Example", 2, 20, 10, 24),
            ).lastrowid
            con.execute(
                "INSERT INTO crawl_seen_urls(source_id,url,depth,last_crawled_at) "
                "VALUES(?,?,0,datetime('now','-2 days'))",
                (source_id, "https://example.com/"),
            )
            con.execute(
                "INSERT INTO crawl_seen_urls(source_id,url,depth,last_crawled_at) "
                "VALUES(?,?,1,datetime('now','-2 days'))",
                (source_id, "https://example.com/old-article"),
            )
        worker = CrawlerWorker(self.db_path)
        with patch("crawler_jobs.inspect_public_page", return_value={
            "url": "https://example.com/", "canonical_url": "https://example.com/",
            "title": "Root", "description": "", "discovered_links": [],
        }):
            self.assertTrue(worker.run_once())
        with sqlite_connection(self.db_path) as con:
            child = con.execute(
                "SELECT status,depth FROM crawl_jobs WHERE source_id=? AND url=?",
                (source_id, "https://example.com/old-article"),
            ).fetchone()
            total = con.execute(
                "SELECT COUNT(*) FROM crawl_jobs WHERE source_id=?", (source_id,)
            ).fetchone()[0]
        self.assertEqual(child, ("pending", 1))
        self.assertEqual(total, 2)


if __name__ == "__main__":
    unittest.main()
