"""The rules of automatic retries: which failed round earns another one, and when.

A round is one pass through the route policy — the primary route and, after a miss, the fallback;
its number lies on the attempts (``web_search_page_fetch.retry``): 0 — a search run or a manual
refetch, k — the k-th automatic retry. A round decides by its last attempt. When it ended with a
reason of the moment and is below the ``fetch_retries`` budget, the page goes back to ``pending``,
and the ``retry`` task fetches it once the pause is over (``services.fetching.retry_waiting``). Its
fresh ``status_at`` puts a page that failed again at the end of the queue.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from src.modules.web_search.constants import (
    RETRY_DELAY_BASE,
    RETRY_DELAY_MAX,
    RETRY_ERRORS,
    ROUTE_UNAVAILABLE,
    STATUS_PENDING,
)
from src.modules.web_search.errors import UnknownEngineError
from src.modules.web_search.models import WebSearchPage, WebSearchPageFetch
from src.modules.web_search.providers import fetch_engines


def retry_delay(retry: int) -> timedelta:
    """The pause before automatic retry ``retry`` (from 1): ``RETRY_DELAY_BASE × 2^(retry−1)``,
    at most ``RETRY_DELAY_MAX``."""
    return min(RETRY_DELAY_BASE * 2 ** (retry - 1), RETRY_DELAY_MAX)


def retry_due_at(failed_at: datetime, retry: int) -> datetime:
    """When a page whose round ``retry`` failed at ``failed_at`` may be fetched again."""
    return failed_at + retry_delay(retry + 1)


def retry_wanted(
    *, error: str, error_status: int | None, engine_code: str, retry: int, budget: int
) -> bool:
    """Whether round ``retry``, which ended with ``error`` from engine ``engine_code``, earns the
    next one within ``budget`` automatic retries."""
    if retry >= budget:
        return False
    if error in RETRY_ERRORS:
        return True
    route_never_reached_the_network = error == ROUTE_UNAVAILABLE and error_status is None
    return route_never_reached_the_network or _engine_retries(engine_code, error, retry)


def next_retry_at(
    page: WebSearchPage, last_attempt: WebSearchPageFetch | None, *, budget: int
) -> datetime | None:
    """When the retry task fetches a waiting page again; ``None`` — the page waits for no retry:
    it is not in ``pending``, its last attempt did not fail, or the failed round earns no other."""
    failed = last_attempt is not None and last_attempt.error is not None
    if page.status != STATUS_PENDING or not failed:
        return None
    earns_a_round = retry_wanted(
        error=last_attempt.error,
        error_status=last_attempt.error_status,
        engine_code=last_attempt.fetch_engine,
        retry=last_attempt.retry,
        budget=budget,
    )
    return retry_due_at(page.status_at, last_attempt.retry) if earns_a_round else None


def _engine_retries(engine_code: str, error: str, retry: int) -> bool:
    try:
        engine = fetch_engines.get(engine_code)
    except UnknownEngineError:
        return False
    return engine.retryable(error, retry)


__all__ = ["next_retry_at", "retry_delay", "retry_due_at", "retry_wanted"]
