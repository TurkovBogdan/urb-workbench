"""CRUD of ``LlmProvidersModel`` — the registry of language models.

🔴 A sync with the provider **only fills in**: it adds a new model, and of a known one fills only
the empty (``NULL``) fields. Whatever the person edited by hand — a price, a capability, being
switched on — survives any later sync. For the same reason «the provider no longer has the model»
is no reason to delete a row: a cloud provider drops a model from its catalogue while journal
records still point at it.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select

from src.core.database import session_scope, write_scope
from src.modules.llm_providers.crud.search import text_hit
from src.modules.llm_providers.models import LlmProvidersModel

# What a sync may write into an empty cell. ``enabled`` is not here: being switched on is the
# person's decision, not a fact about the model.
BACKFILLABLE_COLUMNS = (
    "input_text",
    "input_image",
    "input_audio",
    "input_video",
    "output_text",
    "output_image",
    "output_audio",
    "output_video",
    "supports_chat",
    "supports_function",
    "supports_structured",
    "supports_reasoning",
    "supports_temperature",
    "context_window",
    "price_input",
    "cached_price_input",
    "price_output",
    "published_at",
)

EDITABLE_COLUMNS = frozenset({"enabled", *BACKFILLABLE_COLUMNS})


def model_code(provider: str, model: str) -> str:
    return f"{provider}@{model}"


async def model_get(code: str) -> LlmProvidersModel | None:
    async with session_scope() as s:
        return await s.get(LlmProvidersModel, code)


async def model_list(
    *,
    provider: str | None = None,
    enabled: bool | None = None,
    query: str | None = None,
) -> list[LlmProvidersModel]:
    """Registry models by provider and name. ``query`` is a substring of the code, case aside."""
    stmt = select(LlmProvidersModel)
    if provider is not None:
        stmt = stmt.where(LlmProvidersModel.provider == provider)
    if enabled is not None:
        stmt = stmt.where(LlmProvidersModel.enabled == enabled)
    stmt = stmt.order_by(LlmProvidersModel.provider, LlmProvidersModel.model)
    async with session_scope() as s:
        rows = list((await s.execute(stmt)).scalars().all())
    if not query:
        return rows
    return [row for row in rows if text_hit(query, row.code)]


async def model_update(code: str, fields: dict[str, Any]) -> LlmProvidersModel | None:
    """The person's edit. ``None`` as a value is a deliberate «don't know», and it is written."""
    unknown = set(fields) - EDITABLE_COLUMNS
    if unknown:
        raise ValueError(f"not editable: {sorted(unknown)}")
    async with write_scope() as s:
        row = await s.get(LlmProvidersModel, code)
        if row is None:
            return None
        for column, value in fields.items():
            setattr(row, column, value)
        await s.flush()
    return row


async def model_delete_by_code(code: str) -> bool:
    async with write_scope() as s:
        result = await s.execute(delete(LlmProvidersModel).where(LlmProvidersModel.code == code))
    return (result.rowcount or 0) > 0


def _backfill_empty(row: LlmProvidersModel, data: dict[str, Any]) -> bool:
    changed = False
    for column in BACKFILLABLE_COLUMNS:
        incoming = data.get(column)
        if incoming is not None and getattr(row, column) is None:
            setattr(row, column, incoming)
            changed = True
    return changed


async def model_upsert_many(rows: list[dict[str, Any]]) -> tuple[int, int]:
    """Add new models and fill the blanks of known ones. Returns ``(added, updated)``.

    A row without ``provider`` or ``model`` is skipped; a code repeated within one batch too.
    ``enabled`` of a new row comes from the data (the provider knows whether the model chats), of
    an existing one it is left alone.
    """
    added = 0
    updated = 0
    seen: set[str] = set()
    async with write_scope() as s:
        for data in rows:
            provider, model = data.get("provider"), data.get("model")
            if not provider or not model:
                continue
            code = model_code(provider, model)
            if code in seen:
                continue
            seen.add(code)
            existing = await s.get(LlmProvidersModel, code)
            if existing is None:
                s.add(LlmProvidersModel(**{**data, "code": code}))
                added += 1
            elif _backfill_empty(existing, data):
                updated += 1
        await s.flush()
    return added, updated


__all__ = [
    "BACKFILLABLE_COLUMNS",
    "EDITABLE_COLUMNS",
    "model_code",
    "model_get",
    "model_list",
    "model_update",
    "model_delete_by_code",
    "model_upsert_many",
]
