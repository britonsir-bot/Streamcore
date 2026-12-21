from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup


def validate_public_url(url: str) -> str:
    """Reject non-public crawl targets before they enter the persistent queue."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only absolute HTTP and HTTPS URLs are accepted.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not accepted.")
    if parsed.port not in (None, 80, 443):
        raise ValueError("Only standard HTTP/HTTPS ports are accepted.")
    host = parsed.hostname
    if host.casefold() in {"localhost", "localhost.localdomain"}:
        raise ValueError("Local hosts cannot be crawled.")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(
            host, parsed.port or (443 if parsed.scheme == "https" else 80)
        )}
    except socket.gaierror as exc:
        raise ValueError("Hostname could not be resolved.") from exc
    for address in addresses:
        if not ipaddress.ip_address(address).is_global:
            raise ValueError("Private, local, link-local and reserved network addresses cannot be crawled.")
    return url


def _duration_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


def inspect_public_page(url: str) -> dict:
    """Fetch bounded HTML metadata only; never download or proxy media content."""
    validate_public_url(url)
    headers = {"User-Agent": "StreamCoreMetadataBot/6.0 (+local media catalogue)"}
    html_bytes = b""
    final_url = url

    with httpx.Client(timeout=12, follow_redirects=False, headers=headers) as client:
        parsed = urlparse(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            robots_response = client.get(robots_url)
            if robots_response.status_code == 200 and len(robots_response.content) <= 262144:
                robots = RobotFileParser()
                robots.set_url(robots_url)
                robots.parse(robots_response.text.splitlines())
                if not robots.can_fetch(headers["User-Agent"], url):
                    raise PermissionError("robots.txt disallows this URL.")
        except httpx.HTTPError:
            pass

        with client.stream("GET", url) as response:
            if response.is_redirect:
                raise ValueError("Redirects are not followed. Inspect the destination URL separately.")
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if "text/html" not in content_type and "application/xhtml" not in content_type:
                raise ValueError("This crawler currently extracts metadata from HTML pages only.")
            content_length = response.headers.get("content-length")
            if content_length and int(content_length) > 3_000_000:
                raise ValueError("Page exceeds the 3 MB metadata extraction limit.")
            chunks = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > 3_000_000:
                    raise ValueError("Page exceeds the 3 MB metadata extraction limit.")
                chunks.append(chunk)
            html_bytes = b"".join(chunks)
            final_url = str(response.url)

    html = html_bytes.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")

    def meta(*keys: str):
        for key in keys:
            tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
            if tag and tag.get("content"):
                return tag["content"].strip()
        return None

    title = meta("og:title", "twitter:title") or (soup.title.get_text(" ", strip=True) if soup.title else None)
    description = meta("og:description", "description", "twitter:description")
    thumbnail = meta("og:image", "twitter:image")
    canonical = soup.find("link", rel="canonical")
    return {
        "url": final_url,
        "title": title or final_url,
        "description": description or "",
        "thumbnail": urljoin(final_url, thumbnail) if thumbnail else None,
        "media_type": meta("og:type") or "website",
        "canonical_url": urljoin(final_url, canonical.get("href")) if canonical and canonical.get("href") else None,
        "provider": urlparse(final_url).netloc,
        "site_name": meta("og:site_name") or urlparse(final_url).netloc,
        "author": meta("article:author", "author") or "",
        "published_at": meta("article:published_time", "datePublished", "publish_date"),
        "duration_seconds": _duration_seconds(meta("video:duration", "duration")),
        "keywords": meta("keywords") or "",
        "language": (soup.html.get("lang", "") if soup.html else ""),
    }
