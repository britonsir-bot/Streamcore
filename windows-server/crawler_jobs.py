from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from crawler import inspect_public_page


class CrawlerWorker:
    """Single-worker persistent SQLite queue for metadata-only crawl jobs."""

    def __init__(self, db_path: Path, interval_seconds: int = 5, max_attempts: int = 3):
        self.db_path = Path(db_path)
        self.interval_seconds = max(2, int(interval_seconds))
        self.max_attempts = max(1, int(max_attempts))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _connect(self):
        con = sqlite3.connect(self.db_path, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=15000")
        return con

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="StreamCore-Crawler", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)

    def _run(self):
        while not self._stop.is_set():
            try:
                worked = self.run_once()
            except Exception:
                # Keep the service alive if SQLite is temporarily unavailable.
                self._stop.wait(self.interval_seconds)
                continue
            self._stop.wait(1 if worked else self.interval_seconds)

    def run_once(self) -> bool:
        con = self._connect()
        job = None
        try:
            con.execute("BEGIN IMMEDIATE")
            # Recover jobs left running by a previous process crash.
            con.execute(
                "UPDATE crawl_jobs SET status='pending', started_at=NULL "
                "WHERE status='running' AND started_at < datetime('now','-15 minutes')"
            )
            job = con.execute(
                "SELECT id,url,source_id,attempts FROM crawl_jobs "
                "WHERE status='pending' OR (status='failed' AND attempts < max_attempts) "
                "ORDER BY id LIMIT 1"
            ).fetchone()
            if not job:
                con.commit()
                return False
            con.execute(
                "UPDATE crawl_jobs SET status='running', attempts=attempts+1, "
                "started_at=CURRENT_TIMESTAMP,error=NULL WHERE id=?",
                (job["id"],),
            )
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

        try:
            metadata = inspect_public_page(job["url"])
            canonical = metadata.get("canonical_url") or metadata["url"]
            con = self._connect()
            try:
                con.execute(
                    """INSERT INTO catalogue_pages
                    (source_id,url,canonical_url,title,description,thumbnail,media_type,provider,
                     site_name,author,published_at,duration_seconds,keywords,language,
                     first_seen,last_seen,last_crawled)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)
                    ON CONFLICT(canonical_url) DO UPDATE SET
                    source_id=excluded.source_id,url=excluded.url,title=excluded.title,
                    description=excluded.description,thumbnail=excluded.thumbnail,
                    media_type=excluded.media_type,provider=excluded.provider,site_name=excluded.site_name,
                    author=excluded.author,published_at=excluded.published_at,
                    duration_seconds=excluded.duration_seconds,keywords=excluded.keywords,
                    language=excluded.language,last_seen=CURRENT_TIMESTAMP,last_crawled=CURRENT_TIMESTAMP""",
                    (job["source_id"], metadata["url"], canonical, metadata["title"],
                     metadata.get("description", ""), metadata.get("thumbnail"),
                     metadata.get("media_type", "website"), metadata.get("provider", ""),
                     metadata.get("site_name", ""), metadata.get("author", ""),
                     metadata.get("published_at"), metadata.get("duration_seconds"),
                     metadata.get("keywords", ""), metadata.get("language", "")),
                )
                con.execute(
                    "UPDATE crawl_jobs SET status='completed',finished_at=CURRENT_TIMESTAMP,error=NULL WHERE id=?",
                    (job["id"],),
                )
                if job["source_id"]:
                    con.execute(
                        "UPDATE crawl_sources SET last_crawled_at=CURRENT_TIMESTAMP WHERE id=?",
                        (job["source_id"],),
                    )
                con.commit()
            finally:
                con.close()
        except Exception as exc:
            con = self._connect()
            try:
                con.execute(
                    "UPDATE crawl_jobs SET status='failed',finished_at=CURRENT_TIMESTAMP,error=? WHERE id=?",
                    (f"{type(exc).__name__}: {exc}"[:1000], job["id"]),
                )
                con.commit()
            finally:
                con.close()
        return True


def enqueue_url(db_path: Path, url: str, source_id: int | None = None, max_attempts: int = 3) -> int:
    con = sqlite3.connect(db_path, timeout=15)
    try:
        con.execute("PRAGMA busy_timeout=15000")
        cur = con.execute(
            "INSERT INTO crawl_jobs(url,source_id,status,attempts,max_attempts) VALUES(?,?,'pending',0,?)",
            (url, source_id, max_attempts),
        )
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()
