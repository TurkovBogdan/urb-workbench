"""Automatic retries: which failed round earns another, the queue in ``pending``, the pause, the
budget of ``fetch_retries``, the round on the attempts and SimpleWebScraper's patient retry."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import update

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.core_connectors.connectors import BUILTIN_CONNECTORS
from src.modules.web_search import settings
from src.modules.web_search.constants import (
    ACCESS_DENIED,
    BLOCKED,
    EMPTY,
    ENGINE_TIMEOUT,
    NOT_FOUND,
    RATE_LIMITED,
    RETRY_ERRORS,
    RETRY_WAVE_MAX,
    ROUTE_UNAVAILABLE,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
    TIMEOUT,
    TOO_LARGE,
    UPSTREAM_DOWN,
)
from src.modules.web_search.crud import fetching as fetching_crud
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import page_body as page_body_crud
from src.modules.web_search.crud import page_fetch as page_fetch_crud
from src.modules.web_search.models import WebSearchPage
from src.modules.web_search.providers import registry
from src.modules.web_search.providers.base import Failure, FetchOutcome, SearchHit
from src.modules.web_search.providers.simple_web_scraper.client import (
    RETRY_LOAD_SECONDS,
    SimpleWebScraperEngine,
    batch_params,
)
from src.modules.web_search.services import fetching
from src.modules.web_search.services import search as search_service
from src.modules.web_search.services.fetch_routes import NO_FALLBACK
from src.modules.web_search.services.retry import retry_delay, retry_due_at, retry_wanted
from src.modules.web_search.tasks.retry_task import RetryTask

from tests.modules.web_search.conftest import FakeConnector, FetchStub, FinderStub

URL = "https://site.example/a"


def _failed(code: str, status: int | None = None) -> FetchOutcome:
    return FetchOutcome(failure=Failure(code, status, f"outcome {code}"))


async def _age(code: str, minutes: int) -> None:
    """Move the page's last status change ``minutes`` into the past — the time a pause needs."""
    async with write_scope() as s:
        await s.execute(
            update(WebSearchPage)
            .where(WebSearchPage.code == code)
            .values(status_at=utc_now() - timedelta(minutes=minutes))
            .execution_options(synchronize_session=False)
        )


async def _state(url: str) -> tuple[str, list[tuple[str | None, int]]]:
    """The page's status and its attempts as (error, round), the newest first."""
    page = await page_crud.page_upsert(url)
    attempts = await page_fetch_crud.page_fetch_list_by_page(page.code)
    return page.status, [(attempt.error, attempt.retry) for attempt in attempts]


@pytest.fixture
def policy(monkeypatch):
    """The settings: stub engines for the primary and the fallback, and the retry budget."""

    def install(main: FetchStub, spare: FetchStub | None = None, *, budget: int = 1) -> None:
        monkeypatch.setitem(registry.fetch_engines._engines, main.code, main)
        if spare is not None:
            monkeypatch.setitem(registry.fetch_engines._engines, spare.code, spare)
        monkeypatch.setattr(settings, "fetch_engine", lambda: main.code)
        monkeypatch.setattr(settings, "fetch_engine_fallback", lambda: spare.code if spare else NO_FALLBACK)
        monkeypatch.setattr(settings, "fetch_engine_zones", lambda: ())
        monkeypatch.setattr(settings, "fetch_engine_fallback_zones", lambda: ())
        monkeypatch.setattr(settings, "fetch_retries", lambda: budget)

    return install


# ── the rules ──────────────────────────────────────────────────────────────────


@pytest.mark.pure
def test_the_pause_doubles_from_five_minutes_up_to_an_hour():
    assert [retry_delay(k) for k in range(1, 7)] == [
        timedelta(minutes=minutes) for minutes in (5, 10, 20, 40, 60, 60)
    ]


@pytest.mark.pure
def test_a_page_is_due_after_the_pause_of_its_next_round():
    failed_at = utc_now()
    assert retry_due_at(failed_at, 0) == failed_at + timedelta(minutes=5)
    assert retry_due_at(failed_at, 2) == failed_at + timedelta(minutes=20)


@pytest.mark.pure
@pytest.mark.parametrize("error", sorted(RETRY_ERRORS))
def test_a_reason_of_the_moment_earns_a_round_while_the_budget_lasts(error):
    def wanted(retry: int, budget: int) -> bool:
        return retry_wanted(error=error, error_status=None, engine_code="tavily", retry=retry, budget=budget)

    assert wanted(retry=0, budget=1)
    assert not wanted(retry=1, budget=1)
    assert not wanted(retry=0, budget=0)


@pytest.mark.pure
@pytest.mark.parametrize("error", [NOT_FOUND, TOO_LARGE, ACCESS_DENIED, BLOCKED, EMPTY])
def test_a_reason_of_the_page_earns_no_round(error):
    assert not retry_wanted(error=error, error_status=None, engine_code="tavily", retry=0, budget=5)


