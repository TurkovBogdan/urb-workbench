"""Fetch routes: codes, zones, the policy, the options of the settings and the fallback pass.

A route is an engine with a connection; the policy is the primary route, the fallback and their
zones. The pure part (codes, zones, the choice of a route) goes without a database; the options
and connections — on access records; the pass itself — through ``fetching.refetch`` on stub
engines that remember which urls they got. Why a page has no material is read from its last
attempt in the fetch log.
"""

from __future__ import annotations

from typing import Any

import pytest

from src.modules.core_connectors import service as connectors_service
from src.modules.web_search import settings
from src.modules.web_search.constants import (
    ACCESS_DENIED,
    EMPTY,
    ENGINE_TIMEOUT,
    NOT_FOUND,
    ROUTE_UNAVAILABLE,
    STATUS_DONE,
    STATUS_ERROR,
    TIMEOUT,
    UPSTREAM_DOWN,
)
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import page_body as page_body_crud
from src.modules.web_search.crud import page_fetch as page_fetch_crud
from src.modules.web_search.errors import FetchRouteUnavailableError, UnknownEngineError
from src.modules.web_search.providers import registry
from src.modules.web_search.providers.base import Failure, FetchOutcome
from src.modules.web_search.services import fetching
from src.modules.web_search.services.fetch_routes import (
    NO_FALLBACK,
    FetchPolicy,
    FetchRoute,
    fallback_route_options,
    load_policy,
    matching_zone,
    normalized_zones,
    resolve_route,
    route_options,
    split_route_code,
)
from src.modules.web_search.urls import punycode

from tests.modules.web_search.conftest import FetchStub


def _failed(code: str) -> FetchOutcome:
    return FetchOutcome(failure=Failure(code))


def _route(code: str) -> FetchRoute:
    return FetchRoute(code=code, engine=FetchStub(code), access_id=None, ready=True)


# ── codes and zones ───────────────────────────────────────────────────────────


@pytest.mark.pure
def test_a_route_code_names_an_engine_and_optionally_its_connection():
    assert split_route_code("tavily") == ("tavily", None)
    assert split_route_code("simple_web_scraper:6") == ("simple_web_scraper", 6)
    with pytest.raises(UnknownEngineError):
        split_route_code("simple_web_scraper:vpn")
    with pytest.raises(UnknownEngineError):
        split_route_code("simple_web_scraper:")


@pytest.mark.pure
def test_zones_compare_in_the_form_hosts_are_kept():
    assert normalized_zones([".рф", "*.Example.RU", "пример.рф"]) == (
        "xn--p1ai",
        "example.ru",
        "xn--e1afmkfd.xn--p1ai",
    )


@pytest.mark.pure
def test_a_zone_covers_the_host_and_its_subdomains_only():
    zones = ("ru", "example.ru")

    assert matching_zone("example.ru", zones) == "example.ru"  # the narrowest
    assert matching_zone("news.example.ru", zones) == "example.ru"
    assert matching_zone("site.ru", zones) == "ru"
    assert matching_zone("nonru.com", zones) is None  # the tail of a label is no zone
    assert matching_zone(None, zones) is None


@pytest.mark.pure
def test_blank_and_broken_zones_are_dropped_not_fatal():
    zones = normalized_zones(["", "  ", ".ru", "a..b", "x" * 64 + ".com", "*.example.com"])

    assert zones == ("ru", "example.com")  # a label over 63 characters is no domain


# ── the choice of a route ─────────────────────────────────────────────────────


@pytest.mark.pure
def test_a_page_outside_the_zones_goes_to_the_primary_with_the_fallback_behind_it():
    primary, fallback = _route("main"), _route("spare")

    assert FetchPolicy(primary, fallback).route_for("site.com") == (primary, True)
    assert FetchPolicy(primary).route_for("site.com") == (primary, False)


@pytest.mark.pure
def test_a_fallback_zone_sends_the_page_straight_to_the_fallback():
    primary, fallback = _route("main"), _route("spare")
    policy = FetchPolicy(primary, fallback, fallback_zones=("ru", "xn--p1ai"))

    assert policy.route_for("site.ru") == (fallback, False)
    assert policy.route_for("xn--80a.xn--p1ai") == (fallback, False)
    assert policy.route_for("site.com") == (primary, True)


