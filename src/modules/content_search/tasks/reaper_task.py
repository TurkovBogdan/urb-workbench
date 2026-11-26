"""Every minute: close the search runs and pages a stopped process left half-way."""

from __future__ import annotations

from src.core.scheduler import CoreTaskBase, TaskContext
from src.modules.content_search.services.reaper import reap


class ReaperTask(CoreTaskBase):
    MODULE = "content_search"
    CODE = "reaper"
    NAME = "Abandoned searches"
    # English fallback text: the UI shows the dictionary translation keyed by (MODULE, CODE).
    DESCRIPTION = (
        "Every minute: closes the search runs and the pages a stopped process left in pending or "
        "processing longer than their term, with the reason."
    )
    SCHEDULE = "* * * * *"
    TTL = 120

    @staticmethod
    async def handle(ctx: TaskContext) -> None:
        report = await reap()
        if report.pending_runs or report.processing_runs or report.pages:
            await ctx.info(
                "closed runs: waiting %d, processing %d; pages %d",
                report.pending_runs,
                report.processing_runs,
                report.pages,
            )


__all__ = ["ReaperTask"]
