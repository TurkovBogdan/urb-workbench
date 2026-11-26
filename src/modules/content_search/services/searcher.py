"""The search service: a run is «find the links, keep them, fetch the pages».

The facade is the static class ``Searcher``: the available engines and routes, and two ways to
launch a run:

- ``search(...)`` — **blocking**: runs to the end and returns the finished run (for a service
  call that needs the result: research, a script, a test);
- ``submit(...)`` — **fire-and-forget**: creates the run in ``pending``, runs it as a background
  task of the process and returns the row at once (the page that launched it follows the list).

A run (``_run``): it waits for a slot of its search engine — at most ``max_concurrent_searches``
runs of one engine in ``processing``, counted by the database, so the limit holds across processes
— then searches, keeps the results and fetches the pages by the route policy
(``services/fetch_routes.py``). A launch that names a route replaces the policy with that route
alone. A status moves only from the one expected: a run the reaper closed while it waited stops
instead of coming back to life.

A failure of the search engine closes the run with ``error`` (``error_status``, ``error_text``),
the exception with its stack goes to the module's log. A page no route got ends in ``error`` with
the reason in its last attempt — or, when the reason is of the moment and the ``fetch_retries``
budget allows, back in ``pending``: ``retry_waiting`` (the ``retry`` task) fetches it again after a
pause, by the policy of the settings. The rules are in ``services/retry.py``.
"""

from __future__ import annotations

