from __future__ import annotations
import hashlib, json, mimetypes, shutil, sqlite3, subprocess
from contextlib import contextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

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
        return {"ok": True, "data": {"online_search": bool(cfg.get("search", {}).get("online_youtube_enabled", True)),
                                     "media_roots_count": len(roots)}}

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

    @api.get("/api/search")
    def search(request: Request, q: str = Query(min_length=1), source: str = "all", limit: int = 24):
        limit = max(1, min(limit, 48))
        results = []
        base = str(request.base_url).rstrip("/")
        if source in ("all", "library"):
            with db() as con:
                rows = con.execute("SELECT id,title,path,size,thumbnail FROM media WHERE title LIKE ? ORDER BY title LIMIT ?",
                                   (f"%{q}%", limit)).fetchall()
                for row in rows:
                    p = Path(row["path"])
                    results.append({"id": f"local:{row['id']}", "title": row["title"], "source": "Local library",
                        "kind": "local", "thumbnail": f"{base}/api/thumbnails/{row['thumbnail']}" if row["thumbnail"] else None,
                        "duration": None, "size": row["size"], "playable": p.is_file(), "path_id": row["id"]})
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
            row = con.execute("SELECT id,title,size,path FROM media WHERE id=?", (media_id,)).fetchone()
        if not row: raise HTTPException(404, "Media not found")
        safe_media_path(row["path"])
        return {"ok": True, "data": {"id": row["id"], "title": row["title"], "size": row["size"]}}

    return api
