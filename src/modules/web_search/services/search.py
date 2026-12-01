"""The search run: «find the links, keep them, fetch the pages».

Two ways to launch a run:

- ``search(...)`` — **blocking**: runs to the end and returns the finished run (for a service
  call that needs the result: research, a script, a test);
- ``submit(...)`` — **fire-and-forget**: creates the run in ``pending``, runs it as a background
  task of the process and returns the row at once (the page that launched it follows the list).

A run (``_run``): it waits for a slot of its search engine — at most ``max_concurrent_searches``
runs of one engine in ``processing``, counted by the database, so the limit holds across processes
— then searches, keeps the results in one transaction and fetches the pages by the route policy
(``services/fetching.py``). A launch that names a route replaces the policy with that route alone.
A status moves only from the one expected: a run the reaper closed while it waited stops instead
of coming back to life.

A failure of the search engine closes the run with ``error`` (``error_status``, ``error_text``),
the exception with its stack goes to the module's log.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Coroutine, Sequence
from datetime import datetime
from typing import Any

from src.core.database import write_scope
from src.core.loggers import get_logger
from src.core.utils.date import utc_now
from src.modules.web_search import settings
from src.modules.web_search.constants import (
    LOG_CHANNEL,
    QUERY_MAX,
    SEARCH_PROCESSING_TTL,
    SLOT_POLL_MAX_SECONDS,
    SLOT_POLL_MIN_SECONDS,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import result as result_crud
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.models import WebSearch, WebSearchPage
from src.modules.web_search.providers import SearchEngine, SearchHit, SearchRequest, search_engines
from src.modules.web_search.providers.errors import call_failure
from src.modules.web_search.services.fetch_routes import FetchPolicy
from src.modules.web_search.services.fetching import SEARCH_CLAIMS, fetch_pages, fetch_policy

_LOG = get_logger(LOG_CHANNEL)

# Live background runs (``submit``): without a reference ``asyncio`` may collect a task before it
# ends. The reference goes away in the done callback.
_BACKGROUND_TASKS: set[asyncio.Task[None]] = set()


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


async def search(
    query: str,
    *,
    search_engine: str | None = None,
    fetch_route: str | None = None,
    max_results: int | None = None,
    include_domains: Sequence[str] = (),
    exclude_domains: Sequence[str] = (),
    time_range: str | None = None,
) -> WebSearch:
    """A blocking run: to the end, then the finished row."""
    row, request, engine, policy = await _prepare(
        query, search_engine, fetch_route, max_results, include_domains, exclude_domains, time_range
    )
    await _run(row.code, request, engine, policy)
    return await search_crud.search_get(row.code)


async def submit(
    query: str,
    *,
    search_engine: str | None = None,
    fetch_route: str | None = None,
    max_results: int | None = None,
    include_domains: Sequence[str] = (),
    exclude_domains: Sequence[str] = (),
    time_range: str | None = None,
) -> WebSearch:
    """Fire-and-forget: the run in ``pending`` at once, the work in the background."""
    row, request, engine, policy = await _prepare(
        query, search_engine, fetch_route, max_results, include_domains, exclude_domains, time_range
    )
    _schedule(_run(row.code, request, engine, policy))
    return row


async def _prepare(
    query: str,
    search_engine: str | None,
    fetch_route: str | None,
    max_results: int | None,
    include_domains: Sequence[str],
    exclude_domains: Sequence[str],
    time_range: str | None,
) -> tuple[WebSearch, SearchRequest, SearchEngine, FetchPolicy]:
    """Check the query, resolve the engine and the policy — a refused query is ``ValueError``,
    an unknown code ``UnknownEngineError``, both before any row — and create the run in
    ``pending``."""
    request = SearchRequest(
        query=checked_query(query),
        max_results=max_results if max_results is not None else settings.default_pages(),
        include_domains=tuple(include_domains),
        exclude_domains=tuple(exclude_domains),
        time_range=time_range,
    )
    engine = search_engines.get(search_engine or settings.search_engine())
    policy = await fetch_policy(fetch_route)
    row = await search_crud.search_create(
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


async def _run(code: str, request: SearchRequest, engine: SearchEngine, policy: FetchPolicy) -> None:
    """One run: a slot → ``processing`` → search → results → pages → ``done``."""
    try:
        if not await engine.available():
            await search_crud.search_move(
                code,
                to=STATUS_ERROR,
                expected=(STATUS_PENDING,),
                error_text=f"The search engine {engine.code} has no ready access",
            )
            return
        await _wait_for_slot(engine.code)
        if not await search_crud.search_move(code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,)):
            return
        try:
            hits = await engine.search(request)
        except Exception as exc:  # noqa: BLE001 — a failed search engine closes the run
            failure = call_failure(exc)
            _LOG.exception("web_search: run %s — search engine %s failed", code, engine.code)
            await search_crud.search_move(
                code,
                to=STATUS_ERROR,
                expected=(STATUS_PROCESSING,),
                error_status=failure.status,
                error_text=failure.text,
            )
            return
        await fetch_pages(policy, await _store_results(code, hits), claim_from=SEARCH_CLAIMS)
        await search_crud.search_move(code, to=STATUS_DONE, expected=(STATUS_PROCESSING,))
    except Exception as exc:  # noqa: BLE001 — the run must not stay open on a failure of its own
        _LOG.exception("web_search: run %s failed", code)
        await search_crud.search_move(
            code,
            to=STATUS_ERROR,
            expected=(STATUS_PENDING, STATUS_PROCESSING),
            error_text=f"{type(exc).__name__}: {exc}",
        )


def _slot_cutoff() -> datetime:
    return utc_now() - SEARCH_PROCESSING_TTL


async def _wait_for_slot(search_engine: str) -> None:
    """Wait while the engine's runs in ``processing`` reach the limit — a wait, not an error.

    The limit is soft: between the count and taking the slot another run may slip in; keep the
    setting below the service's real limit. A random pause keeps a crowd of waiters from waking
    at once.
    """
    while await search_crud.search_count_busy_by_engine(search_engine, since=_slot_cutoff()) >= (
        settings.max_concurrent_searches()
    ):
        await asyncio.sleep(random.uniform(SLOT_POLL_MIN_SECONDS, SLOT_POLL_MAX_SECONDS))


async def _store_results(search_code: str, hits: list[SearchHit]) -> list[WebSearchPage]:
    """Keep the run's results and return the pages to fetch.

    Every link becomes a page (or meets its page by the canonical url) and a line of the results,
    all in one transaction: a failure half-way leaves no half of the results behind. The pages to
    fetch are those without material — new ``pending`` ones and those left in ``error`` by
    earlier runs: dedup by url is forever, otherwise a page that failed once would never be
    fetched again. A page waiting in ``pending`` for a retry is fetched now, in round 0: the run
    needs it now. A page already ``done`` is reused as it is.
    """
    unfetched: dict[str, WebSearchPage] = {}
    async with write_scope() as s:
        for hit in hits:
            page = await page_crud.page_upsert(hit.url, title=hit.title, session=s)
            if page is None:
                continue
            await result_crud.result_add(
                search_code=search_code,
                page_code=page.code,
                rank=hit.rank,
                score=hit.score,
                summary=hit.summary,
                meta=hit.meta,
                session=s,
            )
            if page.status in (STATUS_PENDING, STATUS_ERROR):
                unfetched[page.code] = page
    return list(unfetched.values())


__all__ = ["checked_query", "search", "submit"]
