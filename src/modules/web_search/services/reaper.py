"""The reaper: closing what a stopped process left half-way.

A run or a page waits in ``pending`` or works in ``processing`` inside the memory of one process;
a process that crashed or was restarted takes that work with it and leaves the rows behind. The
reaper judges by ``status`` and ``status_at`` alone, so it holds for any number of processes:

- a run in ``pending`` longer than ``SEARCH_PENDING_TTL`` — ``error``;
- a run in ``processing`` longer than ``SEARCH_PROCESSING_TTL`` — ``error``;
- a page in ``processing`` longer than ``PAGE_PROCESSING_TTL`` — its open attempt ``abandoned``,
  the page ``done`` if it has material; without material — back to ``pending`` for a retry while
  the abandoned round is within the ``fetch_retries`` budget, ``error`` after it.

A live run the reaper closed after all learns it at its next status change and stops.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from src.core.utils.date import utc_now
from src.modules.web_search import settings
from src.modules.web_search.constants import (
    PAGE_PROCESSING_TTL,
    SEARCH_PENDING_TTL,
    SEARCH_PROCESSING_TTL,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.web_search.crud import fetching as fetching_crud
from src.modules.web_search.crud import search as search_crud


@dataclass(frozen=True)
class ReapReport:
    pending_runs: int
    processing_runs: int
    pages: int


def _minutes(term: timedelta) -> int:
    return int(term.total_seconds() // 60)


async def reap() -> ReapReport:
    """Close the runs and pages standing in their status longer than their term."""
    now = utc_now()
    pending = await search_crud.search_reap(
        status=STATUS_PENDING,
        before=now - SEARCH_PENDING_TTL,
        reason=f"The run waited for a slot over {_minutes(SEARCH_PENDING_TTL)} minutes: its process is gone",
    )
    processing = await search_crud.search_reap(
        status=STATUS_PROCESSING,
        before=now - SEARCH_PROCESSING_TTL,
        reason=f"The run stood in processing over {_minutes(SEARCH_PROCESSING_TTL)} minutes: its process is gone",
    )
    pages = await fetching_crud.page_reap(
        before=now - PAGE_PROCESSING_TTL,
        reason=f"The attempt stood open over {_minutes(PAGE_PROCESSING_TTL)} minutes: its process is gone",
        retry_budget=settings.fetch_retries(),
    )
    return ReapReport(pending_runs=pending, processing_runs=processing, pages=pages)


__all__ = ["ReapReport", "reap"]
