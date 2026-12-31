import unittest

from search_engine import deduplicate, normalize_result


class SearchNormalizationTests(unittest.TestCase):
    def test_normalizes_search_result(self):
        item = normalize_result({"title": "Example", "href": "https://example.com/watch", "body": "Description"},
                                "test", "video")
        self.assertEqual(item["title"], "Example")
        self.assertEqual(item["kind"], "video")
        self.assertEqual(item["web_url"], "https://example.com/watch")

    def test_rejects_non_http_urls(self):
        self.assertIsNone(normalize_result({"title": "Bad", "href": "file:///C:/secret"}, "test"))

    def test_deduplicates_urls(self):
        rows = [{"web_url": "https://example.com/a#x"}, {"web_url": "https://example.com/a"}]
        self.assertEqual(len(deduplicate(rows)), 1)

    def test_preserves_local_results_without_web_urls(self):
        rows = [{"id": "local:1", "web_url": None}, {"id": "local:2", "web_url": None}]
        self.assertEqual(len(deduplicate(rows)), 2)


if __name__ == "__main__":
    unittest.main()
