"""The scheduler job: syncing the model registry — when the person asks.

There is no schedule: a cloud provider's catalogue changes once in weeks, and every sync is a
request to it. It is run from the «Jobs» screen or by the button on the «Models» screen
(``POST /llm-providers/models/sync`` — the same work, answered in the request).

``NAME`` and ``DESCRIPTION`` are English fallback texts: the interface shows the dictionary's
translation keyed by ``(MODULE, CODE)``.
"""

from __future__ import annotations

from src.core.scheduler import CoreTaskBase, TaskContext
from src.core.scheduler.registry import get_registry
from src.modules.llm_providers.constants import MODULE_NAME
from src.modules.llm_providers.services.registry import sync_models


class SyncModelsTask(CoreTaskBase):
    MODULE = MODULE_NAME
    CODE = "sync_models"
    NAME = "LLM: sync the model registry"
    DESCRIPTION = (
        "Fetches the model catalogue of every configured provider: adds the new models and fills "
        "the empty fields of known ones. Manual edits are not overwritten."
    )
    SCHEDULE = None
    TTL = 300
    USER_REQUEST = True

    @staticmethod
    async def handle(ctx: TaskContext) -> None:
        report = await sync_models()
        for error in report.errors:
            await ctx.warn("provider refused: %s", error)
        await ctx.info(
            "providers %d, models %d, added %d, filled in %d",
            report.providers_synced,
            report.models_total,
            report.models_added,
            report.models_updated,
        )


def register() -> None:
    """Register the module's jobs. Idempotent."""
    if get_registry().get(MODULE_NAME, SyncModelsTask.CODE) is None:
        SyncModelsTask.register()


__all__ = ["SyncModelsTask", "register"]
