import ipaddress
import os
import re
import time
from collections.abc import Callable
from typing import TypeVar, TypedDict
from urllib.parse import urlsplit

import httpx

ProgressCallback = Callable[[str, str], None]
T = TypeVar("T")


class SearchSource(TypedDict):
    title: str
    url: str
    text: str


class SearchResult(TypedDict):
    searches: list[str]
    sources: list[SearchSource]


def retry_with_backoff(
    func: Callable[[], T],
    max_retries: int = 3,
    base_delay: float = 1.0,
) -> T:
    """Retry a synchronous function with exponential backoff."""
    if max_retries < 1:
        raise ValueError("max_retries must be at least 1.")

    attempt = 0
    while True:
        try:
            return func()
        except Exception:
            attempt += 1
            if attempt == max_retries:
                raise
            delay = base_delay * (2 ** (attempt - 1))
            time.sleep(delay)


def _is_public_web_url(url: str) -> bool:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False

    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith((".local", ".internal")):
        return False
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return "." in hostname
    return address.is_global


MAX_SOURCES = 8
_JINA_ERROR_STATUS = re.compile(r"Target URL returned error (\d{3})", re.IGNORECASE)
_ERROR_TITLE = re.compile(
    r"^Title:.*\b(404|403|page not found|not found|forbidden|access denied|"
    r"just a moment|attention required|request blocked)\b",
    re.IGNORECASE | re.MULTILINE,
)


def _reader_failure(text: str) -> str | None:
    """Return a failure reason when Jina Reader captured an error page instead of content."""
    head = text[:1500]
    status = _JINA_ERROR_STATUS.search(head)
    if status:
        return f"HTTP {status.group(1)}"
    if _ERROR_TITLE.search(head):
        return "error or block page"
    return None


def _interleave(per_query: list[list[SearchSource]], limit: int) -> list[SearchSource]:
    """Take results round-robin across queries so every query contributes sources."""
    selected: list[SearchSource] = []
    seen: set[str] = set()
    depth = max((len(results) for results in per_query), default=0)
    for rank in range(depth):
        for results in per_query:
            if rank < len(results) and results[rank]["url"] not in seen:
                seen.add(results[rank]["url"])
                selected.append(results[rank])
                if len(selected) == limit:
                    return selected
    return selected


def search_and_extract(
    queries: list[str],
    progress: ProgressCallback,
) -> SearchResult:
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise RuntimeError("TAVILY_API_KEY is not configured.")

    reader_key = os.getenv("JINA_API_KEY")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    per_query: list[list[SearchSource]] = []

    with httpx.Client(timeout=httpx.Timeout(25.0)) as client:
        for query in queries[:5]:
            cleaned_query = query.strip()
            if not cleaned_query:
                continue
            progress("search", f"Searching Tavily for “{cleaned_query}”")
            # FIX B2: Wrap Tavily search with retry logic
            def make_tavily_call():
                return client.post(
                    "https://api.tavily.com/search",
                    headers=headers,
                    json={
                        "query": cleaned_query,
                        "search_depth": "basic",
                        "max_results": 5,
                        "include_answer": False,
                    },
                )
            response = retry_with_backoff(make_tavily_call)
            response.raise_for_status()
            payload = response.json()
            query_results: list[SearchSource] = []
            for result in payload.get("results", []):
                url = result.get("url", "")
                if not isinstance(url, str) or not _is_public_web_url(url):
                    continue
                query_results.append(
                    {
                        "title": str(result.get("title", "Untitled source")),
                        "url": url,
                        "text": str(result.get("content", ""))[:4000],
                    }
                )
            per_query.append(query_results)

        sources = _interleave(per_query, MAX_SOURCES)
        progress("search", f"Found {len(sources)} unique sources. Reading webpages…")
        reader_headers = {"X-Return-Format": "markdown"}
        if reader_key:
            reader_headers["Authorization"] = f"Bearer {reader_key}"

        readable_sources: list[SearchSource] = []
        for index, source in enumerate(sources, start=1):
            progress("search", f"Reading source {index} of {len(sources)}: {source['title']}")
            try:
                # FIX B2: Wrap Jina Reader call with retry logic
                def make_jina_call():
                    return client.get(
                        f"https://r.jina.ai/{source['url']}",
                        headers=reader_headers,
                    )
                response = retry_with_backoff(make_jina_call)
                response.raise_for_status()
            except httpx.HTTPError as error:
                progress(
                    "warning",
                    f"Could not read {source['title']}; using the search snippet instead.",
                )
                readable_sources.append(source)
                continue

            failure = _reader_failure(response.text)
            if failure in {"HTTP 404", "HTTP 410"}:
                progress("warning", f"Skipped {source['title']}: the page no longer exists.")
                continue
            if failure:
                # Keep Tavily's snippet rather than passing an error page to the Auditor.
                progress(
                    "warning",
                    f"Could not read {source['title']} ({failure}); using the search snippet instead.",
                )
                readable_sources.append(source)
                continue
            source["text"] = response.text[:12000]
            readable_sources.append(source)

    return {
        "searches": [query.strip() for query in queries[:5] if query.strip()],
        "sources": readable_sources,
    }