@pytest.mark.pure
def test_an_unready_route_is_retried_but_a_refused_key_is_not():
    def wanted(status: int | None) -> bool:
        return retry_wanted(
            error=ROUTE_UNAVAILABLE, error_status=status, engine_code="tavily", retry=0, budget=1
        )

    assert wanted(None)  # the route never reached the network: someone may switch it on
    assert not wanted(401)  # a key the engine refused does not pass with time


@pytest.mark.pure
def test_an_empty_page_of_simple_web_scraper_earns_one_patient_round():
    def wanted(engine_code: str, retry: int) -> bool:
        return retry_wanted(error=EMPTY, error_status=None, engine_code=engine_code, retry=retry, budget=3)

    assert wanted("simple_web_scraper", 0)
    assert not wanted("simple_web_scraper", 1)  # it has had its patient load already
    assert not wanted("tavily", 0)
    assert not wanted("unknown_engine", 0)


@pytest.mark.pure
def test_a_retried_batch_of_simple_web_scraper_loads_patiently():
    assert batch_params(["u"], retry=0).to_payload() == {"urls": ["u"]}
    assert batch_params(["u"], retry=1).to_payload() == {
        "urls": ["u"],
        "use_idle": True,
        "timeout": RETRY_LOAD_SECONDS,
    }


@pytest.mark.pure
async def test_simple_web_scraper_sends_the_patient_options_on_a_retry(connectors):
    answer = {"results": [{"url": URL, "outcome": "ok", "content": "# a"}]}
    daemon = FakeConnector(scrap_batch=answer)
    connectors({"simple_web_scraper": daemon})
    engine = SimpleWebScraperEngine()

    await engine.fetch_pages([URL], retry=0)
    await engine.fetch_pages([URL], retry=1)

    first, retried = (params for _, params in daemon.calls)
    assert (first.use_idle, first.timeout) == (None, None)
    assert (retried.use_idle, retried.timeout) == (True, RETRY_LOAD_SECONDS)


@pytest.mark.pure
def test_the_retry_task_outlasts_two_waves_at_the_slowest_fetch_call():
    # A wave goes by the primary route, then one by the fallback, and both may be the slowest
    # engine. The task is cancelled at its TTL, so a shorter one would cut the wave it started
    timeout_of = {connector.SERVICE: connector.TIMEOUT for connector in BUILTIN_CONNECTORS}
    slowest_call = max(timeout_of[code] for code in registry.fetch_engines.codes())

    assert RetryTask.TTL > 2 * slowest_call


# ── a run leaves a page waiting ────────────────────────────────────────────────


@pytest.mark.db
async def test_a_page_a_run_could_not_get_for_a_reason_of_the_moment_waits(db, engines, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(TIMEOUT)})
    engines(FinderStub([SearchHit(url=URL, rank=1)]), fetcher)
    policy(fetcher, budget=1)

    run = await search_service.search("q")

    assert run.status == STATUS_DONE
    assert await _state(URL) == (STATUS_PENDING, [(TIMEOUT, 0)])


@pytest.mark.db
async def test_a_reason_of_the_page_closes_it_at_once(db, engines, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(ACCESS_DENIED, 403)})
    engines(FinderStub([SearchHit(url=URL, rank=1)]), fetcher)
    policy(fetcher, budget=3)

    await search_service.search("q")

    assert await _state(URL) == (STATUS_ERROR, [(ACCESS_DENIED, 0)])


@pytest.mark.db
async def test_the_fallback_is_part_of_the_round_and_its_verdict_decides(db, policy):
    main = FetchStub("main", pages={URL: _failed(TIMEOUT)})
    spare = FetchStub("spare", pages={URL: _failed(BLOCKED)})
    policy(main, spare, budget=2)
    page = await page_crud.page_upsert(URL)

    await fetching.refetch([page.code])

    # Both attempts belong to round 0; the fallback's wall is the last word — no retry for it
    assert await _state(URL) == (STATUS_ERROR, [(BLOCKED, 0), (TIMEOUT, 0)])


# ── the retry task ─────────────────────────────────────────────────────────────


async def _waiting(url: str, fetcher: FetchStub) -> str:
    """A page that failed for a reason of the moment in round 0 and now waits."""
    page = await page_crud.page_upsert(url)
    await fetching.refetch([page.code])
    assert (await page_crud.page_get(page.code)).status == STATUS_PENDING
    return page.code


@pytest.mark.db
async def test_a_waiting_page_is_not_retried_before_its_pause(db, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(UPSTREAM_DOWN)})
    policy(fetcher, budget=1)
    code = await _waiting(URL, fetcher)
    await _age(code, 4)

    report = await fetching.retry_waiting()

    assert report.wave == 0 and len(fetcher.batches) == 1
    assert (await page_crud.page_get(code)).status == STATUS_PENDING


@pytest.mark.db
async def test_after_its_pause_a_waiting_page_is_fetched_in_the_next_round(db, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(UPSTREAM_DOWN)})
    policy(fetcher, budget=1)
    code = await _waiting(URL, fetcher)
    await _age(code, 6)
    fetcher.pages[URL] = FetchOutcome(content="# back")

    report = await fetching.retry_waiting()

    assert (report.wave, report.done) == (1, 1)
    assert fetcher.rounds == [0, 1]
    assert await _state(URL) == (STATUS_DONE, [(None, 1), (UPSTREAM_DOWN, 0)])
    assert (await page_crud.page_get(code)).revision == 1


