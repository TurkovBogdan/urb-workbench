"""HTTP API of ``web_search``: the lists, the details, the launch and the refusals by code."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.api import register_exception_handlers
from src.modules.core_connectors import service as connectors_service
from src.modules.web_search import settings
from src.modules.web_search.api import router
from src.modules.web_search.constants import (
    BLOCKED,
    MAX_RESULTS_MAX,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
    TIMEOUT,
)
from src.modules.web_search.crud import fetching as fetching_crud
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import page_fetch as page_fetch_crud
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.providers import registry
from src.modules.web_search.providers.base import Failure, FetchOutcome, SearchHit
from src.modules.web_search.services import search as search_service

from tests.modules.web_search.conftest import FetchStub, FinderStub

BASE = "/internal/web-search"


def _app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)
    # The prefix mirrors the production one (``WebSearchModule.internal_router_prefix``).
    app.include_router(router, prefix=BASE)
    return app


@pytest.fixture
async def client(db):
    async with AsyncClient(transport=ASGITransport(app=_app()), base_url="http://test") as c:
        yield c


async def _background_done() -> None:
    """Wait for the runs ``submit`` put in the background. Waiting on the tasks, not polling the
    database: the in-memory test database is one connection, and two sessions on it at once step
    on each other's transactions."""
    await asyncio.gather(*list(search_service._BACKGROUND_TASKS))


@pytest.mark.db
async def test_a_launch_answers_202_with_the_pending_run_and_the_run_finishes(client, engines):
    fetcher = FetchStub(
        "fetcher",
        pages={
            "https://a.example/": FetchOutcome(content="# A"),
            "https://b.example/": FetchOutcome(failure=Failure(BLOCKED, 403, "wall")),
        },
    )
    engines(
        FinderStub(
            [
                SearchHit(url="https://a.example/", rank=1, title="A", summary="about A"),
                SearchHit(url="https://b.example/", rank=2),
            ]
        ),
        fetcher,
    )

    launched = await client.post(f"{BASE}/searches", json={"query": "  docs  ", "max_results": 3})

    assert launched.status_code == 202
    row = launched.json()
    assert row["code"].startswith("WEB_SEARCH@") and row["status"] == STATUS_PENDING and row["query"] == "docs"
    await _background_done()

    detail = (await client.get(f"{BASE}/searches/{row['code']}")).json()
    assert detail["status"] == STATUS_DONE and detail["params"] == {"max_results": 3}
    assert [(r["rank"], r["page_url"], r["page_status"], r["page_code"][:9]) for r in detail["results"]] == [
        (1, "https://a.example/", STATUS_DONE, "WEB_PAGE@"),
        (2, "https://b.example/", STATUS_ERROR, "WEB_PAGE@"),
    ]

    pages = (await client.get(f"{BASE}/pages", params={"sort_by": "url", "sort_dir": "asc"})).json()
    assert pages["total"] == 2
    assert [(p["url"], p["last_error"]) for p in pages["items"]] == [
        ("https://a.example/", None),
        ("https://b.example/", BLOCKED),
    ]

    blocked_code = pages["items"][1]["code"]
    page = (await client.get(f"{BASE}/pages/{blocked_code.lower()}")).json()
    assert page["body"] is None
    assert [(f["fetch_engine"], f["error"], f["error_status"], f["error_text"]) for f in page["fetches"]] == [
        ("fetcher", BLOCKED, 403, "wall")
    ]


@pytest.mark.db
async def test_the_lists_filter_and_page(client):
    for index in range(3):
        await search_crud.search_create(search_engine="tavily", fetch_route=None, query=f"query {index}", params=None)
    await page_crud.page_upsert("https://a.example/x")
    await page_crud.page_upsert("https://b.example/x")

    runs = (
        await client.get(f"{BASE}/searches", params={"page_size": 2, "page": 2, "sort_by": "query", "sort_dir": "asc"})
    ).json()
    found = (await client.get(f"{BASE}/searches", params={"query": "QUERY 1"})).json()
    by_host = (await client.get(f"{BASE}/pages", params={"host": "b.example"})).json()

    assert (runs["total"], [row["query"] for row in runs["items"]]) == (3, ["query 2"])
    assert (found["total"], [row["query"] for row in found["items"]]) == (1, ["query 1"])
    assert [row["url"] for row in by_host["items"]] == ["https://b.example/x"]


@pytest.mark.db
async def test_a_cyrillic_filter_finds_its_runs_in_any_case(client):
    await search_crud.search_create(search_engine="tavily", fetch_route=None, query="Цены на ЭНЕРГИЮ", params=None)
    await search_crud.search_create(search_engine="tavily", fetch_route=None, query="energy prices", params=None)

    found = (await client.get(f"{BASE}/searches", params={"query": "энергию"})).json()

    assert (found["total"], [row["query"] for row in found["items"]]) == (1, ["Цены на ЭНЕРГИЮ"])