import asyncio
import random
from collections import Counter
from collections.abc import Coroutine, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.core.loggers import get_logger
from src.core.utils.date import utc_now
from src.modules.content_search import settings
from src.modules.content_search.constants import (
    FINAL_ERRORS,
    LOG_CHANNEL,
    QUERY_MAX,
    QUERY_PROCESSING_TTL,
    REFETCH_CHUNK_MAX,
    RETRY_DELAY_BASE,
    RETRY_WAVE_MAX,
    ROUTE_UNAVAILABLE,
    SLOT_POLL_MAX_SECONDS,
    SLOT_POLL_MIN_SECONDS,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.crud import query as query_crud
from src.modules.content_search.crud import query_result as result_crud
from src.modules.content_search.models import ContentSearchPage, ContentSearchQuery
from src.modules.content_search.providers import (
    Failure,
    FetchOutcome,
    SearchEngine,
    SearchHit,
    SearchRequest,
    fetch_engines,
    search_engines,
)
from src.modules.content_search.providers.errors import call_failure, no_answer
from src.modules.content_search.services.fetch_routes import (
    FetchPolicy,
    FetchRoute,
    explicit_policy,
    load_policy,
    split_route_code,
)
from src.modules.content_search.services.retry import next_retry_at, retry_wanted

_LOG = get_logger(LOG_CHANNEL)

# The refusal of a refetch no route can serve — before the network, before any page changes.
FETCH_ENGINE_DISABLED = "fetch_engine_disabled"

# A run fetches the pages without material; a refetch takes a page with material too; a retry
# takes a page only while it still waits. None claims a page in ``processing``: that one belongs
# to another run.
_SEARCH_CLAIMS = (STATUS_PENDING, STATUS_ERROR)
_REFETCH_CLAIMS = (STATUS_PENDING, STATUS_ERROR, STATUS_DONE)
_RETRY_CLAIMS = (STATUS_PENDING,)

# Live background runs (``submit``): without a reference ``asyncio`` may collect a task before it
# ends. The reference goes away in the done callback.
_BACKGROUND_TASKS: set[asyncio.Task[None]] = set()


class FetchRouteUnavailable(RuntimeError):
    """No route of the policy can work: no connection, switched off or not filled in."""

    def __init__(self) -> None:
        super().__init__(FETCH_ENGINE_DISABLED)


def checked_query(query: str) -> str:
    """The query a run sends: trimmed, not empty, at most ``QUERY_MAX`` — the rule of the HTTP
    launch, held here for every caller. A blank query sent on would come back from the engine as a
    failed run, read by an agent as «nothing found»."""
    text = query.strip()
    if not text:
        raise ValueError("The search query is empty — say what to search for.")
    if len(text) > QUERY_MAX:
        raise ValueError(f"The search query is {len(text)} characters long; at most {QUERY_MAX}.")
    return text


@dataclass(frozen=True)
class RetryReport:
    """One tick of the retry queue: how many pages went into the wave and where they stand after
    it, and how many waiting pages were closed without a fetch — no rounds left for them."""

    wave: int = 0
    done: int = 0
    waiting: int = 0
    failed: int = 0
    given_up: int = 0


class Searcher:
    """The facade of the search service."""

    @staticmethod
    async def search_engines() -> list[str]:
        """The codes of the search engines whose access is ready."""
        return await search_engines.available_codes()

    @staticmethod
    async def search(
        query: str,
        *,
        search_engine: str | None = None,
        fetch_route: str | None = None,
        max_results: int | None = None,
        include_domains: Sequence[str] = (),
        exclude_domains: Sequence[str] = (),
        time_range: str | None = None,
    ) -> ContentSearchQuery:
        """A blocking run: to the end, then the finished row."""
        row, request, engine, policy = await Searcher._prepare(
            query, search_engine, fetch_route, max_results, include_domains, exclude_domains, time_range
        )
        await _run(row.code, request, engine, policy)
        return await query_crud.query_get(row.code)

    @staticmethod
    async def submit(
        query: str,
        *,
        search_engine: str | None = None,
        fetch_route: str | None = None,
        max_results: int | None = None,
        include_domains: Sequence[str] = (),
        exclude_domains: Sequence[str] = (),
        time_range: str | None = None,
    ) -> ContentSearchQuery:
        """Fire-and-forget: the run in ``pending`` at once, the work in the background."""
        row, request, engine, policy = await Searcher._prepare(
            query, search_engine, fetch_route, max_results, include_domains, exclude_domains, time_range
        )
        _schedule(_run(row.code, request, engine, policy))
        return row

    @staticmethod
    async def refetch(page_codes: list[str], *, fetch_route: str | None = None) -> None:
        """Fetch known pages again, without a search — in any status but ``processing``.

        «That page did not come — try again» by hand: round 0, as in a run, so a temporary
        failure earns the automatic retries again. The pages go by the same route policy as in a
        search. No ready route at all is a refusal before the network (``FetchRouteUnavailable``),
        not a hundred pages in ``error``.
        """
        policy = await _policy(fetch_route)
        if not policy.any_ready:
            raise FetchRouteUnavailable()
        await _fetch_pages(
            policy, await page_crud.pages_by_codes(page_codes), claim_from=_REFETCH_CLAIMS
        )

    @staticmethod
    async def retry_waiting() -> RetryReport:
        """Fetch again the pages waiting in ``pending`` after a temporary failure whose pause is
        over — the oldest first, at most ``RETRY_WAVE_MAX`` — by the policy of the settings, and
        close the waiting pages that get no more rounds. Without a ready route nothing is taken:
        the pages wait and keep their budget."""
        policy = await _policy(None)
        if not policy.any_ready:
            return RetryReport()
        budget = settings.fetch_retries()
        now = utc_now()
        no_rounds_left: list[str] = []
        due: list[tuple[ContentSearchPage, int]] = []
        for page, last_attempt in await page_crud.pages_awaiting_retry(
            failed_before=now - RETRY_DELAY_BASE
        ):
            due_at = next_retry_at(page, last_attempt, budget=budget)
            if due_at is None:
                no_rounds_left.append(page.code)
            elif due_at <= now:
                due.append((page, last_attempt.retry + 1))
        given_up = await page_crud.pages_stop_waiting(no_rounds_left)
        wave = due[:RETRY_WAVE_MAX]
        if not wave:
            return RetryReport(given_up=given_up)
        await _fetch_pages(
            policy,
            [page for page, _ in wave],
            claim_from=_RETRY_CLAIMS,
            retry_of={page.code: retry for page, retry in wave},
        )
        wave_after = await page_crud.pages_by_codes([page.code for page, _ in wave])
        statuses_after = Counter(page.status for page in wave_after)
        return RetryReport(
            wave=len(wave),
            done=statuses_after[STATUS_DONE],
            waiting=statuses_after[STATUS_PENDING],
            failed=statuses_after[STATUS_ERROR],
            given_up=given_up,
        )

    @staticmethod
    def refetch_chunk_size(*, fetch_route: str | None = None) -> int:
        """How many pages to ask in one ``refetch`` so that the primary route makes one wave of
        batches."""
        engine_code, _ = split_route_code(fetch_route or settings.fetch_engine())
        try:
            per_request = fetch_engines.get(engine_code).pages_per_request
        except KeyError:
            per_request = 1
        return min(per_request * settings.fetch_concurrency(), REFETCH_CHUNK_MAX)

    @staticmethod
    async def _prepare(
        query: str,
        search_engine: str | None,
        fetch_route: str | None,
        max_results: int | None,
        include_domains: Sequence[str],
        exclude_domains: Sequence[str],
        time_range: str | None,
    ) -> tuple[ContentSearchQuery, SearchRequest, SearchEngine, FetchPolicy]:
        """Check the query, resolve the engine and the policy — a refused query is ``ValueError``,
        an unknown code ``KeyError``, both before any row — and create the run in ``pending``."""
        request = SearchRequest(
            query=checked_query(query),
            max_results=max_results if max_results is not None else settings.default_pages(),
            include_domains=tuple(include_domains),
            exclude_domains=tuple(exclude_domains),
            time_range=time_range,
        )
        engine = search_engines.get(search_engine or settings.search_engine())
        policy = await _policy(fetch_route)
        row = await query_crud.query_create(
            search_engine=engine.code,
            fetch_route=fetch_route,
            query=request.query,
            params=request.to_params(),
        )
        return row, request, engine, policy


def _schedule(coro: Coroutine[Any, Any, None]) -> None:
    """Run a coroutine in the background, holding a reference until it ends."""
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


async def _policy(fetch_route: str | None) -> FetchPolicy:
    """A route named by the launch — that route alone; none — the policy of the settings."""
    if fetch_route:
        return await explicit_policy(fetch_route)
    return await load_policy(
        settings.fetch_engine(),
        settings.fetch_engine_fallback(),
        settings.fetch_engine_zones(),
        settings.fetch_engine_fallback_zones(),
    )


async def _run(code: str, request: SearchRequest, engine: SearchEngine, policy: FetchPolicy) -> None:
    """One run: a slot → ``processing`` → search → results → pages → ``done``."""
    try:
        if not await engine.available():
            await query_crud.query_move(
                code,
                to=STATUS_ERROR,
                expected=(STATUS_PENDING,),
                error_text=f"The search engine {engine.code} has no ready access",
            )
            return
        await _wait_for_slot(engine.code)
        if not await query_crud.query_move(code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,)):
            return
        try:
            hits = await engine.search(request)
        except Exception as exc:  # noqa: BLE001 — a failed search engine closes the run
            failure = call_failure(exc)
            _LOG.exception("content_search: run %s — search engine %s failed", code, engine.code)
            await query_crud.query_move(
                code,
                to=STATUS_ERROR,
                expected=(STATUS_PROCESSING,),
                error_status=failure.status,
                error_text=failure.text,
            )
            return
        await _fetch_pages(policy, await _store_results(code, hits), claim_from=_SEARCH_CLAIMS)
        await query_crud.query_move(code, to=STATUS_DONE, expected=(STATUS_PROCESSING,))
    except Exception as exc:  # noqa: BLE001 — the run must not stay open on a failure of its own
        _LOG.exception("content_search: run %s failed", code)
        await query_crud.query_move(
            code,
            to=STATUS_ERROR,
            expected=(STATUS_PENDING, STATUS_PROCESSING),
            error_text=f"{type(exc).__name__}: {exc}",
        )


