import unittest
from unittest.mock import patch

from crawler import inspect_public_page, normalize_crawl_url, url_origin


class FakeResponse:
    def __init__(self, url, body=b"", content_type="text/html; charset=utf-8", status=200):
        self.url = url
        self.status_code = status
        self.headers = {"content-type": content_type}
        self.is_redirect = False
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")

    def iter_bytes(self):
        yield self.body


class FakeClient:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url):
        if url.endswith("/robots.txt"):
            return FakeResponse(url, status=404, content_type="text/plain")
        html = b"""
        <html lang="en"><head><title>Example home</title>
        <meta name="description" content="A page"></head><body>
        <a href="/one">One</a><a href="/one#section">Duplicate</a>
        <a href="https://other.example/two">External</a>
        <a href="mailto:info@example.com">Mail</a><a href="/three">Three</a>
        </body></html>
        """
        return FakeResponse(url, html)


class CrawlerUrlTests(unittest.TestCase):
    def test_normalization_removes_fragment_and_default_port(self):
        self.assertEqual(
            normalize_crawl_url("HTTPS://Example.com:443/watch?id=2#comments"),
            "https://example.com/watch?id=2",
        )
        self.assertEqual(url_origin("https://example.com/a"), ("https", "example.com", 443))

    def test_page_extraction_returns_only_bounded_same_origin_links(self):
        with patch("crawler.validate_public_url", side_effect=lambda value: normalize_crawl_url(value)), \
             patch("crawler.httpx.Client", FakeClient):
            result = inspect_public_page("https://example.com/", max_links=1)
        self.assertEqual(result["title"], "Example home")
        self.assertEqual(result["discovered_links"], ["https://example.com/one"])


if __name__ == "__main__":
    unittest.main()
