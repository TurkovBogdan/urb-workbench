"""The engines turn every answer and every failure into a code of the vocabulary, a status and a
reason — the tables of NOTE@841DFD9C26. The connectors answer from the test, no network."""

from __future__ import annotations

import httpx
import pytest

from src.modules.content_search.constants import (
    ACCESS_DENIED,
    BLOCKED,
    EMPTY,
    ENGINE_ERROR,
    ENGINE_RATE_LIMITED,
    ENGINE_REJECTED,
    ENGINE_TIMEOUT,
    ENGINE_UNREACHABLE,
    FETCH_FAILED,
    NOT_FOUND,
    RATE_LIMITED,
    ROUTE_UNAVAILABLE,
    TIMEOUT,
    UNSUPPORTED,
    UPSTREAM_DOWN,
    UPSTREAM_ERROR,
)
from src.modules.content_search.providers.errors import call_failure, looks_blocked, status_failure
from src.modules.content_search.providers.firecrawl.client import FirecrawlEngine, scraped
from src.modules.content_search.providers.request import SearchRequest
from src.modules.content_search.providers.simple_web_scraper.client import (
    SimpleWebScraperEngine,
    outcome_of,
)
from src.modules.content_search.providers.tavily.client import TavilyEngine
from src.modules.content_search.providers.xai.client import XaiSearchEngine
from src.modules.core_connectors.errors import AccessNotConfigured, ConnectorDisabled

from tests.modules.content_search.conftest import FakeConnector

_REQUEST = httpx.Request("POST", "https://api.example.com/v1/search?key=SECRET")


def _status_error(status: int, body: str = "", headers: dict | None = None) -> httpx.HTTPStatusError:
    response = httpx.Response(status, text=body, headers=headers or {}, request=_REQUEST)
    return httpx.HTTPStatusError(f"HTTP {status}", request=_REQUEST, response=response)


# ── a failed call ──────────────────────────────────────────────────────────────


@pytest.mark.pure
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, ROUTE_UNAVAILABLE),
        (402, ROUTE_UNAVAILABLE),
        (403, ROUTE_UNAVAILABLE),
        (432, ROUTE_UNAVAILABLE),
        (433, ROUTE_UNAVAILABLE),
        (429, ENGINE_RATE_LIMITED),
        (408, ENGINE_TIMEOUT),
        (400, ENGINE_REJECTED),
        (422, ENGINE_REJECTED),
        (500, ENGINE_ERROR),
        (503, ENGINE_ERROR),
    ],
)
def test_an_http_refusal_of_the_engine_names_whose_problem_it_is(status, code):
    failure = call_failure(_status_error(status))

    assert (failure.code, failure.status) == (code, status)


@pytest.mark.pure
def test_the_reason_names_the_place_and_the_answer_but_never_the_query():
    failure = call_failure(_status_error(429, "Slow  down\nplease", {"Retry-After": "30"}))

    assert failure.text == "HTTP 429 on api.example.com/v1/search: Slow down please; Retry-After: 30"
    assert "SECRET" not in failure.text


@pytest.mark.pure
@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (httpx.ReadTimeout("timed out", request=_REQUEST), ENGINE_TIMEOUT),
        (httpx.ConnectTimeout("timed out", request=_REQUEST), ENGINE_TIMEOUT),
        (httpx.ConnectError("refused", request=_REQUEST), ENGINE_UNREACHABLE),
        (httpx.RemoteProtocolError("dropped", request=_REQUEST), ENGINE_UNREACHABLE),
        (AccessNotConfigured("tavily: no access record"), ROUTE_UNAVAILABLE),
        (ConnectorDisabled("switched off"), ROUTE_UNAVAILABLE),
        (ValueError("Expecting value"), ENGINE_ERROR),
    ],
)
def test_a_call_that_got_no_answer_is_told_by_its_exception(exc, code):
    failure = call_failure(exc)

    assert failure.code == code and failure.status is None
    assert "SECRET" not in (failure.text or "")


