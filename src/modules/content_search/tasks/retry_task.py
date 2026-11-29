"""Every minute: fetch again the pages waiting after a temporary failure whose pause is over."""

from __future__ import annotations

from src.core.scheduler import CoreTaskBase, TaskContext
from src.modules.content_search.services.searcher import Searcher


class RetryTask(CoreTaskBase):
    MODULE = "content_search"
    CODE = "retry"
    NAME = "Fetch retries"
    # English fallback text: the UI shows the dictionary translation keyed by (MODULE, CODE).
    DESCRIPTION = (
        "Every minute: fetches again the pages that failed for a temporary reason once their pause "
        "is over, the oldest first, and closes the ones that have no retries left."
    )
    SCHEDULE = "* * * * *"
    # A wave of the primary route and one of the fallback, each up to the slowest fetch call —
    # SimpleWebScraper's connector, which waits out both tries of its daemon — with room to spare;
    # an attempt left open by a run cut at this limit goes back to the queue through the reaper.
    TTL = 900
    SORT = 510

    @staticmethod
    async def handle(ctx: TaskContext) -> None:
        report = await Searcher.retry_waiting()
        if report.wave or report.given_up:
            await ctx.info(
                "retried %d: done %d, waiting again %d, error %d; closed with no retries left %d",
                report.wave,
                report.done,
                report.waiting,
                report.failed,
                report.given_up,
            )


__all__ = ["RetryTask"]
