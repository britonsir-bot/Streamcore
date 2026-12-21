import tempfile, unittest
from pathlib import Path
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

if __name__ == "__main__":
    unittest.main()