@pytest.mark.pure
def test_the_narrower_zone_wins_when_both_sides_claim_a_host():
    primary, fallback = _route("main"), _route("spare")
    policy = FetchPolicy(primary, fallback, primary_zones=("example.ru",), fallback_zones=("ru",))

    assert policy.route_for("news.example.ru") == (primary, False)
    assert policy.route_for("other.ru") == (fallback, False)


@pytest.mark.pure
def test_fallback_zones_mean_nothing_without_a_fallback():
    primary = _route("main")

    assert FetchPolicy(primary, fallback_zones=("ru",)).route_for("site.ru") == (primary, False)


@pytest.mark.pure
def test_an_unready_fallback_takes_no_overflow_but_keeps_its_zones():
    primary = _route("main")
    fallback = FetchRoute(code="spare", engine=FetchStub("spare"), access_id=None, ready=False)
    policy = FetchPolicy(primary, fallback, fallback_zones=("ru",))

    assert policy.route_for("site.com") == (primary, False)
    assert policy.route_for("site.ru") == (fallback, False)


@pytest.mark.pure
def test_the_same_zone_on_both_sides_goes_to_the_primary():
    primary, fallback = _route("main"), _route("spare")
    policy = FetchPolicy(primary, fallback, primary_zones=("ru",), fallback_zones=("ru",))

    assert policy.route_for("site.ru") == (primary, False)


@pytest.mark.pure
def test_a_zone_typed_in_cyrillic_meets_a_host_however_it_came():
    primary, fallback = _route("main"), _route("spare")
    policy = FetchPolicy(primary, fallback, fallback_zones=normalized_zones([".РФ"]))

    assert policy.route_for("xn--e1afmkfd.xn--p1ai") == (fallback, False)
    assert policy.route_for("пример.рф") == (fallback, False)
    assert punycode("пример.рф") == "xn--e1afmkfd.xn--p1ai"


# ── the options of the settings and the connections ──────────────────────────


@pytest.mark.db
async def test_each_scraper_connection_becomes_its_own_option_labelled_without_words(db):
    direct = await connectors_service.create_access(
        connector="simple_web_scraper", title="Direct", values={}
    )
    untitled = await connectors_service.create_access(connector="simple_web_scraper", values={})

    options = dict(await route_options())

    assert options["tavily"] == "Tavily"  # one connection or none — nothing to choose between
    # The default stands under the engine's code — the code the setting keeps by default
    assert options["simple_web_scraper"] == "SimpleWebScraper · Direct"
    assert f"simple_web_scraper:{direct.id}" not in options
    assert options[f"simple_web_scraper:{untitled.id}"] == "SimpleWebScraper · 2"


@pytest.mark.db
async def test_a_single_connection_is_offered_only_as_its_engine_and_none_leads_the_fallback(db):
    await connectors_service.create_access(connector="simple_web_scraper", title="Direct", values={})

    codes = [code for code, _ in await route_options()]
    fallback = await fallback_route_options()

    assert "simple_web_scraper" in codes
    assert not any(code.startswith("simple_web_scraper:") for code in codes)
    assert fallback[0] == (NO_FALLBACK, "None")
    assert [code for code, _ in fallback[1:]] == codes


@pytest.mark.db
async def test_a_route_goes_through_the_named_connection_of_its_own_connector_only(db):
    direct = await connectors_service.create_access(connector="simple_web_scraper", values={})
    vpn = await connectors_service.create_access(
        connector="simple_web_scraper", values={"base_url": "http://127.0.0.1:19021"}
    )
    foreign = await connectors_service.create_access(connector="tavily", values={"api_key": "k"})

    by_default = await resolve_route("simple_web_scraper")
    named = await resolve_route(f"simple_web_scraper:{vpn.id}")
    other_vendor = await resolve_route(f"simple_web_scraper:{foreign.id}")

    assert (by_default.access_id, by_default.ready) == (direct.id, True)
    assert (named.access_id, named.ready) == (vpn.id, True)
    # One vendor's key never goes to another: a foreign record makes the route not ready
    assert (other_vendor.access_id, other_vendor.ready) == (None, False)


