from __future__ import annotations
import hashlib, json, mimetypes, shutil, sqlite3, subprocess
from contextlib import contextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from search_engine import deduplicate, search_web, search_youtube
from crawler import inspect_public_page
from crawler_jobs import CrawlerWorker, enqueue_url

SCHEMA = """
CREATE TABLE IF NOT EXISTS media(
 id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
 size INTEGER NOT NULL, mtime REAL NOT NULL, thumbnail TEXT,
 indexed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS media_title_idx ON media(title COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS crawl_sources(id INTEGER PRIMARY KEY,url TEXT NOT NULL UNIQUE,label TEXT NOT NULL DEFAULT '',enabled INTEGER NOT NULL DEFAULT 1,max_depth INTEGER NOT NULL DEFAULT 2,max_pages INTEGER NOT NULL DEFAULT 200,max_links_per_page INTEGER NOT NULL DEFAULT 40,recrawl_interval_hours INTEGER NOT NULL DEFAULT 24,next_crawl_at TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,last_crawled_at TEXT);
CREATE TABLE IF NOT EXISTS crawl_jobs(id INTEGER PRIMARY KEY,source_id INTEGER REFERENCES crawl_sources(id) ON DELETE SET NULL,url TEXT NOT NULL,depth INTEGER NOT NULL DEFAULT 0,parent_url TEXT,status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','running','completed','failed')),attempts INTEGER NOT NULL DEFAULT 0,max_attempts INTEGER NOT NULL DEFAULT 3,error TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP,started_at TEXT,finished_at TEXT);
CREATE INDEX IF NOT EXISTS crawl_jobs_status_idx ON crawl_jobs(status,id);
CREATE TABLE IF NOT EXISTS crawl_seen_urls(id INTEGER PRIMARY KEY,source_id INTEGER NOT NULL REFERENCES crawl_sources(id) ON DELETE CASCADE,url TEXT NOT NULL,depth INTEGER NOT NULL DEFAULT 0,discovered_at TEXT DEFAULT CURRENT_TIMESTAMP,last_queued_at TEXT DEFAULT CURRENT_TIMESTAMP,last_crawled_at TEXT,UNIQUE(source_id,url));
CREATE TABLE IF NOT EXISTS catalogue_pages(id INTEGER PRIMARY KEY,source_id INTEGER REFERENCES crawl_sources(id) ON DELETE SET NULL,url TEXT NOT NULL,canonical_url TEXT NOT NULL UNIQUE,title TEXT NOT NULL,description TEXT NOT NULL DEFAULT '',thumbnail TEXT,media_type TEXT NOT NULL DEFAULT 'website',provider TEXT NOT NULL DEFAULT '',site_name TEXT NOT NULL DEFAULT '',author TEXT NOT NULL DEFAULT '',published_at TEXT,duration_seconds REAL,keywords TEXT NOT NULL DEFAULT '',language TEXT NOT NULL DEFAULT '',first_seen TEXT DEFAULT CURRENT_TIMESTAMP,last_seen TEXT DEFAULT CURRENT_TIMESTAMP,last_crawled TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS catalogue_title_idx ON catalogue_pages(title COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS catalogue_type_idx ON catalogue_pages(media_type);
CREATE TABLE IF NOT EXISTS playback_history(
 id INTEGER PRIMARY KEY, media_id INTEGER NOT NULL UNIQUE REFERENCES media(id) ON DELETE CASCADE,
 position_seconds REAL NOT NULL DEFAULT 0, duration_seconds REAL NOT NULL DEFAULT 0,
 completed INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS playback_history_updated_idx ON playback_history(updated_at DESC);
"""

@contextmanager
def sqlite_connection(path: Path):
    """Commit/rollback a SQLite transaction and always release the file handle."""
    con = sqlite3.connect(path, timeout=15)
    try:
        with con:
            yield con
    finally:
        con.close()


