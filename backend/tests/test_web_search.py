import unittest
from unittest.mock import patch

import httpx

from app.agents import brief_warnings
from app.web_search import _interleave, _reader_failure, search_and_extract


def _src(url: str) -> dict[str, str]:
    return {"title": url, "url": url, "text": "snippet"}


class InterleaveTests(unittest.TestCase):
    def test_every_query_contributes_before_limit(self) -> None:
        per_query = [
            [_src(f"https://a.example/{i}") for i in range(5)],
            [_src(f"https://b.example/{i}") for i in range(5)],
            [_src(f"https://c.example/{i}") for i in range(5)],
        ]
        selected = _interleave(per_query, 4)
        hosts = [s["url"].split("/")[2] for s in selected]
        self.assertEqual(hosts, ["a.example", "b.example", "c.example", "a.example"])

    def test_deduplicates_urls_across_queries(self) -> None:
        shared = _src("https://shared.example/")
        selected = _interleave([[shared], [shared, _src("https://x.example/")]], 8)
        self.assertEqual([s["url"] for s in selected], ["https://shared.example/", "https://x.example/"])


class ReaderFailureTests(unittest.TestCase):
    def test_detects_jina_status_warning(self) -> None:
        text = "Title: x\nURL Source: https://a\nWarning: Target URL returned error 403: Forbidden\n"
        self.assertEqual(_reader_failure(text), "HTTP 403")

    def test_detects_error_titles(self) -> None:
        self.assertIsNotNone(_reader_failure("Title: Page Not Found\n\nbody"))

    def test_accepts_real_content(self) -> None:
        self.assertIsNone(_reader_failure("Title: Post Matric Scholarship 2026\n\nApply by 31 Dec."))


class SearchAndExtractTests(unittest.TestCase):
    def test_missing_pages_are_dropped_and_blocked_pages_keep_snippet(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "api.tavily.com":
                return httpx.Response(200, json={"results": [
                    {"url": "https://gone.example/", "title": "Gone", "content": "old"},
                    {"url": "https://blocked.example/", "title": "Blocked", "content": "snippet text"},
                    {"url": "https://ok.example/", "title": "Ok", "content": "short"},
                ]})
            target = str(request.url)
            if "gone.example" in target:
                return httpx.Response(200, text="Warning: Target URL returned error 404: Not Found")
            if "blocked.example" in target:
                return httpx.Response(200, text="Title: 403 Forbidden\nRequest blocked.")
            return httpx.Response(200, text="Title: Scholarship\nFull page content")

        real_client = httpx.Client
        messages: list[tuple[str, str]] = []
        with patch.dict("os.environ", {"TAVILY_API_KEY": "k"}), patch(
            "app.web_search.httpx.Client",
            lambda **kw: real_client(transport=httpx.MockTransport(handler)),
        ):
            result = search_and_extract(["q"], lambda k, m: messages.append((k, m)))

        by_url = {s["url"]: s["text"] for s in result["sources"]}
        self.assertNotIn("https://gone.example/", by_url)
        self.assertEqual(by_url["https://blocked.example/"], "snippet text")
        self.assertEqual(by_url["https://ok.example/"], "Title: Scholarship\nFull page content")
        self.assertTrue(any(kind == "warning" for kind, _ in messages))


class BriefWarningsTests(unittest.TestCase):
    def test_caps_count_and_length(self) -> None:
        long = "Source 8 was rejected as untrusted. " + "Detail " * 100
        result = brief_warnings([long, "", "b", "c", "d"])
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0], "Source 8 was rejected as untrusted.")
        self.assertEqual(result[1:], ["b", "c"])


if __name__ == "__main__":
    unittest.main()
