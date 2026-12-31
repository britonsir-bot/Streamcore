from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup


def normalize_crawl_url(url: str) -> str:
    """Canonicalize a crawl URL without changing its query semantics."""
    parsed = urlsplit(str(url).strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only absolute HTTP and HTTPS URLs are accepted.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not accepted.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid URL port.") from exc
    if port not in (None, 80, 443):
        raise ValueError("Only standard HTTP/HTTPS ports are accepted.")
    scheme = parsed.scheme.lower()
    host = parsed.hostname.lower().rstrip(".")
    if not host:
        raise ValueError("A hostname is required.")
    netloc = host
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    path = parsed.path or "/"
    return urlunsplit((scheme, netloc, path, parsed.query, ""))


def url_origin(url: str) -> tuple[str, str, int]:
    parsed = urlsplit(normalize_crawl_url(url))
    return parsed.scheme, parsed.hostname or "", parsed.port or (443 if parsed.scheme == "https" else 80)


def validate_public_url(url: str) -> str:
    """Reject non-public crawl targets before they enter the persistent queue."""
    normalized = normalize_crawl_url(url)
    parsed = urlsplit(normalized)
    host = parsed.hostname or ""
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Local hosts cannot be crawled.")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(
            host, parsed.port or (443 if parsed.scheme == "https" else 80)
        )}
    except socket.gaierror as exc:
        raise ValueError("Hostname could not be resolved.") from exc
    if not addresses:
        raise ValueError("Hostname did not resolve to a public address.")
    for address in addresses:
        if not ipaddress.ip_address(address).is_global:
            raise ValueError("Private, local, link-local and reserved network addresses cannot be crawled.")
    return normalized


def _duration_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


def inspect_public_page(url: str, max_links: int = 40) -> dict:
    """Fetch bounded HTML metadata and same-origin links; never fetch media."""
    url = validate_public_url(url)
    headers = {"User-Agent": "StreamCoreMetadataBot/6.1 (+local media catalogue)"}
    html_bytes = b""
    final_url = url

    with httpx.Client(timeout=12, follow_redirects=False, headers=headers) as client:
        parsed = urlsplit(url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        try:
            with client.stream("GET", robots_url) as robots_response:
                if robots_response.status_code == 200:
                    robots_bytes = b""
                    for chunk in robots_response.iter_bytes():
                        robots_bytes += chunk
                        if len(robots_bytes) > 262144:
                            robots_bytes = b""
                            break
                    if robots_bytes:
                        robots = RobotFileParser()
                        robots.set_url(robots_url)
                        robots.parse(robots_bytes.decode("utf-8", errors="replace").splitlines())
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
            chunks, total = [], 0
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
    canonical_tag = soup.find("link", rel="canonical")
    canonical = urljoin(final_url, canonical_tag.get("href")) if canonical_tag and canonical_tag.get("href") else None

    links, seen = [], set()
    origin = url_origin(final_url)
    for tag in (soup.find_all("a", href=True) if int(max_links) > 0 else []):
        href = str(tag.get("href", "")).strip()
        if not href or href.startswith(("#", "mailto:", "javascript:", "data:", "tel:")):
            continue
        candidate = urljoin(final_url, href)
        try:
            candidate = normalize_crawl_url(candidate)
            if url_origin(candidate) != origin or candidate in seen:
                continue
            seen.add(candidate)
            links.append(candidate)
            if len(links) >= max(0, int(max_links)):
                break
        except ValueError:
            continue

    return {
        "url": final_url,
        "title": title or final_url,
        "description": description or "",
        "thumbnail": urljoin(final_url, thumbnail) if thumbnail else None,
        "media_type": meta("og:type") or "website",
        "canonical_url": canonical,
        "provider": urlsplit(final_url).netloc,
        "site_name": meta("og:site_name") or urlsplit(final_url).netloc,
        "author": meta("article:author", "author") or "",
        "published_at": meta("article:published_time", "datePublished", "publish_date"),
        "duration_seconds": _duration_seconds(meta("video:duration", "duration")),
        "keywords": meta("keywords") or "",
        "language": (soup.html.get("lang", "") if soup.html else ""),
        "discovered_links": links,
    }