def initialize_db(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite_connection(path) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
        # Forward-compatible migration for databases created by earlier V6 builds.
        columns = {row[1] for row in con.execute("PRAGMA table_info(catalogue_pages)")}
        migrations = {
            "site_name": "TEXT NOT NULL DEFAULT ''",
            "author": "TEXT NOT NULL DEFAULT ''",
            "published_at": "TEXT",
            "duration_seconds": "REAL",
            "keywords": "TEXT NOT NULL DEFAULT ''",
            "language": "TEXT NOT NULL DEFAULT ''",
        }
        for name, declaration in migrations.items():
            if name not in columns:
                con.execute(f"ALTER TABLE catalogue_pages ADD COLUMN {name} {declaration}")
        source_columns = {row[1] for row in con.execute("PRAGMA table_info(crawl_sources)")}
        source_migrations = {
            "max_depth": "INTEGER NOT NULL DEFAULT 2",
            "max_pages": "INTEGER NOT NULL DEFAULT 200",
            "max_links_per_page": "INTEGER NOT NULL DEFAULT 40",
            "recrawl_interval_hours": "INTEGER NOT NULL DEFAULT 24",
            "next_crawl_at": "TEXT",
        }
        for name, declaration in source_migrations.items():
            if name not in source_columns:
                con.execute(f"ALTER TABLE crawl_sources ADD COLUMN {name} {declaration}")
        job_columns = {row[1] for row in con.execute("PRAGMA table_info(crawl_jobs)")}
        if "depth" not in job_columns:
            con.execute("ALTER TABLE crawl_jobs ADD COLUMN depth INTEGER NOT NULL DEFAULT 0")
        if "parent_url" not in job_columns:
            con.execute("ALTER TABLE crawl_jobs ADD COLUMN parent_url TEXT")
        con.execute("""CREATE TABLE IF NOT EXISTS crawl_seen_urls(
            id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES crawl_sources(id) ON DELETE CASCADE,
            url TEXT NOT NULL, depth INTEGER NOT NULL DEFAULT 0, discovered_at TEXT DEFAULT CURRENT_TIMESTAMP,
            last_queued_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(source_id,url))""")
        seen_columns = {row[1] for row in con.execute("PRAGMA table_info(crawl_seen_urls)")}
        if "last_crawled_at" not in seen_columns:
            con.execute("ALTER TABLE crawl_seen_urls ADD COLUMN last_crawled_at TEXT")
        con.execute("CREATE INDEX IF NOT EXISTS crawl_seen_source_idx ON crawl_seen_urls(source_id,depth)")

def find_vlc(configured="auto"):
    candidates = []
    if configured and configured.lower() != "auto": candidates.append(configured)
    found = shutil.which("vlc.exe")
    if found: candidates.append(found)
    candidates += [r"C:\\Program Files\\VideoLAN\\VLC\\vlc.exe",
                   r"C:\\Program Files (x86)\\VideoLAN\\VLC\\vlc.exe"]
    for item in candidates:
        if Path(item).is_file(): return str(Path(item))
    return None

def create_app(cfg, root: Path, db_path: Path):
    api = FastAPI(title="StreamCore Media Server", version="6.0.0")
    crawl_cfg = cfg.get("crawler", {})
    crawler_worker = CrawlerWorker(db_path, interval_seconds=crawl_cfg.get("poll_seconds", 5),
                                   max_attempts=crawl_cfg.get("max_attempts", 3))

    @api.on_event("startup")
    def start_crawler_worker():
        if crawl_cfg.get("enabled", True) and crawl_cfg.get("worker_enabled", True):
            crawler_worker.start()

    @api.on_event("shutdown")
    def stop_crawler_worker():
        crawler_worker.stop()
    roots = [Path(p).expanduser().resolve() for p in cfg.get("paths", {}).get("media_roots", [])]
    thumbs = (root / cfg.get("paths", {}).get("thumbnails", "data/thumbnails")).resolve()
    thumbs.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")

    @contextmanager
    def db():
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def safe_media_path(raw):
        path = Path(raw).resolve()
        if not any(path == r or r in path.parents for r in roots) or not path.is_file():
            raise HTTPException(403, "Media path is outside configured roots")
        return path

    @api.get("/api/health")
    def health():
        return {"ok": True, "data": {"service": "StreamCore Media Server", "version": "6.0.0"}}

    @api.get("/api/config")
    def public_config():
        return {"ok": True, "data": {"online_search": True, "search_engine": "DDGS native Python metasearch",
                                     "youtube_enabled": bool(cfg.get("search", {}).get("online_youtube_enabled", True)),
                                     "media_roots_count": len(roots)}}

    @api.get("/api/library/items")
    def library_items(limit: int = 100, offset: int = 0):
        limit = max(1, min(limit, 200))
        offset = max(0, offset)
        with db() as con:
            rows = con.execute(
                "SELECT id,title,size,mtime,thumbnail,indexed_at FROM media ORDER BY indexed_at DESC,id DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["kind"] = "local"
            item["path_id"] = item["id"]
            item["thumbnail"] = ("/api/thumbnails/" + item["thumbnail"]) if item.get("thumbnail") else None
            items.append(item)
        return {"ok": True, "data": {"items": items}}

    @api.post("/api/library/scan")
    def scan():
        if not roots:
            return {"ok": True, "data": {"indexed": 0, "message": "Add folders to paths.media_roots in config.yaml first."}}
        count = 0
        allowed = {".mp4",".mkv",".avi",".mov",".webm",".m4v",".mp3",".flac",".wav",".m4a"}
        with db() as con:
            for folder in roots:
                if not folder.is_dir(): continue
                for path in folder.rglob("*"):
                    try:
                        if not path.is_file() or path.suffix.lower() not in allowed: continue
                        resolved = path.resolve()
                        if not any(resolved == r or r in resolved.parents for r in roots): continue
                        stat = resolved.stat()
                        thumb_name = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest() + ".jpg"
                        thumb_path = thumbs / thumb_name
                        thumb_rel = thumb_name if thumb_path.is_file() else None
                        if ffmpeg and resolved.suffix.lower() not in {".mp3",".flac",".wav",".m4a"} and not thumb_path.exists():
                            try:
                                subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-ss","00:00:08",
                                    "-i",str(resolved),"-frames:v","1","-vf","scale=480:-2","-y",str(thumb_path)],
                                    capture_output=True,timeout=25,check=False)
                                if thumb_path.is_file(): thumb_rel = thumb_name
                            except (subprocess.TimeoutExpired, OSError): pass
                        con.execute("""INSERT INTO media(path,title,size,mtime,thumbnail) VALUES(?,?,?,?,?)
                            ON CONFLICT(path) DO UPDATE SET title=excluded.title,size=excluded.size,
                            mtime=excluded.mtime,thumbnail=excluded.thumbnail""",
                            (str(resolved), resolved.stem, stat.st_size, stat.st_mtime, thumb_rel))
                        count += 1
                    except OSError: continue
        return {"ok": True, "data": {"indexed": count, "thumbnail_extraction": bool(ffmpeg)}}

    @api.get("/api/thumbnails/{name}")
    def thumbnail(name: str):
        if Path(name).name != name or not name.endswith(".jpg"):
            raise HTTPException(400, "Invalid thumbnail name")
        path = (thumbs / name).resolve()
        if path.parent != thumbs or not path.is_file(): raise HTTPException(404, "Thumbnail not found")
        return FileResponse(path, media_type="image/jpeg")

    @api.get("/api/home")
    def home_feed():
        with db() as con:
            recent = con.execute(
                "SELECT id,title,size,mtime,thumbnail,indexed_at FROM media ORDER BY indexed_at DESC,id DESC LIMIT 12"
            ).fetchall()
            resume = con.execute(
                "SELECT m.id,m.title,m.size,m.mtime,m.thumbnail,m.indexed_at,h.position_seconds,h.duration_seconds,h.updated_at "
                "FROM playback_history h JOIN media m ON m.id=h.media_id "
                "WHERE h.completed=0 AND h.position_seconds>0 ORDER BY h.updated_at DESC LIMIT 12"
            ).fetchall()
            discovered = con.execute(
                "SELECT id,url,title,description,thumbnail,media_type,provider,site_name,last_crawled "
                "FROM catalogue_pages ORDER BY last_crawled DESC LIMIT 12"
            ).fetchall()
        def local_item(row):
            item = dict(row)
            item["kind"] = "local"
            item["path_id"] = item["id"]
            item["thumbnail"] = ("/api/thumbnails/" + item["thumbnail"]) if item.get("thumbnail") else None
            return item
        return {"ok": True, "data": {
            "continue_watching": [local_item(row) for row in resume],
            "recently_added": [local_item(row) for row in recent],
            "recently_discovered": [dict(row) for row in discovered],
        }}

    @api.get("/api/history")
    def playback_history(limit: int = 100, offset: int = 0):
        limit = max(1, min(limit, 200))
        offset = max(0, offset)
        with db() as con:
            rows = con.execute(
                "SELECT m.id,m.title,m.size,m.thumbnail,h.position_seconds,h.duration_seconds,h.completed,h.updated_at "
                "FROM playback_history h JOIN media m ON m.id=h.media_id ORDER BY h.updated_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["thumbnail"] = ("/api/thumbnails/" + item["thumbnail"]) if item.get("thumbnail") else None
            item["kind"] = "local"
            item["path_id"] = item["id"]
            items.append(item)
        return {"ok": True, "data": {"items": items}}

    @api.post("/api/history/progress")
    def save_playback_progress(payload: dict):
        try:
            media_id = int(payload.get("media_id"))
            position = max(0.0, float(payload.get("position_seconds", 0)))
            duration = max(0.0, float(payload.get("duration_seconds", 0)))
        except (TypeError, ValueError):
            raise HTTPException(400, "media_id, position_seconds and duration_seconds must be numeric.")
        with db() as con:
            exists = con.execute("SELECT id FROM media WHERE id=?", (media_id,)).fetchone()
            if not exists:
                raise HTTPException(404, "Media not found.")
            completed = int(duration > 0 and position >= duration * 0.95)
            con.execute(
                "INSERT INTO playback_history(media_id,position_seconds,duration_seconds,completed,updated_at) "
                "VALUES(?,?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(media_id) DO UPDATE SET "
                "position_seconds=excluded.position_seconds,duration_seconds=excluded.duration_seconds,"
                "completed=excluded.completed,updated_at=CURRENT_TIMESTAMP",
                (media_id, position, duration, completed),
            )
        return {"ok": True, "data": {"media_id": media_id, "position_seconds": position,
                                      "duration_seconds": duration, "completed": bool(completed)}}

    @api.get("/api/providers")
    def providers():
        return {"ok": True, "data": {"providers": [
            {"id": "local", "name": "Local library", "enabled": True},
            {"id": "ddgs", "name": "Web metasearch", "enabled": bool(cfg.get("search", {}).get("web_search_enabled", True))},
            {"id": "youtube", "name": "YouTube", "enabled": bool(cfg.get("search", {}).get("online_youtube_enabled", True))},
            {"id": "crawler", "name": "Public-page metadata crawler", "enabled": bool(cfg.get("crawler", {}).get("enabled", True))},
        ]}}

    @api.get("/api/search")
    def search(request: Request, q: str = Query(min_length=1), source: str = "all", type: str = "all", limit: int = 24):
        limit = max(1, min(limit, 48))
        results = []
        warnings = []
        base = str(request.base_url).rstrip("/")
        if source in ("all", "library"):
            with db() as con:
                rows = con.execute("SELECT id,title,path,size,thumbnail FROM media WHERE title LIKE ? ORDER BY title LIMIT ?", ("%" + q + "%", limit)).fetchall()
                for row in rows:
                    p = Path(row["path"])
                    results.append({"id": "local:" + str(row["id"]), "title": row["title"], "source": "Local library",
                        "kind": "local", "provider": "local",
                        "thumbnail": base + "/api/thumbnails/" + row["thumbnail"] if row["thumbnail"] else None,
                        "duration": None, "size": row["size"], "playable": p.is_file(),
                        "playback_method": "local_stream", "path_id": row["id"], "web_url": None, "description": ""})
        if source in ("all", "web", "video", "news"):
            with db() as con:
                pages = con.execute(
                    "SELECT id,url,title,description,thumbnail,media_type,provider,site_name,author,published_at,duration_seconds,keywords,language FROM catalogue_pages "
                    "WHERE title LIKE ? OR description LIKE ? ORDER BY last_crawled DESC LIMIT ?",
                    ("%" + q + "%", "%" + q + "%", limit),
                ).fetchall()
                for page in pages:
                    results.append({
                        "id": "catalogue:" + str(page["id"]), "title": page["title"],
                        "source": page["provider"] or "Crawled catalogue",
                        "kind": "video" if "video" in (page["media_type"] or "").lower() else "web",
                        "provider": "catalogue", "thumbnail": page["thumbnail"],
                        "site_name": page["site_name"], "author": page["author"],
                        "published_at": page["published_at"], "duration": page["duration_seconds"],
                        "keywords": page["keywords"], "language": page["language"],
                        "web_url": page["url"], "description": page["description"],
                        "playable": False, "playback_method": "external", "catalogue_id": page["id"],
                    })
        if source in ("all", "web", "video", "image", "news") and cfg.get("search", {}).get("web_search_enabled", True):
            category = type if type in {"text", "video", "image", "news"} else (source if source in {"video", "image", "news"} else "text")
            web_results, web_warnings = search_web(q, category, limit)
            results.extend(web_results)
            warnings.extend(web_warnings)
        if source in ("all", "youtube", "video") and type in ("all", "video") and cfg.get("search", {}).get("online_youtube_enabled", True):
            yt_results, yt_warnings = search_youtube(q, limit)
            results.extend(yt_results)
            warnings.extend(yt_warnings)
        results = deduplicate(results)[:limit * 3]
        return {"ok": True, "data": {"query": q, "type": type, "results": results, "count": len(results), "warnings": warnings}}

    @api.get("/api/crawler/sources")
    def crawler_sources():
        with db() as con:
            rows = con.execute("SELECT s.*, (SELECT COUNT(*) FROM crawl_jobs j WHERE j.source_id=s.id) AS job_count FROM crawl_sources s ORDER BY s.id DESC").fetchall()
        return {"ok": True, "data": {"sources": [dict(row) for row in rows]}}

    @api.post("/api/crawler/sources")
    def add_crawler_source(payload: dict):
        if not crawl_cfg.get("enabled", True):
            raise HTTPException(503, "Crawler is disabled in config.yaml.")
        url = str(payload.get("url", "")).strip()
        label = str(payload.get("label", "")).strip()[:160]
        if not url:
            raise HTTPException(400, "A source URL is required.")
        try:
            from crawler import validate_public_url
            url = validate_public_url(url)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        try:
            max_depth = max(0, min(8, int(payload.get("max_depth", crawl_cfg.get("max_depth", 2)))))
            max_pages = max(1, min(10000, int(payload.get("max_pages", crawl_cfg.get("max_pages_per_source", 200)))))
            max_links = max(0, min(200, int(payload.get("max_links_per_page", crawl_cfg.get("max_links_per_page", 40)))))
            recrawl_hours = max(1, min(8760, int(payload.get("recrawl_interval_hours", crawl_cfg.get("recrawl_interval_hours", 24)))))
        except (TypeError, ValueError):
            raise HTTPException(400, "Crawl policy values must be valid integers.")
        with db() as con:
            existing = con.execute("SELECT id FROM crawl_sources WHERE url=?", (url,)).fetchone()
            if existing:
                source_id = int(existing["id"])
                con.execute(
                    "UPDATE crawl_sources SET label=?,max_depth=?,max_pages=?,max_links_per_page=?,recrawl_interval_hours=?,enabled=1,next_crawl_at=COALESCE(next_crawl_at,datetime('now', ?)) WHERE id=?",
                    (label, max_depth, max_pages, max_links, recrawl_hours, f"+{recrawl_hours} hours", source_id))
            else:
                cur = con.execute(
                    "INSERT INTO crawl_sources(url,label,max_depth,max_pages,max_links_per_page,recrawl_interval_hours,next_crawl_at) "
                    "VALUES(?,?,?,?,?,?,datetime('now', ?))",
                    (url, label, max_depth, max_pages, max_links, recrawl_hours, f"+{recrawl_hours} hours"))
                source_id = int(cur.lastrowid)
            pending = con.execute("SELECT COUNT(*) AS n FROM crawl_jobs WHERE status IN ('pending','running')").fetchone()["n"]
            if pending >= int(crawl_cfg.get("max_pending_jobs", 500)):
                raise HTTPException(429, "Crawler queue is full.")
        job_id = enqueue_url(db_path, url, source_id, crawler_worker.max_attempts)
        return {"ok": True, "data": {"source_id": source_id, "job_id": job_id, "status": "pending"}}

    @api.post("/api/crawler/jobs")
    def enqueue_crawl_job(payload: dict):
        if not crawl_cfg.get("enabled", True):
            raise HTTPException(503, "Crawler is disabled in config.yaml.")
        url = str(payload.get("url", "")).strip()
        if not url:
            raise HTTPException(400, "A URL is required.")
        try:
            from crawler import validate_public_url
            validate_public_url(url)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        with db() as con:
            pending = con.execute("SELECT COUNT(*) AS n FROM crawl_jobs WHERE status IN ('pending','running')").fetchone()["n"]
            if pending >= int(crawl_cfg.get("max_pending_jobs", 500)):
                raise HTTPException(429, "Crawler queue is full.")
        job_id = enqueue_url(db_path, url, max_attempts=crawler_worker.max_attempts)
        return {"ok": True, "data": {"job_id": job_id, "status": "pending"}}

    @api.get("/api/crawler/jobs")
    def crawler_jobs(status: str = "all", limit: int = 50, offset: int = 0):
        if status not in {"all", "pending", "running", "completed", "failed"}:
            raise HTTPException(400, "Invalid crawler job status.")
        limit = max(1, min(limit, 200))
        offset = max(0, offset)
        with db() as con:
            if status == "all":
                rows = con.execute("SELECT * FROM crawl_jobs ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
            else:
                rows = con.execute("SELECT * FROM crawl_jobs WHERE status=? ORDER BY id DESC LIMIT ? OFFSET ?", (status, limit, offset)).fetchall()
        return {"ok": True, "data": {"jobs": [dict(row) for row in rows]}}

    @api.get("/api/catalogue")
    def catalogue(q: str = "", media_type: str = "", limit: int = 50, offset: int = 0):
        limit = max(1, min(limit, 200))
        offset = max(0, offset)
        with db() as con:
            rows = con.execute(
                "SELECT * FROM catalogue_pages WHERE (?='' OR title LIKE '%'||?||'%' OR description LIKE '%'||?||'%') "
                "AND (?='' OR media_type LIKE '%'||?||'%') ORDER BY last_crawled DESC LIMIT ? OFFSET ?",
                (q, q, q, media_type, media_type, limit, offset),
            ).fetchall()
        return {"ok": True, "data": {"items": [dict(row) for row in rows]}}

    @api.get("/api/catalogue/{page_id}")
    def catalogue_detail(page_id: int):
        with db() as con:
            row = con.execute("SELECT * FROM catalogue_pages WHERE id=?", (page_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Catalogue item not found.")
        return {"ok": True, "data": dict(row)}

    @api.post("/api/crawler/inspect")
    def crawler_inspect(payload: dict):
        if not cfg.get("crawler", {}).get("enabled", True):
            raise HTTPException(503, "Metadata crawler is disabled in config.yaml.")
        url = str(payload.get("url", "")).strip()
        if not url:
            raise HTTPException(400, "A URL is required.")
        try:
            return {"ok": True, "data": inspect_public_page(url)}
        except PermissionError as exc:
            raise HTTPException(403, str(exc))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Metadata extraction failed: " + type(exc).__name__ + ": " + str(exc))

    @api.get("/api/resolve/youtube/{video_id}")
    def resolve_youtube(video_id: str):
        import re
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise HTTPException(400, "Invalid YouTube video identifier")
        try:
            command = ["yt-dlp", "--no-warnings", "--no-playlist",
                       "-f", "best[height<=1080]/best", "--dump-single-json",
                       f"https://www.youtube.com/watch?v={video_id}"]
            proc = subprocess.run(command, capture_output=True, text=True, timeout=40, check=False)
            if proc.returncode != 0 or not proc.stdout.strip():
                raise HTTPException(502, "The source did not provide a playable public stream")
            info = json.loads(proc.stdout)
            stream_url = info.get("url")
            if not stream_url:
                raise HTTPException(502, "No direct stream URL was returned")
            return {"ok": True, "data": {"title": info.get("title"), "stream_url": stream_url,
                                         "duration": info.get("duration")}}
        except FileNotFoundError:
            raise HTTPException(503, "yt-dlp is not installed")
        except subprocess.TimeoutExpired:
            raise HTTPException(504, "Provider resolution timed out")
        except json.JSONDecodeError:
            raise HTTPException(502, "Provider returned invalid metadata")

    @api.get("/api/media/{media_id}/file")
    def media_file(media_id: int, request: Request):
        with db() as con:
            row = con.execute("SELECT path FROM media WHERE id=?", (media_id,)).fetchone()
        if not row: raise HTTPException(404, "Media not found")
        path = safe_media_path(row["path"])
        size = path.stat().st_size
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        range_value = request.headers.get("range")
        if range_value:
            try:
                unit, spec = range_value.split("=", 1)
                if unit != "bytes": raise ValueError()
                first, last = spec.split("-", 1)
                if not first:
                    suffix = int(last)
                    if suffix <= 0: raise ValueError()
                    start, end = max(0, size - suffix), size - 1
                else:
                    start = int(first)
                    end = int(last) if last else size - 1
                if start < 0 or end < start or start >= size: raise ValueError()
                end = min(end, size - 1)
            except ValueError:
                raise HTTPException(416, "Invalid byte range", headers={"Content-Range": f"bytes */{size}"})
            length = end - start + 1
            def partial():
                with path.open("rb") as stream:
                    stream.seek(start)
                    remaining = length
                    while remaining:
                        chunk = stream.read(min(1024 * 1024, remaining))
                        if not chunk: break
                        remaining -= len(chunk)
                        yield chunk
            return StreamingResponse(partial(), status_code=206, media_type=mime,
                headers={"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes",
                         "Content-Length": str(length)})
        def full():
            with path.open("rb") as stream:
                while chunk := stream.read(1024 * 1024): yield chunk
        return StreamingResponse(full(), media_type=mime,
            headers={"Content-Length": str(size), "Accept-Ranges": "bytes"})

    @api.get("/api/media/{media_id}")
    def media_detail(media_id: int):
        with db() as con:
            row = con.execute(
                "SELECT m.id,m.title,m.size,m.mtime,m.thumbnail,m.indexed_at,h.position_seconds,h.duration_seconds,h.completed,h.updated_at "
                "FROM media m LEFT JOIN playback_history h ON h.media_id=m.id WHERE m.id=?", (media_id,)
            ).fetchone()
        if not row: raise HTTPException(404, "Media not found")
        item = dict(row)
        with db() as con:
            path_row = con.execute("SELECT path FROM media WHERE id=?", (media_id,)).fetchone()
        safe_media_path(path_row["path"])
        item["thumbnail"] = ("/api/thumbnails/" + item["thumbnail"]) if item.get("thumbnail") else None
        item["kind"] = "local"
        item["path_id"] = item["id"]
        item["playable"] = True
        return {"ok": True, "data": item}

    return api