@pytest.mark.pure
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (404, NOT_FOUND),
        (410, NOT_FOUND),
        (401, ACCESS_DENIED),
        (403, ACCESS_DENIED),
        (451, ACCESS_DENIED),
        (429, RATE_LIMITED),
        (500, UPSTREAM_DOWN),
        (418, UPSTREAM_ERROR),
    ],
)
def test_a_page_status_names_why_there_is_no_material(status, code):
    assert status_failure(status).code == code


@pytest.mark.pure
def test_a_success_status_is_no_failure():
    assert status_failure(200) is None and status_failure(None) is None


@pytest.mark.pure
def test_a_wall_is_a_short_text_with_a_marker():
    assert looks_blocked("Just a moment... Enable JavaScript and cookies to continue")
    assert not looks_blocked("An article about captcha. " * 100)
    assert not looks_blocked("A short page")


# ── SimpleWebScraper ───────────────────────────────────────────────────────────


@pytest.mark.pure
@pytest.mark.parametrize(
    ("outcome", "status", "url", "code"),
    [
        ("not_found", 404, "https://a.example/x", NOT_FOUND),
        ("access_denied", 403, "https://a.example/x", ACCESS_DENIED),
        ("access_denied", 401, "https://a.example/x", ACCESS_DENIED),
        ("access_denied", 429, "https://a.example/x", RATE_LIMITED),
        ("access_denied", 200, "https://a.example/x", BLOCKED),
        ("access_denied", None, "https://a.example/x", BLOCKED),
        ("upstream_error", 410, "https://a.example/x", NOT_FOUND),
        ("upstream_error", 451, "https://a.example/x", ACCESS_DENIED),
        ("upstream_error", 502, "https://a.example/x", UPSTREAM_DOWN),
        ("upstream_error", 400, "https://a.example/x", UPSTREAM_ERROR),
        ("upstream_down", None, "https://a.example/x", UPSTREAM_DOWN),
        ("upstream_down", None, "https://a.example/paper.PDF", UNSUPPORTED),
        ("empty", 200, "https://a.example/x", EMPTY),
        ("timeout", None, "https://a.example/x", TIMEOUT),
        ("internal", None, "https://a.example/x", ENGINE_ERROR),
        ("something_new", None, "https://a.example/x", ENGINE_ERROR),
    ],
)
def test_the_scraper_outcome_and_page_status_give_the_code(outcome, status, url, code):
    result = outcome_of({"outcome": outcome, "target_status": status, "url": url, "content": "wall"})

    assert result.content is None
    assert result.failure.code == code and result.failure.status == status
    assert result.failure.text.startswith(f"outcome {outcome}")


@pytest.mark.pure
def test_a_scraper_success_is_the_material_even_when_short():
    assert outcome_of({"outcome": "redirected", "content": "# Page"}).content == "# Page"
    assert outcome_of({"outcome": "ok", "content": "  "}).failure.code == EMPTY


@pytest.mark.db
async def test_the_scraper_answers_every_url_of_its_batch(db, connectors):
    scraper = FakeConnector(
        scrap_batch={"results": [{"url": "https://a.example/", "outcome": "ok", "content": "# A"}]}
    )
    opened = connectors({"simple_web_scraper": scraper})

    outcomes = await SimpleWebScraperEngine().fetch_pages(
        ["https://a.example/", "https://b.example/"], access=6
    )

    assert outcomes["https://a.example/"].content == "# A"
    assert outcomes["https://b.example/"].failure.code == ENGINE_ERROR
    assert opened == [("simple_web_scraper", 6)]


# ── Firecrawl ──────────────────────────────────────────────────────────────────