@pytest.mark.db
async def test_a_disabled_deleted_or_missing_connection_makes_its_route_not_ready(db):
    await connectors_service.create_access(connector="simple_web_scraper", values={})
    vpn = await connectors_service.create_access(connector="simple_web_scraper", values={})
    gone = await connectors_service.create_access(connector="simple_web_scraper", values={})
    await connectors_service.update_access(vpn.id, enabled=False)
    await connectors_service.delete_access(gone.id)

    disabled = await resolve_route(f"simple_web_scraper:{vpn.id}")
    deleted = await resolve_route(f"simple_web_scraper:{gone.id}")
    nothing = await resolve_route("firecrawl")  # the connector has no connection at all

    assert (disabled.access_id, disabled.ready) == (vpn.id, False)
    assert deleted.ready is False  # a visible error, not a quiet move to the next connection
    assert (nothing.access_id, nothing.ready) == (None, False)


@pytest.mark.db
async def test_a_policy_survives_a_setting_that_names_no_engine(db):
    # A code renamed after it was written into the setting, say
    policy = await load_policy("web_scrapper", NO_FALLBACK, [], [".РФ", ""])

    assert (policy.primary.code, policy.primary.engine, policy.primary.ready) == ("web_scrapper", None, False)
    assert policy.fallback is None
    assert policy.any_ready is False


# ── the pass by the policy ────────────────────────────────────────────────────


@pytest.fixture
def routes(monkeypatch):
    """Install stub engines and the policy of the settings: ``routes(main, spare, zones…)``.

    The routes are judged within one round: without retries a page ends where the policy leaves
    it. What a retry adds is ``test_retry.py``'s.
    """

    def install(
        main: FetchStub,
        spare: FetchStub | None = None,
        *,
        main_zones: tuple[str, ...] = (),
        spare_zones: tuple[str, ...] = (),
    ) -> None:
        monkeypatch.setitem(registry.fetch_engines._engines, main.code, main)
        if spare is not None:
            monkeypatch.setitem(registry.fetch_engines._engines, spare.code, spare)
        monkeypatch.setattr(settings, "fetch_engine", lambda: main.code)
        monkeypatch.setattr(settings, "fetch_engine_fallback", lambda: spare.code if spare else NO_FALLBACK)
        monkeypatch.setattr(settings, "fetch_engine_zones", lambda: main_zones)
        monkeypatch.setattr(settings, "fetch_engine_fallback_zones", lambda: spare_zones)
        monkeypatch.setattr(settings, "fetch_retries", lambda: 0)

    return install


async def _pages(*urls: str) -> dict[str, Any]:
    return {url: await page_crud.page_upsert(url) for url in urls}


async def _refetched(pages: dict[str, Any], **kwargs: Any) -> dict[str, dict[str, Any]]:
    """Refetch, then each page's status, text and last attempt."""
    await fetching.refetch([page.code for page in pages.values()], **kwargs)
    last = await page_fetch_crud.page_fetch_last_by_page_codes([page.code for page in pages.values()])
    states = {}
    for url, page in pages.items():
        row = await page_crud.page_get(page.code)
        attempt = last.get(page.code)
        states[url] = {
            "status": row.status,
            "body": await page_body_crud.page_body_get(page.code),
            "engine": attempt.fetch_engine if attempt else None,
            "access": attempt.fetch_access_id if attempt else None,
            "error": attempt.error if attempt else None,
        }
    return states


@pytest.mark.db
async def test_a_page_the_primary_could_not_get_goes_to_the_fallback(db, routes):
    url = "https://wall.com/a"
    main = FetchStub("main", pages={url: _failed(ACCESS_DENIED)})
    spare = FetchStub("spare", pages={url: FetchOutcome(content="# A")})
    routes(main, spare)

    page = (await _refetched(await _pages(url)))[url]

    assert (page["status"], page["body"], page["engine"], page["error"]) == (STATUS_DONE, "# A", "spare", None)
    assert main.seen == [url] and spare.seen == [url]
    # Both attempts stay in the log: the primary's refusal and the fallback's success
    page_code = (await page_crud.page_upsert(url)).code
    assert [(f.fetch_engine, f.error) for f in await page_fetch_crud.page_fetch_list_by_page(page_code)] == [
        ("spare", None),
        ("main", ACCESS_DENIED),
    ]