@pytest.mark.db
async def test_unknown_codes_and_engines_are_refused_by_code(client, engines):
    engines(FinderStub())

    missing = await client.get(f"{BASE}/searches/WEB_SEARCH@0000000000")
    foreign = await client.get(f"{BASE}/searches/WEB_PAGE@0000000000")
    no_page = await client.get(f"{BASE}/pages/0000000000")
    unknown = await client.post(f"{BASE}/searches", json={"query": "q", "search_engine": "nope"})
    empty = await client.post(f"{BASE}/searches", json={"query": "   "})

    assert (missing.status_code, missing.json()["code"]) == (404, "web_search.search.not_found")
    assert foreign.status_code == 400
    assert (no_page.status_code, no_page.json()["code"]) == (404, "web_search.page.not_found")
    assert (unknown.status_code, unknown.json()["code"]) == (400, "web_search.engine.unknown")
    assert empty.status_code == 422
    assert await search_crud.search_count() == 0


@pytest.mark.db
async def test_a_retired_word_of_a_code_finds_the_same_run_and_page(client):
    run = await search_crud.search_create(search_engine="tavily", fetch_route=None, query="q", params=None)
    page = await page_crud.page_upsert("https://a.example/")

    by_old_search = await client.get(f"{BASE}/searches/SEARCH@{run.code}")
    by_old_page = await client.get(f"{BASE}/pages/page@{page.code.lower()}")

    assert (by_old_search.status_code, by_old_search.json()["code"]) == (200, f"WEB_SEARCH@{run.code}")
    assert (by_old_page.status_code, by_old_page.json()["code"]) == (200, f"WEB_PAGE@{page.code}")


