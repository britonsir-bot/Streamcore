from __future__ import annotations

from typing import Any
from urllib.parse import urlparse


def _first(item: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def normalize_result(item: dict[str, Any], provider: str, kind: str = "web") -> dict[str, Any] | None:
    url = _first(item, "href", "url", "content_url", "web_url", "content")
    title = _first(item, "title", "name")
    if not url or not title:
        return None
    parsed = urlparse(str(url))
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return {
        "id": f"{provider}:{str(url)}",
        "title": str(title),
        "source": str(_first(item, "source", "publisher") or parsed.netloc),
        "kind": kind,
        "provider": provider,
        "thumbnail": _first(item, "thumbnail", "image", "image_url", "thumbnail_url"),
        "web_url": str(url),
        "description": str(_first(item, "body", "description", "snippet") or ""),
        "duration": _first(item, "duration"),
        "playable": False,
        "playback_method": "external",
    }


def search_web(query: str, category: str = "text", limit: int = 20) -> tuple[list[dict[str, Any]], list[str]]:
    """Native in-process metasearch through DDGS; no Docker or separate daemon."""
    warnings: list[str] = []
    results: list[dict[str, Any]] = []
    try:
        from ddgs import DDGS

        client = DDGS(timeout=12)
        if category == "video":
            raw = client.videos(query, max_results=limit)
            kind = "video"
        elif category == "image":
            raw = client.images(query, max_results=limit)
            kind = "image"
        elif category == "news":
            raw = client.news(query, max_results=limit)
            kind = "news"
        else:
            raw = client.text(query, max_results=limit)
            kind = "web"
        for item in raw:
            normalized = normalize_result(item, "ddgs", kind)
            if normalized:
                results.append(normalized)
    except Exception as exc:
        warnings.append(f"Web search provider unavailable: {type(exc).__name__}: {exc}")
    return results, warnings


def search_youtube(query: str, limit: int = 20) -> tuple[list[dict[str, Any]], list[str]]:
    import json
    import subprocess

    warnings: list[str] = []
    results: list[dict[str, Any]] = []
    try:
        proc = subprocess.run(
            ["yt-dlp", "--flat-playlist", "--dump-single-json", "--no-warnings",
             f"ytsearch{min(limit, 30)}:{query}"],
            capture_output=True, text=True, timeout=35, check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            warnings.append("YouTube metadata search returned no results.")
            return results, warnings
        data = json.loads(proc.stdout)
        for item in data.get("entries", []):
            if not item:
                continue
            video_id = item.get("id")
            url = item.get("url") or (f"https://www.youtube.com/watch?v={video_id}" if video_id else None)
            if not url:
                continue
            results.append({
                "id": f"youtube:{video_id}", "title": item.get("title") or "Untitled",
                "source": item.get("channel") or item.get("uploader") or "YouTube",
                "kind": "video", "provider": "youtube",
                "thumbnail": item.get("thumbnail") or (f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else None),
                "web_url": url, "description": "", "duration": item.get("duration"),
                "playable": False, "playback_method": "external",
            })
    except FileNotFoundError:
        warnings.append("yt-dlp is not installed; YouTube discovery is disabled.")
    except subprocess.TimeoutExpired:
        warnings.append("YouTube search timed out.")
    except (json.JSONDecodeError, OSError) as exc:
        warnings.append(f"YouTube search failed: {exc}")
    return results, warnings


def deduplicate(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for item in results:
        url = str(item.get("web_url") or "").split("#", 1)[0].rstrip("/")
        key = url.casefold()
        if not key:
            key = str(item.get("id") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output