@pytest.mark.db
async def test_the_last_round_of_the_budget_closes_the_page(db, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(RATE_LIMITED, 429)})
    policy(fetcher, budget=1)
    code = await _waiting(URL, fetcher)
    await _age(code, 6)

    report = await fetching.retry_waiting()

    assert (report.wave, report.failed) == (1, 1)
    assert await _state(URL) == (STATUS_ERROR, [(RATE_LIMITED, 1), (RATE_LIMITED, 0)])


@pytest.mark.db
async def test_within_a_larger_budget_a_page_waits_again_for_a_longer_pause(db, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(TIMEOUT)})
    policy(fetcher, budget=2)
    code = await _waiting(URL, fetcher)
    await _age(code, 6)
    assert (await fetching.retry_waiting()).waiting == 1

    await _age(code, 6)
    assert (await fetching.retry_waiting()).wave == 0  # round 2 waits ten minutes, not five
    await _age(code, 11)
    report = await fetching.retry_waiting()

    assert (report.wave, report.failed) == (1, 1)
    assert fetcher.rounds == [0, 1, 2]


@pytest.mark.db
async def test_a_wave_takes_the_oldest_failures_first_and_no_more_than_its_ceiling(db, policy):
    urls = [f"https://site.example/{n}" for n in range(RETRY_WAVE_MAX + 3)]
    fetcher = FetchStub("fetcher", pages={url: _failed(TIMEOUT) for url in urls}, per_request=50)
    policy(fetcher, budget=1)
    codes = [await _waiting(url, fetcher) for url in urls]
    for age, code in enumerate(codes):
        await _age(code, 10 + len(codes) - age)  # the first url failed the longest ago

    report = await fetching.retry_waiting()

    assert report.wave == RETRY_WAVE_MAX
    assert sorted(fetcher.batches[-1]) == sorted(urls[:RETRY_WAVE_MAX])


@pytest.mark.db
async def test_without_a_ready_route_the_pages_wait_and_keep_their_budget(db, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(TIMEOUT)})
    policy(fetcher, budget=1)
    code = await _waiting(URL, fetcher)
    await _age(code, 6)
    fetcher.ready = False

    report = await fetching.retry_waiting()

    assert report.wave == 0
    assert await _state(URL) == (STATUS_PENDING, [(TIMEOUT, 0)])


@pytest.mark.db
async def test_a_page_a_run_holds_is_left_to_the_run(db, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(TIMEOUT)})
    policy(fetcher, budget=1)
    code = await _waiting(URL, fetcher)
    await _age(code, 6)
    await fetching_crud.page_claim_many(
        [code], from_statuses=(STATUS_PENDING,), fetch_engine="fetcher", access_id=None
    )

    report = await fetching.retry_waiting()

    assert report.wave == 0
    assert (await page_crud.page_get(code)).status == STATUS_PROCESSING


@pytest.mark.db
async def test_a_run_that_finds_a_waiting_page_fetches_it_at_once_in_round_zero(db, engines, policy):
    fetcher = FetchStub("fetcher", pages={URL: _failed(TIMEOUT)})
    engines(FinderStub([SearchHit(url=URL, rank=1)]), fetcher)
    policy(fetcher, budget=1)
    await _waiting(URL, fetcher)
    fetcher.pages[URL] = FetchOutcome(content="# now")

    await search_service.search("q")

    assert await _state(URL) == (STATUS_DONE, [(None, 0), (TIMEOUT, 0)])


@pytest.mark.db
async def test_a_waiting_page_with_no_rounds_left_is_closed_without_a_fetch(db, policy, monkeypatch):
    fetcher = FetchStub("fetcher", pages={URL: _failed(TIMEOUT)})
    policy(fetcher, budget=1)
    code = await _waiting(URL, fetcher)
    await _age(code, 6)
    monkeypatch.setattr(settings, "fetch_retries", lambda: 0)

    report = await fetching.retry_waiting()

    assert (report.wave, report.given_up) == (0, 1)
    assert await _state(URL) == (STATUS_ERROR, [(TIMEOUT, 0)])
    assert len(fetcher.batches) == 1


@pytest.mark.db
async def test_a_page_with_material_stays_done_when_its_refetch_fails(db, policy):
    fetcher = FetchStub("fetcher", pages={URL: FetchOutcome(content="# kept")})
    policy(fetcher, budget=1)
    page = await page_crud.page_upsert(URL)
    await fetching.refetch([page.code])
    fetcher.pages[URL] = _failed(ENGINE_TIMEOUT)

    await fetching.refetch([page.code])

    assert await _state(URL) == (STATUS_DONE, [(ENGINE_TIMEOUT, 0), (None, 0)])
    assert await page_body_crud.page_body_get(page.code) == "# kept"
