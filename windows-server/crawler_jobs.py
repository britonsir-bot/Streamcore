from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from urllib.parse import urlsplit

from crawler import inspect_public_page, normalize_crawl_url, url_origin, validate_public_url


class CrawlerWorker:
    """Single-worker durable crawler with bounded same-origin discovery and recrawl scheduling."""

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
        con.execute("PRAGMA foreign_keys=ON")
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
                self._stop.wait(self.interval_seconds)
                continue
            self._stop.wait(1 if worked else self.interval_seconds)

    def _schedule_due_sources(self):
        """Queue every stale known URL for due sources and advance each schedule atomically."""
        con = self._connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            due = con.execute(
                "SELECT id,url,recrawl_interval_hours FROM crawl_sources "
                "WHERE enabled=1 AND next_crawl_at IS NOT NULL AND next_crawl_at<=CURRENT_TIMESTAMP"
            ).fetchall()
            for source in due:
                hours = max(1, min(24 * 365, int(source["recrawl_interval_hours"] or 24)))
                con.execute(
                    "INSERT OR IGNORE INTO crawl_seen_urls(source_id,url,depth) VALUES(?,?,0)",
                    (source["id"], source["url"]),
                )
                stale_urls = con.execute(
                    "SELECT url,depth FROM crawl_seen_urls WHERE source_id=? "
                    "AND (last_crawled_at IS NULL OR last_crawled_at<=datetime('now', ?)) "
                    "ORDER BY depth,url",
                    (source["id"], f"-{hours} hours"),
                ).fetchall()
                for seen in stale_urls:
                    active = con.execute(
                        "SELECT 1 FROM crawl_jobs WHERE source_id=? AND url=? "
                        "AND status IN ('pending','running') LIMIT 1",
                        (source["id"], seen["url"]),
                    ).fetchone()
                    if not active:
                        con.execute(
                            "INSERT INTO crawl_jobs(source_id,url,depth,status,attempts,max_attempts) "
                            "VALUES(?,?,?,'pending',0,?)",
                            (source["id"], seen["url"], seen["depth"], self.max_attempts),
                        )
                        con.execute(
                            "UPDATE crawl_seen_urls SET last_queued_at=CURRENT_TIMESTAMP "
                            "WHERE source_id=? AND url=?",
                            (source["id"], seen["url"]),
                        )
                con.execute(
                    "UPDATE crawl_sources SET next_crawl_at=datetime('now', ?) WHERE id=?",
                    (f"+{hours} hours", source["id"]),
                )
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def run_once(self) -> bool:
        self._schedule_due_sources()
        con = self._connect()
        job = None
        try:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                "UPDATE crawl_jobs SET status='pending', started_at=NULL "
                "WHERE status='running' AND started_at < datetime('now','-15 minutes')"
            )
            job = con.execute(
                "SELECT id,url,source_id,depth,attempts,max_attempts FROM crawl_jobs "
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
            source = None
            source_con = self._connect()
            try:
                if job["source_id"] is not None:
                    source = source_con.execute("SELECT * FROM crawl_sources WHERE id=?", (job["source_id"],)).fetchone()
            finally:
                source_con.close()
            link_limit = int(source["max_links_per_page"]) if source else 0
            metadata = inspect_public_page(job["url"], max_links=link_limit)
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
                if source:
                    con.execute(
                        "UPDATE crawl_sources SET last_crawled_at=CURRENT_TIMESTAMP WHERE id=?",
                        (source["id"],),
                    )
                    con.execute(
                        "UPDATE crawl_seen_urls SET last_crawled_at=CURRENT_TIMESTAMP "
                        "WHERE source_id=? AND url=?",
                        (source["id"], job["url"]),
                    )
                    next_depth = int(job["depth"] or 0) + 1
                    max_depth = max(0, int(source["max_depth"]))
                    max_pages = max(1, int(source["max_pages"]))
                    if next_depth <= max_depth:
                        seen_count = con.execute(
                            "SELECT COUNT(*) FROM crawl_seen_urls WHERE source_id=?", (source["id"],)
                        ).fetchone()[0]
                        remaining = max(0, max_pages - int(seen_count))
                        root_origin = url_origin(source["url"])
                        for discovered in metadata.get("discovered_links", [])[:remaining]:
                            try:
                                candidate = validate_public_url(discovered)
                                if url_origin(candidate) != root_origin:
                                    continue
                            except ValueError:
                                continue
                            cur = con.execute(
                                "INSERT OR IGNORE INTO crawl_seen_urls(source_id,url,depth) VALUES(?,?,?)",
                                (source["id"], candidate, next_depth),
                            )
                            if cur.rowcount:
                                con.execute(
                                    "INSERT INTO crawl_jobs(source_id,url,depth,status,attempts,max_attempts) "
                                    "VALUES(?,?,?,'pending',0,?)",
                                    (source["id"], candidate, next_depth, self.max_attempts),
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


def enqueue_url(db_path: Path, url: str, source_id: int | None = None,
                max_attempts: int = 3, depth: int = 0) -> int:
    normalized = normalize_crawl_url(url)
    con = sqlite3.connect(db_path, timeout=15)
    try:
        con.execute("PRAGMA busy_timeout=15000")
        con.execute("PRAGMA foreign_keys=ON")
        if source_id is not None:
            active = con.execute(
                "SELECT id FROM crawl_jobs WHERE source_id=? AND url=? "
                "AND status IN ('pending','running') ORDER BY id LIMIT 1",
                (source_id, normalized),
            ).fetchone()
            if active:
                return int(active[0])
        cur = con.execute(
            "INSERT INTO crawl_jobs(url,source_id,depth,status,attempts,max_attempts) "
            "VALUES(?,?,?,'pending',0,?)",
            (normalized, source_id, max(0, int(depth)), max_attempts),
        )
        job_id = int(cur.lastrowid)
        if source_id is not None:
            con.execute(
                "INSERT OR IGNORE INTO crawl_seen_urls(source_id,url,depth) VALUES(?,?,?)",
                (source_id, normalized, max(0, int(depth))),
            )
        con.commit()
        return job_id
    finally:
        con.close()