def _slot_cutoff() -> datetime:
    return utc_now() - QUERY_PROCESSING_TTL


async def _wait_for_slot(search_engine: str) -> None:
    """Wait while the engine's runs in ``processing`` reach the limit — a wait, not an error.

    The limit is soft: between the count and taking the slot another run may slip in; keep the
    setting below the service's real limit. A random pause keeps a crowd of waiters from waking
    at once.
    """
    while await query_crud.query_busy_slots(search_engine, since=_slot_cutoff()) >= (
        settings.max_concurrent_searches()
    ):
        await asyncio.sleep(random.uniform(SLOT_POLL_MIN_SECONDS, SLOT_POLL_MAX_SECONDS))


async def _store_results(query_code: str, hits: list[SearchHit]) -> list[ContentSearchPage]:
    """Keep the run's results and return the pages to fetch.

    Every link becomes a page (or meets its page by the canonical url) and a line of the results.
    The pages to fetch are those without material — new ``pending`` ones and those left in
    ``error`` by earlier runs: dedup by url is forever, otherwise a page that failed once would
    never be fetched again. A page waiting in ``pending`` for a retry is fetched now, in round 0:
    the run needs it now. A page already ``done`` is reused as it is.
    """
    unfetched: dict[str, ContentSearchPage] = {}
    for hit in hits:
        page = await page_crud.page_upsert(hit.url, title=hit.title)
        if page is None:
            continue
        await result_crud.result_add(
            query_code=query_code,
            page_code=page.code,
            rank=hit.rank,
            score=hit.score,
            summary=hit.summary,
            meta=hit.meta,
        )
        if page.status in (STATUS_PENDING, STATUS_ERROR):
            unfetched[page.code] = page
    return list(unfetched.values())


