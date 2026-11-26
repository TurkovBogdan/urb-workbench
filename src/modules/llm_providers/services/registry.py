"""Syncing the model registry with the providers.

A cloud provider only fills in (``crud/llm_model.py::model_upsert_many``): a new model is added,
the blanks of a known one are filled, nothing is deleted or switched off.

One provider's refusal does not bring the others down: it goes into the report's ``errors``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.modules.llm_providers.client import LlmClient, llm_client
from src.modules.llm_providers.crud.llm_model import BACKFILLABLE_COLUMNS, model_upsert_many
from src.modules.llm_providers.providers.base import ModelInfo

_INFO_COLUMNS = tuple(
    column
    for column in BACKFILLABLE_COLUMNS
    if column not in ("context_window", "published_at")
)


@dataclass
class SyncReport:
    providers_synced: int = 0
    models_total: int = 0
    models_added: int = 0
    models_updated: int = 0
    errors: list[str] = field(default_factory=list)


def registry_rows(infos: list[ModelInfo]) -> list[dict[str, Any]]:
    """A provider's records → registry rows. What the provider did not fill does not enter a row.

    A new model is switched on unless it is said not to chat: a picture generator in the list of
    «what to answer with» is noise, but it stays visible in the registry and is switched on by hand.
    """
    rows: list[dict[str, Any]] = []
    for info in infos:
        row: dict[str, Any] = {
            "provider": info.provider,
            "model": info.model_id,
            "enabled": info.supports_chat is not False,
        }
        if info.created:
            row["published_at"] = datetime.fromtimestamp(info.created, tz=timezone.utc).replace(
                tzinfo=None
            )
        if info.max_context_length is not None:
            row["context_window"] = info.max_context_length
        for column in _INFO_COLUMNS:
            value = getattr(info, column)
            if value is not None:
                row[column] = value
        rows.append(row)
    return rows


async def sync_models(client: LlmClient = llm_client) -> SyncReport:
    report = SyncReport()
    for name in client.provider_names:
        try:
            infos = await client.get_provider(name).list_models()
        except Exception as exc:  # noqa: BLE001 — one provider does not bring the others down
            report.errors.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        report.providers_synced += 1
        report.models_total += len(infos)
        added, updated = await model_upsert_many(registry_rows(infos))
        report.models_added += added
        report.models_updated += updated
    return report


__all__ = ["SyncReport", "registry_rows", "sync_models"]