@pytest.mark.db
async def test_a_missing_page_does_not_go_to_the_fallback(db, routes):
    url = "https://gone.com/a"
    main = FetchStub("main", pages={url: _failed(NOT_FOUND)})
    spare = FetchStub("spare", pages={url: FetchOutcome(content="# never")})
    routes(main, spare)

    page = (await _refetched(await _pages(url)))[url]

    assert (page["status"], page["error"]) == (STATUS_ERROR, NOT_FOUND)
    assert spare.seen == []  # the page is gone — another path does not change that


@pytest.mark.db
async def test_a_fallback_zone_page_skips_the_primary_and_gets_no_second_try(db, routes):
    ru, com = "https://site.ru/a", "https://site.com/a"
    main = FetchStub("main", pages={com: FetchOutcome(content="# com")})
    spare = FetchStub("spare", pages={ru: _failed(TIMEOUT)})
    routes(main, spare, spare_zones=normalized_zones([".ru"]))

    pages = await _refetched(await _pages(ru, com))

    assert main.seen == [com]  # the primary never sees .ru
    assert spare.seen == [ru]
    assert (pages[ru]["status"], pages[ru]["error"]) == (STATUS_ERROR, TIMEOUT)
    assert pages[com]["status"] == STATUS_DONE


@pytest.mark.db
async def test_a_primary_zone_page_is_not_handed_to_the_fallback(db, routes):
    url = "https://example.org/a"
    main = FetchStub("main", pages={url: _failed(UPSTREAM_DOWN)})
    spare = FetchStub("spare", pages={url: FetchOutcome(content="# spare")})
    routes(main, spare, main_zones=normalized_zones([".org"]))

    page = (await _refetched(await _pages(url)))[url]

    assert (page["status"], page["error"]) == (STATUS_ERROR, UPSTREAM_DOWN)
    assert spare.seen == []


@pytest.mark.db
async def test_pages_of_an_unready_primary_go_to_the_fallback_with_the_reason_logged(db, routes):
    url = "https://site.com/a"
    main = FetchStub("main", ready=False)
    spare = FetchStub("spare", pages={url: FetchOutcome(content="# spare")})
    routes(main, spare)

    page = (await _refetched(await _pages(url)))[url]

    assert (page["status"], page["engine"]) == (STATUS_DONE, "spare")
    assert main.seen == []  # a route that is not ready does not go to the network
    page_code = (await page_crud.page_upsert(url)).code
    assert [(f.fetch_engine, f.error) for f in await page_fetch_crud.page_fetch_list_by_page(page_code)][-1] == (
        "main",
        ROUTE_UNAVAILABLE,
    )


@pytest.mark.db
async def test_a_page_keeps_the_reason_of_the_primary_when_the_fallback_is_unready(db, routes):
    url = "https://wall.com/a"
    main = FetchStub("main", pages={url: _failed(ACCESS_DENIED)})
    spare = FetchStub("spare", ready=False)
    routes(main, spare)

    page = (await _refetched(await _pages(url)))[url]

    # The fallback never went — the reason stays with the one that did
    assert (page["status"], page["error"], page["engine"]) == (STATUS_ERROR, ACCESS_DENIED, "main")
    assert spare.seen == []


@pytest.mark.db
async def test_refetch_refuses_before_the_network_when_no_route_is_ready(db, routes):
    routes(FetchStub("main", ready=False), FetchStub("spare", ready=False))
    pages = await _pages("https://site.com/a")

    with pytest.raises(FetchRouteUnavailableError, match="fetch_engine_disabled"):
        await fetching.refetch([page.code for page in pages.values()])

    assert await page_fetch_crud.page_fetch_list_by_page(next(iter(pages.values())).code) == []


@pytest.mark.db
async def test_a_route_named_by_the_launch_replaces_the_policy_without_a_fallback(db, routes):
    url = "https://wall.com/a"
    main = FetchStub("main", pages={url: _failed(ACCESS_DENIED)})
    spare = FetchStub("spare", pages={url: FetchOutcome(content="# A")})
    routes(main, spare)

    page = (await _refetched(await _pages(url), fetch_route="main"))[url]

    assert (page["status"], page["error"]) == (STATUS_ERROR, ACCESS_DENIED)
    assert spare.seen == []