@pytest.mark.db
async def test_a_key_error_inside_a_launch_is_a_failure_not_an_unknown_engine(db, engines, monkeypatch):
    engines(FinderStub())

    async def broken_create(**fields):
        raise KeyError("params")

    monkeypatch.setattr(search_crud, "search_create", broken_create)
    transport = ASGITransport(app=_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        answer = await client.post(f"{BASE}/searches", json={"query": "q"})

    assert (answer.status_code, answer.json()["code"]) == (500, "internal_error")


@pytest.mark.db
async def test_the_form_gets_the_engines_the_routes_and_its_limits(client):
    await connectors_service.create_access(connector="tavily", values={"api_key": "k"})
    await connectors_service.create_access(connector="simple_web_scraper", title="vpn", values={})
    second = await connectors_service.create_access(connector="simple_web_scraper", title="ru", values={})
    await connectors_service.update_access(second.id, enabled=False)

    info = (await client.get(f"{BASE}/engines")).json()

    search = {option["code"]: option for option in info["search"]}
    fetch = {option["code"]: option for option in info["fetch"]}
    assert (search["tavily"]["label"], search["tavily"]["ready"]) == ("Tavily", True)
    assert search["xai"]["ready"] is False
    assert (fetch["simple_web_scraper"]["label"], fetch["simple_web_scraper"]["ready"]) == (
        "SimpleWebScraper · vpn",
        True,
    )
    assert fetch[f"simple_web_scraper:{second.id}"]["ready"] is False
    assert info["search_default"] == "tavily"
    assert (info["pages_default"], info["pages_max"]) == (10, MAX_RESULTS_MAX)


@pytest.mark.db
async def test_the_forms_default_number_of_links_follows_the_setting(client, monkeypatch):
    monkeypatch.setattr(settings, "default_pages", lambda: 25)

    info = (await client.get(f"{BASE}/engines")).json()

    assert info["pages_default"] == 25


def _sql_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


@pytest.mark.db
async def test_a_waiting_page_tells_when_it_is_retried_and_its_attempts_their_round(
    client, engines, monkeypatch
):
    url = "https://slow.example/"
    fetcher = FetchStub("fetcher", pages={url: FetchOutcome(failure=Failure(TIMEOUT))})
    engines(FinderStub([SearchHit(url=url, rank=1)]), fetcher)
    monkeypatch.setattr(settings, "fetch_retries", lambda: 1)
    run = await search_service.search("q")

    detail = (await client.get(f"{BASE}/searches/{run.code}")).json()
    [line] = detail["results"]
    page = (await client.get(f"{BASE}/pages/{line['page_code']}")).json()

    assert (line["page_status"], line["page_last_error"]) == (STATUS_PENDING, TIMEOUT)
    assert page["retry_at"] == line["page_retry_at"]
    assert _sql_time(page["retry_at"]) - _sql_time(page["status_at"]) == timedelta(minutes=5)
    assert [(f["error"], f["retry"]) for f in page["fetches"]] == [(TIMEOUT, 0)]


@pytest.mark.db
async def test_one_page_is_refetched_by_hand_through_the_route_named(client, engines, monkeypatch):
    url = "https://a.example/"
    fetcher = FetchStub("fetcher", pages={url: FetchOutcome(failure=Failure(BLOCKED))})
    other = FetchStub("other", pages={url: FetchOutcome(content="# A")})
    engines(FinderStub(), fetcher)
    monkeypatch.setitem(registry.fetch_engines._engines, other.code, other)
    page = await page_crud.page_upsert(url)

    answer = await client.post(f"{BASE}/pages/WEB_PAGE@{page.code}/refetch", json={"fetch_route": "other"})

    assert answer.status_code == 200
    body = answer.json()
    assert (body["status"], body["body"]) == (STATUS_DONE, "# A")
    assert [(f["fetch_engine"], f["retry"]) for f in body["fetches"]] == [("other", 0)]
    assert fetcher.seen == []


@pytest.mark.db
async def test_a_refetch_by_hand_is_refused_by_code_before_any_attempt(client, engines):
    fetcher = FetchStub("fetcher", ready=False)
    engines(FinderStub(), fetcher)
    page = await page_crud.page_upsert("https://a.example/")
    busy = await page_crud.page_upsert("https://b.example/")
    await fetching_crud.page_claim_many(
        [busy.code], from_statuses=(STATUS_PENDING,), fetch_engine="fetcher", access_id=None
    )

    not_ready = await client.post(f"{BASE}/pages/{page.code}/refetch")
    unknown = await client.post(f"{BASE}/pages/{page.code}/refetch", json={"fetch_route": "nope"})
    held = await client.post(f"{BASE}/pages/{busy.code}/refetch")
    missing = await client.post(f"{BASE}/pages/0000000000/refetch")

    assert (not_ready.status_code, not_ready.json()["code"]) == (400, "web_search.route.not_ready")
    assert (unknown.status_code, unknown.json()["code"]) == (400, "web_search.engine.unknown")
    assert (held.status_code, held.json()["code"]) == (409, "web_search.page.busy")
    assert (missing.status_code, missing.json()["code"]) == (404, "web_search.page.not_found")
    # A refusal before the network leaves the pages as they were
    assert await page_fetch_crud.page_fetch_list_by_page(page.code) == []
    assert len(await page_fetch_crud.page_fetch_list_by_page(busy.code)) == 1
    assert fetcher.batches == []


@pytest.mark.db
async def test_a_piece_refetches_the_pages_asked_and_leaves_a_held_one_to_its_run(client, engines):
    urls = ["https://a.example/", "https://b.example/", "https://c.example/"]
    fetcher = FetchStub("fetcher", pages={url: FetchOutcome(content=f"# {url}") for url in urls})
    engines(FinderStub(), fetcher)
    pages = [await page_crud.page_upsert(url) for url in urls]
    await fetching_crud.page_claim_many(
        [pages[1].code], from_statuses=(STATUS_PENDING,), fetch_engine="fetcher", access_id=None
    )

    answer = await client.post(
        f"{BASE}/pages/refetch", json={"codes": [f"WEB_PAGE@{page.code}" for page in reversed(pages)]}
    )
    too_many = await client.post(f"{BASE}/pages/refetch", json={"codes": [pages[0].code] * 51})

    assert answer.status_code == 200
    assert [(row["url"], row["status"]) for row in answer.json()] == [
        (urls[2], STATUS_DONE),
        (urls[1], STATUS_PROCESSING),
        (urls[0], STATUS_DONE),
    ]
    assert sorted(fetcher.seen) == [urls[0], urls[2]]
    assert too_many.status_code == 422


@pytest.mark.db
async def test_the_plan_of_a_run_lists_its_pages_without_material(client, engines):
    done, failed = "https://a.example/", "https://b.example/"
    fetcher = FetchStub(
        "fetcher",
        pages={done: FetchOutcome(content="# A"), failed: FetchOutcome(failure=Failure(BLOCKED))},
    )
    engines(FinderStub([SearchHit(url=done, rank=1), SearchHit(url=failed, rank=2)]), fetcher)
    run = await search_service.search("q")

    plan = (await client.get(f"{BASE}/searches/{run.code}/unfetched")).json()
    missing = await client.get(f"{BASE}/searches/0000000000/unfetched")
    unreadable = await client.get(f"{BASE}/searches/{run.code}/unfetched", params={"fetch_route": "fetcher:x"})

    assert [(row["url"], row["status"]) for row in plan["pages"]] == [(failed, STATUS_ERROR)]
    assert plan["chunk_size"] == 50  # ten pages a request, five requests at once
    assert (missing.status_code, missing.json()["code"]) == (404, "web_search.search.not_found")
    assert (unreadable.status_code, unreadable.json()["code"]) == (400, "web_search.engine.unknown")
