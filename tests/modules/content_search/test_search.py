"""A search run: the slot, the statuses, the results and the pages, and how a failure ends it."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from src.modules.content_search import settings
from src.modules.content_search.constants import (
    QUERY_MAX,
    QUERY_PROCESSING_TTL,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.crud import query as query_crud
from src.modules.content_search.crud import query_result as result_crud
from src.modules.content_search.providers.base import FetchOutcome, SearchHit
from src.modules.content_search.services import searcher as searcher_module
from src.modules.content_search.services.searcher import Searcher

from tests.modules.content_search.conftest import FetchStub, FinderStub


@pytest.mark.db
async def test_a_run_keeps_its_results_and_fetches_its_pages(db, engines):
    finder = FinderStub(
        [
            SearchHit(url="https://a.example/", rank=1, title="A", score=0.9, summary="about A"),
            SearchHit(url="https://b.example/", rank=2, title="B", summary="about B", meta={"reason": "r"}),
            SearchHit(url="mailto:x@example.com", rank=3),
        ]
    )
    fetcher = FetchStub("fetcher", pages={"https://a.example/": FetchOutcome(content="# A")})
    engines(finder, fetcher)

    run = await Searcher.search("what is a", max_results=7, include_domains=["a.example"])

    assert (run.status, run.search_engine, run.fetch_route) == (STATUS_DONE, "finder", None)
    assert run.params == {"max_results": 7, "include_domains": ["a.example"]}
    assert finder.requests[0].max_results == 7
    results = await result_crud.results_with_pages(run.code)
    assert [(r.rank, p.url, p.title, r.meta) for r, p in results] == [
        (1, "https://a.example/", "A", None),
        (2, "https://b.example/", "B", {"reason": "r"}),
    ]
    assert [p.status for _, p in results] == [STATUS_DONE, STATUS_ERROR]


@pytest.mark.db
async def test_a_page_already_done_is_reused_not_fetched_again(db, engines):
    hit = SearchHit(url="https://a.example/", rank=1)
    fetcher = FetchStub("fetcher", pages={"https://a.example/": FetchOutcome(content="# A")})
    engines(FinderStub([hit]), fetcher)

    await Searcher.search("first")
    await Searcher.search("second")

    assert fetcher.seen == ["https://a.example/"]


@pytest.mark.db
async def test_a_failed_search_engine_closes_the_run_with_its_status_and_reason(db, engines):
    request = httpx.Request("POST", "https://api.example.com/v2/search")
    response = httpx.Response(429, text="Too many", headers={"Retry-After": "12"}, request=request)
    engines(FinderStub(raises=httpx.HTTPStatusError("429", request=request, response=response)))

    run = await Searcher.search("q")

    assert (run.status, run.error_status) == (STATUS_ERROR, 429)
    assert run.error_text == "HTTP 429 on api.example.com/v2/search: Too many; Retry-After: 12"


@pytest.mark.db
async def test_a_search_engine_without_access_fails_the_run_before_any_slot(db, engines):
    engines(FinderStub(ready=False))

    run = await Searcher.search("q")

    assert (run.status, run.error_status) == (STATUS_ERROR, None)
    assert "no ready access" in run.error_text


@pytest.mark.db
async def test_an_unknown_engine_is_refused_before_any_row(db, engines):
    engines(FinderStub())

    with pytest.raises(KeyError):
        await Searcher.search("q", search_engine="nope")
    with pytest.raises(KeyError):
        await Searcher.search("q", fetch_route="nope")

    assert await query_crud.query_count() == 0


@pytest.mark.db
@pytest.mark.parametrize("query", ["", "  \n\t "], ids=["empty", "blank"])
async def test_a_query_with_nothing_to_search_for_is_refused_before_any_row(db, engines, query):
    """Sent on, a blank query comes back from the engine as a failed run — the HTTP launch refuses
    it, and so does the service, for the callers without that layer."""
    finder = FinderStub()
    engines(finder)

    with pytest.raises(ValueError, match="empty"):
        await Searcher.search(query)

    assert finder.requests == []
    assert await query_crud.query_count() == 0


@pytest.mark.db
async def test_a_query_over_the_limit_is_refused_before_any_row(db, engines):
    finder = FinderStub()
    engines(finder)

    with pytest.raises(ValueError, match=str(QUERY_MAX)):
        await Searcher.search("x" * (QUERY_MAX + 1))

    assert finder.requests == []
    assert await query_crud.query_count() == 0


@pytest.mark.db
async def test_the_query_goes_out_and_stays_on_the_run_trimmed(db, engines):
    finder = FinderStub()
    engines(finder)

    run = await Searcher.search("  what is a \n")

    assert (run.query, finder.requests[0].query) == ("what is a", "what is a")


@pytest.mark.db
async def test_a_route_named_by_the_launch_is_kept_on_the_run(db, engines):
    engines(FinderStub(), FetchStub("fetcher"))

    run = await Searcher.search("q", fetch_route="fetcher")

    assert run.fetch_route == "fetcher"


@pytest.mark.db
async def test_a_run_waits_for_a_slot_instead_of_failing(db, engines, monkeypatch):
    engines(FinderStub())
    monkeypatch.setattr(settings, "max_concurrent_searches", lambda: 1)
    monkeypatch.setattr(searcher_module, "SLOT_POLL_MIN_SECONDS", 0)
    monkeypatch.setattr(searcher_module, "SLOT_POLL_MAX_SECONDS", 0)
    # The only slot is taken for three looks, then freed — counted, not raced on the database
    looks: list[str] = []

    async def busy_slots(search_engine, *, since):
        looks.append(search_engine)
        return 1 if len(looks) <= 3 else 0

    monkeypatch.setattr(searcher_module.query_crud, "query_busy_slots", busy_slots)

    run = await Searcher.search("next")

    assert run.status == STATUS_DONE
    assert looks == ["finder"] * 4


@pytest.mark.db
async def test_a_run_of_a_dead_process_holds_no_slot(db, engines, monkeypatch):
    engines(FinderStub())
    monkeypatch.setattr(settings, "max_concurrent_searches", lambda: 1)
    stuck = await query_crud.query_create(search_engine="finder", fetch_route=None, query="stuck", params=None)
    await query_crud.query_move(stuck.code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,))
    # Its process died long ago: the status stands older than the term
    monkeypatch.setattr(
        searcher_module, "_slot_cutoff", lambda: searcher_module.utc_now() + QUERY_PROCESSING_TTL
    )

    run = await asyncio.wait_for(Searcher.search("next"), timeout=2)

    assert run.status == STATUS_DONE


@pytest.mark.db
async def test_a_run_the_reaper_closed_while_it_waited_does_not_come_back(db, engines, monkeypatch):
    engines(FinderStub([SearchHit(url="https://a.example/", rank=1)]))
    row, request, engine, policy = await Searcher._prepare("q", None, None, None, (), (), None)
    await query_crud.query_move(row.code, to=STATUS_ERROR, expected=(STATUS_PENDING,), error_text="reaped")

    await searcher_module._run(row.code, request, engine, policy)

    closed = await query_crud.query_get(row.code)
    assert (closed.status, closed.error_text) == (STATUS_ERROR, "reaped")
    assert await result_crud.results_with_pages(row.code) == []


@pytest.mark.db
async def test_submit_answers_at_once_and_the_run_finishes_in_the_background(db, engines):
    engines(FinderStub([SearchHit(url="https://a.example/", rank=1)]))

    row = await Searcher.submit("q")

    assert row.status == STATUS_PENDING
    # Wait on the task, not by polling: the in-memory database is one connection
    await asyncio.gather(*list(searcher_module._BACKGROUND_TASKS))
    assert (await query_crud.query_get(row.code)).status == STATUS_DONE
    assert len(await page_crud.page_list()) == 1
