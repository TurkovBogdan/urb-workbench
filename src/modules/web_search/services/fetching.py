"""Fetching pages by the route policy — for a search run, a refetch by hand and the retry queue.

The pages go by the policy of the settings (``services/fetch_routes.py``), or by the one route a
launch named: each page by its route first, then what the primary missed — by the fallback. One
limit of ``fetch_concurrency`` covers both passes and every route. A page is claimed batch by batch
from the statuses its caller names, so a page another run holds is left to it.

A page no route got ends in ``error`` with the reason in its last attempt — or, when the reason is
of the moment and the ``fetch_retries`` budget allows, back in ``pending``: ``retry_waiting`` (the
``retry`` task) fetches it again after a pause, by the policy of the settings. The rules are in
``services/retry.py``.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from src.core.loggers import get_logger
from src.core.utils.date import utc_now
from src.modules.web_search import settings
from src.modules.web_search.constants import (
    FINAL_ERRORS,
    LOG_CHANNEL,
    REFETCH_CHUNK_MAX,
    RETRY_DELAY_BASE,
    RETRY_WAVE_MAX,
    ROUTE_UNAVAILABLE,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
)
from src.modules.web_search.crud import fetching as fetching_crud
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import page_fetch as page_fetch_crud
from src.modules.web_search.errors import FetchRouteUnavailableError, UnknownEngineError
from src.modules.web_search.models import WebSearchPage
from src.modules.web_search.providers import Failure, FetchOutcome, fetch_engines
from src.modules.web_search.providers.errors import call_failure, no_answer
from src.modules.web_search.services.fetch_routes import (
    FetchPolicy,
    FetchRoute,
    explicit_policy,
    load_policy,
    split_route_code,
)
from src.modules.web_search.services.retry import next_retry_at, retry_wanted

_LOG = get_logger(LOG_CHANNEL)

# A run fetches the pages without material; a refetch takes a page with material too; a retry
# takes a page only while it still waits. None claims a page in ``processing``: that one belongs
# to another run.
SEARCH_CLAIMS = (STATUS_PENDING, STATUS_ERROR)
_REFETCH_CLAIMS = (STATUS_PENDING, STATUS_ERROR, STATUS_DONE)
_RETRY_CLAIMS = (STATUS_PENDING,)


@dataclass(frozen=True)
class RetryReport:
    """One tick of the retry queue: how many pages went into the wave and where they stand after
    it, and how many waiting pages were closed without a fetch — no rounds left for them."""

    wave: int = 0
    done: int = 0
    waiting: int = 0
    failed: int = 0
    given_up: int = 0


async def fetch_policy(fetch_route: str | None) -> FetchPolicy:
    """A route named by the launch — that route alone; none — the policy of the settings."""
    if fetch_route:
        return await explicit_policy(fetch_route)
    return await load_policy(
        settings.fetch_engine(),
        settings.fetch_engine_fallback(),
        settings.fetch_engine_zones(),
        settings.fetch_engine_fallback_zones(),
    )


async def refetch(page_codes: list[str], *, fetch_route: str | None = None) -> None:
    """Fetch known pages again, without a search — in any status but ``processing``.

    «That page did not come — try again» by hand: round 0, as in a run, so a temporary failure
    earns the automatic retries again. The pages go by the same route policy as in a search. No
    ready route at all is a refusal before the network (``FetchRouteUnavailableError``), not a
    hundred pages in ``error``.
    """
    policy = await fetch_policy(fetch_route)
    if not policy.any_ready:
        raise FetchRouteUnavailableError()
    pages = await page_crud.page_list_by_codes(page_codes)
    await fetch_pages(policy, pages, claim_from=_REFETCH_CLAIMS)


def refetch_chunk_size(*, fetch_route: str | None = None) -> int:
    """How many pages to ask in one ``refetch`` so that the primary route makes one wave of
    batches. An unreadable route code — ``UnknownEngineError``."""
    engine_code, _ = split_route_code(fetch_route or settings.fetch_engine())
    try:
        per_request = fetch_engines.get(engine_code).pages_per_request
    except UnknownEngineError:
        per_request = 1
    return min(per_request * settings.fetch_concurrency(), REFETCH_CHUNK_MAX)


async def retry_waiting() -> RetryReport:
    """Fetch again the pages waiting in ``pending`` after a temporary failure whose pause is over
    — the oldest first, at most ``RETRY_WAVE_MAX`` — by the policy of the settings, and close the
    waiting pages that get no more rounds. Without a ready route nothing is taken: the pages wait
    and keep their budget."""
    policy = await fetch_policy(None)
    if not policy.any_ready:
        return RetryReport()
    budget = settings.fetch_retries()
    now = utc_now()
    no_rounds_left: list[str] = []
    due: list[tuple[WebSearchPage, int]] = []
    for page, last_attempt in await fetching_crud.page_list_awaiting_retry(
        failed_before=now - RETRY_DELAY_BASE
    ):
        due_at = next_retry_at(page, last_attempt, budget=budget)
        if due_at is None:
            no_rounds_left.append(page.code)
        elif due_at <= now:
            due.append((page, last_attempt.retry + 1))
    given_up = await page_crud.page_close_waiting(no_rounds_left)
    wave = due[:RETRY_WAVE_MAX]
    if not wave:
        return RetryReport(given_up=given_up)
    await fetch_pages(
        policy,
        [page for page, _ in wave],
        claim_from=_RETRY_CLAIMS,
        retry_of={page.code: retry for page, retry in wave},
    )
    wave_after = await page_crud.page_list_by_codes([page.code for page, _ in wave])
    statuses_after = Counter(page.status for page in wave_after)
    return RetryReport(
        wave=len(wave),
        done=statuses_after[STATUS_DONE],
        waiting=statuses_after[STATUS_PENDING],
        failed=statuses_after[STATUS_ERROR],
        given_up=given_up,
    )


async def fetch_pages(
    policy: FetchPolicy,
    pages: list[WebSearchPage],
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
    by_route: dict[str, tuple[FetchRoute, list[WebSearchPage]]] = {}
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
    pages: list[WebSearchPage],
    limit: asyncio.Semaphore,
    *,
    may_fall_back: set[str],
    claim_from: tuple[str, ...] | None,
    rounds: Mapping[str, int],
    budget: int,
) -> list[WebSearchPage]:
    """Fetch pages by one route; return the ones left for the fallback.

    ``claim_from`` — the statuses a page is claimed from, batch by batch: a page another run holds
    is left to it. ``None`` — the pages are already this run's in ``processing`` (the fallback's
    turn). A route that is not ready does not go to the network: its pages get
    ``route_unavailable``. A page whose turn ends here without material waits for a retry when its
    round earns one within ``budget``.
    """
    left_over: list[WebSearchPage] = []

    async def settle(page: WebSearchPage, attempt: int, outcome: FetchOutcome) -> None:
        if outcome.content is not None:
            await fetching_crud.page_store_material(page.code, attempt_id=attempt, body=outcome.content)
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
        await fetching_crud.page_close_failure(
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

    async def take(batch: list[WebSearchPage]) -> dict[str, int]:
        codes = [page.code for page in batch]
        if claim_from is None:
            return await page_fetch_crud.page_fetch_open_many(
                codes, fetch_engine=route.engine_code, access_id=route.access_id, retry_of=rounds
            )
        return await fetching_crud.page_claim_many(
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

    async def run(batch: list[WebSearchPage]) -> None:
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
                    "web_search: fetch route %s failed on %d pages: %s",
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
    "SEARCH_CLAIMS",
    "RetryReport",
    "fetch_pages",
    "fetch_policy",
    "refetch",
    "refetch_chunk_size",
    "retry_waiting",
]
