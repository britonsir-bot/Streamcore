import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from server_core import create_app, initialize_db


class MediaApiTests(unittest.TestCase):
    def test_scan_search_and_http_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media_root = root / "media"
            media_root.mkdir()
            video = media_root / "sample.mp4"
            video.write_bytes(b"0123456789abcdef")
            db = root / "data" / "test.db"
            initialize_db(db)
            cfg = {"paths": {"media_roots": [str(media_root)], "thumbnails": "thumbs"},
                   "search": {"online_youtube_enabled": False, "web_search_enabled": False},
                   "crawler": {"enabled": True, "worker_enabled": False}}
            client = TestClient(create_app(cfg, root, db))
            scan = client.post("/api/library/scan")
            self.assertEqual(scan.status_code, 200)
            self.assertEqual(scan.json()["data"]["indexed"], 1)
            library_items = client.get("/api/library/items").json()["data"]["items"]
            self.assertEqual(len(library_items), 1)
            self.assertEqual(library_items[0]["title"], "sample")
            self.assertEqual(library_items[0]["kind"], "local")
            results = client.get("/api/search", params={"q": "sample", "source": "library"}).json()["data"]["results"]
            self.assertEqual(len(results), 1)
            media_id = results[0]["path_id"]
            part = client.get(f"/api/media/{media_id}/file", headers={"Range": "bytes=4-7"})
            self.assertEqual(part.status_code, 206)
            self.assertEqual(part.content, b"4567")
            self.assertEqual(part.headers["content-range"], "bytes 4-7/16")
            suffix = client.get(f"/api/media/{media_id}/file", headers={"Range": "bytes=-4"})
            self.assertEqual(suffix.content, b"cdef")
            self.assertEqual(client.get("/api/crawler/jobs").status_code, 200)
            self.assertEqual(client.get("/api/crawler/sources").json()["data"]["sources"], [])
            self.assertEqual(client.get("/api/catalogue").json()["data"]["items"], [])

    def test_home_feed_and_playback_history_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media_root = root / "media"
            media_root.mkdir()
            video = media_root / "resume.mp4"
            video.write_bytes(b"streamcore-test-video")
            db = root / "data" / "test.db"
            initialize_db(db)
            cfg = {"paths": {"media_roots": [str(media_root)], "thumbnails": "thumbs"},
                   "search": {"online_youtube_enabled": False, "web_search_enabled": False},
                   "crawler": {"enabled": False, "worker_enabled": False}}
            client = TestClient(create_app(cfg, root, db))
            scan = client.post("/api/library/scan")
            self.assertEqual(scan.status_code, 200)
            media_id = client.get("/api/library/items").json()["data"]["items"][0]["id"]

            initial_home = client.get("/api/home").json()["data"]
            self.assertEqual(len(initial_home["recently_added"]), 1)
            self.assertEqual(initial_home["continue_watching"], [])

            saved = client.post("/api/history/progress", json={
                "media_id": media_id, "position_seconds": 125, "duration_seconds": 900,
            })
            self.assertEqual(saved.status_code, 200)
            self.assertFalse(saved.json()["data"]["completed"])

            history = client.get("/api/history").json()["data"]["items"]
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["position_seconds"], 125)
            self.assertEqual(history[0]["title"], "resume")

            home = client.get("/api/home").json()["data"]
            self.assertEqual(home["continue_watching"][0]["position_seconds"], 125)
            detail = client.get(f"/api/media/{media_id}").json()["data"]
            self.assertEqual(detail["position_seconds"], 125)

            completed = client.post("/api/history/progress", json={
                "media_id": media_id, "position_seconds": 880, "duration_seconds": 900,
            })
            self.assertTrue(completed.json()["data"]["completed"])
            self.assertEqual(client.get("/api/home").json()["data"]["continue_watching"], [])

    def test_source_registration_persists_crawl_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "data" / "test.db"
            initialize_db(db)
            cfg = {"paths": {"media_roots": [], "thumbnails": "thumbs"},
                   "search": {"online_youtube_enabled": False, "web_search_enabled": False},
                   "crawler": {"enabled": True, "worker_enabled": False}}
            client = TestClient(create_app(cfg, root, db))
            payload = {
                "url": "https://example.com/",
                "label": "Example",
                "max_depth": 3,
                "max_pages": 75,
                "max_links_per_page": 12,
                "recrawl_interval_hours": 48,
            }
            with patch("crawler.validate_public_url", side_effect=lambda value: value):
                response = client.post("/api/crawler/sources", json=payload)
            self.assertEqual(response.status_code, 200)
            source = client.get("/api/crawler/sources").json()["data"]["sources"][0]
            self.assertEqual(source["max_depth"], 3)
            self.assertEqual(source["max_pages"], 75)
            self.assertEqual(source["max_links_per_page"], 12)
            self.assertEqual(source["recrawl_interval_hours"], 48)
            self.assertIsNotNone(source["next_crawl_at"])
            jobs = client.get("/api/crawler/jobs").json()["data"]["jobs"]
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0]["depth"], 0)

    def test_source_policy_rejects_out_of_range_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "data" / "test.db"
            initialize_db(db)
            cfg = {"paths": {"media_roots": [], "thumbnails": "thumbs"},
                   "crawler": {"enabled": True, "worker_enabled": False}}
            client = TestClient(create_app(cfg, root, db))
            with patch("crawler.validate_public_url", side_effect=lambda value: value):
                response = client.post("/api/crawler/sources", json={
                    "url": "https://example.com/", "max_depth": 99,
                })
            self.assertEqual(response.status_code, 200)
            source = client.get("/api/crawler/sources").json()["data"]["sources"][0]
            self.assertEqual(source["max_depth"], 8)


if __name__ == "__main__":
    unittest.main()
