from __future__ import annotations
import json, sqlite3, subprocess, shutil, mimetypes
from pathlib import Path
from urllib.parse import quote
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse, JSONResponse

SCHEMA = """
CREATE TABLE IF NOT EXISTS media(
 id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
 size INTEGER NOT NULL, mtime REAL NOT NULL, thumbnail TEXT,
 indexed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS media_title_idx ON media(title COLLATE NOCASE);
"""

def initialize_db(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)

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
    roots = [Path(p).expanduser().resolve() for p in cfg.get("paths", {}).get("media_roots", [])]
    thumbs = (root / cfg.get("paths", {}).get("thumbnails", "data/thumbnails")).resolve()
    thumbs.mkdir(parents=True, exist_ok=True)

    def db():
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        return con

    @api.get("/api/health")
    def health():
        return {"ok": True, "data": {"service": "StreamCore Media Server", "version": "6.0.0"}}

    @api.get("/api/config")
    def public_config():
        return {"ok": True, "data": {"media_roots": [str(p) for p in roots], "online_search": bool(cfg.get("search", {}).get("online_youtube_enabled", True))}}

    @api.post("/api/library/scan")
    def scan():
        if not roots: return {"ok": True, "data": {"indexed": 0, "message": "Add folders to paths.media_roots in config.yaml first."}}
        count = 0
        allowed = {".mp4",".mkv",".avi",".mov",".webm",".m4v",".mp3",".flac",".wav",".m4a"}
        with db() as con:
            for folder in roots:
                if not folder.is_dir(): continue
                for path in folder.rglob("*"):
                    try:
                        if not path.is_file() or path.suffix.lower() not in allowed: continue
                        stat = path.stat()
                        con.execute("INSERT INTO media(path,title,size,mtime) VALUES(?,?,?,?) ON CONFLICT(path) DO UPDATE SET title=excluded.title,size=excluded.size,mtime=excluded.mtime",
                                    (str(path), path.stem, stat.st_size, stat.st_mtime))
                        count += 1
                    except (OSError, PermissionError): continue
        return {"ok": True, "data": {"indexed": count}}

    @api.get("/api/search")
    def search(q: str = Query(min_length=1), source: str = "all", limit: int = 24):
        limit = max(1, min(limit, 48))
        results = []
        if source in ("all", "library"):
            with db() as con:
                rows = con.execute("SELECT id,title,path,size FROM media WHERE title LIKE ? ORDER BY title LIMIT ?", (f"%{q}%", limit)).fetchall()
                for row in rows:
                    p = Path(row["path"])
                    results.append({"id": f"local:{row['id']}", "title": row["title"], "source": "Local library",
                        "kind": "local", "thumbnail": None, "duration": None, "size": row["size"],
                        "playable": p.is_file(), "path_id": row["id"]})
        if source in ("all", "youtube") and cfg.get("search", {}).get("online_youtube_enabled", True):
            try:
                command = ["yt-dlp", "--flat-playlist", "--dump-single-json", "--no-warnings",
                           f"ytsearch{min(limit, 24)}:{q}"]
                proc = subprocess.run(command, capture_output=True, text=True, timeout=35, check=False)
                if proc.returncode == 0 and proc.stdout.strip():
                    data = json.loads(proc.stdout)
                    for item in data.get("entries", []):
                        if not item: continue
                        vid = item.get("id")
                        results.append({"id": f"youtube:{vid}", "title": item.get("title") or "Untitled",
                            "source": item.get("channel") or item.get("uploader") or "YouTube",
                            "kind": "youtube", "thumbnail": item.get("thumbnail") or
                            (f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else None),
                            "duration": item.get("duration"), "playable": bool(vid),
                            "web_url": item.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else None)})
            except (FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
                pass
        return {"ok": True, "data": {"query": q, "results": results, "count": len(results)}}

    @api.get("/api/media/{media_id}/file")
    def media_file(media_id: int):
        with db() as con:
            row = con.execute("SELECT path FROM media WHERE id=?", (media_id,)).fetchone()
        if not row: raise HTTPException(404, "Media not found")
        path = Path(row["path"]).resolve()
        if not any(path == r or r in path.parents for r in roots) or not path.is_file():
            raise HTTPException(403, "Media path is outside configured roots")
        size = path.stat().st_size
        range_header = None
        from fastapi import Request
        # StreamingResponse supports the full file; browser range support is added in the next streaming hardening step.
        return StreamingResponse(open(path, "rb"), media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                                 headers={"Content-Length": str(size), "Accept-Ranges": "bytes"})

    @api.get("/api/media/{media_id}")
    def media_detail(media_id: int):
        with db() as con:
            row = con.execute("SELECT id,title,size,path FROM media WHERE id=?", (media_id,)).fetchone()
        if not row: raise HTTPException(404, "Media not found")
        return {"ok": True, "data": {"id": row["id"], "title": row["title"], "size": row["size"]}}

    return api