async def _fetch_pages(
    policy: FetchPolicy,
    pages: list[ContentSearchPage],
    *,
    claim_from: tuple[str, ...],
    retry_of: Mapping[str, int] | None = None,
) -> None:
    """Fetch the pages by the policy: each by its route first, then what the primary missed — by
    the fallback. One limit of ``fetch_concurrency`` covers both passes and every route.
    ``retry_of`` — the round of each page; one it does not name is in round 0."""
    if not pages:
        return
    rounds = dict(retry_of or {})
    budget = settings.fetch_retries()
    limit = asyncio.Semaphore(settings.fetch_concurrency())
    by_route: dict[str, tuple[FetchRoute, list[ContentSearchPage]]] = {}
    may_fall_back: set[str] = set()
    for page in pages:
        route, fallback_allowed = policy.route_for(page.host)
        by_route.setdefault(route.code, (route, []))[1].append(page)
        if fallback_allowed:
            may_fall_back.add(page.code)

    first_pass = await asyncio.gather(
        *(
            _fetch_route(
                route,
                group,
                limit,
                may_fall_back=may_fall_back,
                claim_from=claim_from,
                rounds=rounds,
                budget=budget,
            )
            for route, group in by_route.values()
        )
    )
    left_over = [page for group in first_pass for page in group]
    if left_over and policy.fallback is not None:
        await _fetch_route(
            policy.fallback,
            left_over,
            limit,
            may_fall_back=set(),
            claim_from=None,
            rounds=rounds,
            budget=budget,
        )


async def _fetch_route(
    route: FetchRoute,
    pages: list[ContentSearchPage],
    limit: asyncio.Semaphore,
    *,
    may_fall_back: set[str],
    claim_from: tuple[str, ...] | None,
    rounds: Mapping[str, int],
    budget: int,
) -> list[ContentSearchPage]:
    """Fetch pages by one route; return the ones left for the fallback.

    ``claim_from`` — the statuses a page is claimed from, batch by batch: a page another run holds
    is left to it. ``None`` — the pages are already this run's in ``processing`` (the fallback's
    turn). A route that is not ready does not go to the network: its pages get
    ``route_unavailable``. A page whose turn ends here without material waits for a retry when its
    round earns one within ``budget``.
    """
    left_over: list[ContentSearchPage] = []

    async def settle(page: ContentSearchPage, attempt: int, outcome: FetchOutcome) -> None:
        if outcome.content is not None:
            await page_crud.page_store_material(page.code, attempt_id=attempt, body=outcome.content)
            return
        failure = outcome.failure or no_answer().failure
        passes_on = page.code in may_fall_back and failure.code not in FINAL_ERRORS
        waits_for_retry = not passes_on and retry_wanted(
            error=failure.code,
            error_status=failure.status,
            engine_code=route.engine_code,
            retry=rounds.get(page.code, 0),
            budget=budget,
        )
        await page_crud.page_close_failure(
            page.code,
            attempt_id=attempt,
            error=failure.code,
            error_status=failure.status,
            error_text=failure.text,
            settle=not passes_on,
            requeue=waits_for_retry,
        )
        if passes_on:
            left_over.append(page)

    async def take(batch: list[ContentSearchPage]) -> dict[str, int]:
        codes = [page.code for page in batch]
        if claim_from is None:
            return await page_crud.attempts_open(
                codes, fetch_engine=route.engine_code, access_id=route.access_id, retry_of=rounds
            )
        return await page_crud.pages_claim(
            codes,
            from_statuses=claim_from,
            fetch_engine=route.engine_code,
            access_id=route.access_id,
            retry_of=rounds,
        )

    if route.engine is None or not route.ready:
        attempts = await take(pages)
        unavailable = FetchOutcome(
            failure=Failure(ROUTE_UNAVAILABLE, None, f"The fetch route {route.code} is not ready")
        )
        for page in pages:
            if page.code in attempts:
                await settle(page, attempts[page.code], unavailable)
        return left_over

    engine = route.engine
    batches = [
        pages[i : i + engine.pages_per_request] for i in range(0, len(pages), engine.pages_per_request)
    ]

    async def run(batch: list[ContentSearchPage]) -> None:
        async with limit:
            attempts = await take(batch)
            taken = [page for page in batch if page.code in attempts]
            if not taken:
                return
            batch_round = max(rounds.get(page.code, 0) for page in taken)
            try:
                outcomes = await engine.fetch_pages(
                    [page.url for page in taken], access=route.access_id, retry=batch_round
                )
            except Exception as exc:  # noqa: BLE001 — a failed call is the reason of every page
                failure = call_failure(exc)
                _LOG.warning(
                    "content_search: fetch route %s failed on %d pages: %s",
                    route.code,
                    len(taken),
                    failure.text,
                )
                outcomes = {page.url: FetchOutcome(failure=failure) for page in taken}
            for page in taken:
                await settle(page, attempts[page.code], outcomes.get(page.url) or no_answer())

    await asyncio.gather(*(run(batch) for batch in batches))
    return left_over


__all__ = [
    "FETCH_ENGINE_DISABLED",
    "FetchRouteUnavailable",
    "REFETCH_CHUNK_MAX",
    "RetryReport",
    "Searcher",
    "checked_query",
]