@pytest.mark.pure
def test_firecrawl_reads_the_page_status_before_the_text():
    gone = scraped({"success": True, "data": {"markdown": "Not here", "metadata": {"statusCode": 404}}})
    wall = scraped({"success": True, "data": {"markdown": "Attention Required!", "metadata": {"statusCode": 200}}})
    page = scraped({"success": True, "data": {"markdown": "# Docs", "metadata": {"statusCode": "200"}}})
    refused = scraped({"success": False, "error": "All scraping engines failed"})

    assert (gone.failure.code, gone.failure.status) == (NOT_FOUND, 404)
    assert wall.failure.code == BLOCKED
    assert page.content == "# Docs"
    assert (refused.failure.code, refused.failure.text) == (FETCH_FAILED, "All scraping engines failed")


@pytest.mark.db
async def test_firecrawl_keeps_fetching_after_one_url_was_refused(db, connectors):
    answers = iter([_status_error(429), {"success": True, "data": {"markdown": "# B", "metadata": {}}}])

    def scrape(_params):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    connectors({"firecrawl": FakeConnector(scrape=scrape)})

    outcomes = await FirecrawlEngine().fetch_pages(["https://a.example/", "https://b.example/"])

    assert outcomes["https://a.example/"].failure.code == ENGINE_RATE_LIMITED
    assert outcomes["https://b.example/"].content == "# B"


# ── Tavily ─────────────────────────────────────────────────────────────────────


@pytest.mark.db
async def test_tavily_tells_a_failed_page_from_one_it_did_not_answer(db, connectors):
    tavily = FakeConnector(
        extract={
            "results": [
                {"url": "https://a.example/", "raw_content": "# A"},
                {"url": "https://wall.example/", "raw_content": "Just a moment..."},
            ],
            "failed_results": [{"url": "https://b.example/", "error": "Failed to retrieve content."}],
        }
    )
    connectors({"tavily": tavily})

    outcomes = await TavilyEngine().fetch_pages(
        ["https://a.example/", "https://wall.example/", "https://b.example/", "https://c.example/"]
    )

    assert outcomes["https://a.example/"].content == "# A"
    assert outcomes["https://wall.example/"].failure.code == BLOCKED
    assert outcomes["https://b.example/"].failure.code == FETCH_FAILED
    assert outcomes["https://c.example/"].failure.code == ENGINE_ERROR


@pytest.mark.db
async def test_tavily_search_ranks_the_links_and_passes_the_filters(db, connectors):
    tavily = FakeConnector(
        search={
            "results": [
                {"url": "https://a.example/", "title": "A", "score": 0.9, "content": "about A"},
                {"title": "no url"},
                {"url": "https://b.example/", "title": "B", "score": 0.5, "content": "about B"},
            ]
        }
    )
    connectors({"tavily": tavily})

    hits = await TavilyEngine().search(
        SearchRequest(query="q", max_results=5, include_domains=("a.example",), time_range="week")
    )

    assert [(h.url, h.rank, h.score, h.summary) for h in hits] == [
        ("https://a.example/", 1, 0.9, "about A"),
        ("https://b.example/", 2, 0.5, "about B"),
    ]
    params = tavily.calls[0][1]
    assert (params.include_domains, params.time_range, params.max_results) == (["a.example"], "week", 5)


# ── Grok ───────────────────────────────────────────────────────────────────────


@pytest.mark.db
async def test_grok_keeps_only_the_links_its_search_visited(db, connectors):
    answer = {
        "output": [
            {"type": "web_search_call", "action": {"sources": [{"url": "https://real.example/"}]}},
            {
                "type": "message",
                "content": [
                    {
                        "text": (
                            '{"links": [{"url": "https://real.example", "title": "R", "summary": "s", '
                            '"reason": "r", "relevance": 0.8}, {"url": "https://invented.example/", '
                            '"title": "I", "summary": "s", "reason": "r", "relevance": 0.9}]}'
                        )
                    }
                ],
            },
        ]
    }
    connectors({"xai": FakeConnector(responses=answer)})

    hits = await XaiSearchEngine().search(SearchRequest(query="q", max_results=5))

    assert [(h.url, h.score, h.meta) for h in hits] == [("https://real.example", 0.8, {"reason": "r"})]