@pytest.mark.db
async def test_only_the_failed_pages_of_a_batch_go_to_the_fallback(db, routes):
    urls = [f"https://site{i}.com/" for i in range(5)]
    main = FetchStub(
        "main",
        per_request=2,
        pages={
            urls[0]: FetchOutcome(content="# 0"),
            urls[1]: _failed(TIMEOUT),
            urls[2]: FetchOutcome(content="# 2"),
            urls[3]: _failed(ACCESS_DENIED),
            urls[4]: FetchOutcome(content="# 4"),
        },
    )
    spare = FetchStub("spare", pages={urls[1]: FetchOutcome(content="# 1")})
    routes(main, spare)

    pages = await _refetched(await _pages(*urls))

    assert sorted(len(batch) for batch in main.batches) == [1, 2, 2]  # the primary's batches of 2
    assert len(spare.batches) == 1 and sorted(spare.seen) == [urls[1], urls[3]]
    assert [(pages[u]["status"], pages[u]["engine"]) for u in (urls[0], urls[2], urls[4])] == [
        (STATUS_DONE, "main")
    ] * 3
    assert (pages[urls[1]]["status"], pages[urls[1]]["body"]) == (STATUS_DONE, "# 1")
    # The fallback did not get it either — the reason is the fallback's, not the primary's
    assert (pages[urls[3]]["status"], pages[urls[3]]["error"]) == (STATUS_ERROR, EMPTY)


@pytest.mark.db
async def test_a_failed_batch_goes_to_the_fallback_and_its_failure_is_named(db, routes):
    import httpx

    url = "https://site.com/a"
    request = httpx.Request("POST", "http://127.0.0.1:19020/api/1.0/scrap/batch")
    main = FetchStub("main", raises=httpx.ConnectError("daemon down", request=request))
    spare = FetchStub("spare", raises=httpx.ReadTimeout("spare down", request=request))
    routes(main, spare)

    page = (await _refetched(await _pages(url)))[url]

    assert spare.seen == [url]  # a failed batch of the primary hands its pages to the fallback
    assert (page["status"], page["error"], page["engine"]) == (STATUS_ERROR, ENGINE_TIMEOUT, "spare")


@pytest.mark.db
async def test_a_page_remembers_the_connection_that_fetched_it(db, monkeypatch):
    direct = await connectors_service.create_access(connector="simple_web_scraper", values={})
    vpn = await connectors_service.create_access(connector="simple_web_scraper", values={})
    ru, com = "https://site.ru/a", "https://site.com/a"
    engine = FetchStub(
        "simple_web_scraper",
        pages={ru: FetchOutcome(content="# ru"), com: FetchOutcome(content="# com")},
    )
    monkeypatch.setitem(registry.fetch_engines._engines, engine.code, engine)
    monkeypatch.setattr(settings, "fetch_engine", lambda: "simple_web_scraper")
    monkeypatch.setattr(settings, "fetch_engine_fallback", lambda: f"simple_web_scraper:{vpn.id}")
    monkeypatch.setattr(settings, "fetch_engine_zones", lambda: ())
    monkeypatch.setattr(settings, "fetch_engine_fallback_zones", lambda: (".ru",))

    pages = await _refetched(await _pages(ru, com))

    assert (pages[com]["access"], pages[ru]["access"]) == (direct.id, vpn.id)
    assert sorted(engine.accesses) == sorted([direct.id, vpn.id])


@pytest.mark.pure
def test_the_refetch_chunk_follows_the_engine_of_a_route_code(monkeypatch):
    monkeypatch.setattr(settings, "fetch_engine", lambda: "simple_web_scraper:7")
    monkeypatch.setattr(settings, "fetch_concurrency", lambda: 3)

    assert fetching.refetch_chunk_size() == 30  # 10 pages per scraper request × 3


@pytest.mark.pure
def test_the_refetch_chunk_of_an_unregistered_engine_is_one_page_a_request(monkeypatch):
    monkeypatch.setattr(settings, "fetch_engine", lambda: "retired_engine")
    monkeypatch.setattr(settings, "fetch_concurrency", lambda: 4)

    assert fetching.refetch_chunk_size() == 4


@pytest.mark.pure
def test_an_unreadable_route_code_for_the_chunk_is_an_unknown_engine():
    with pytest.raises(UnknownEngineError):
        fetching.refetch_chunk_size(fetch_route="simple_web_scraper:vpn")
