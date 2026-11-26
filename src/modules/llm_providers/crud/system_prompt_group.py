"""CRUD of ``LlmProvidersSystemPromptGroup``. A database session per function.

The display order is ``sort`` descending, ties by title and id: two groups with the same ``sort``
(they are made by hand, and the default is one for all) must stand the same way on every load and
on the screen. It is computed in Python (``ordering.display_key``), not in SQL.

Deletion refuses while the group holds prompts: the check here gives a clear refusal, and
``RESTRICT`` in the database holds the same rule for everyone who writes past the CRUD.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from src.core.database import session_scope, write_scope
from src.modules.llm_providers.constants import SORT_DEFAULT
from src.modules.llm_providers.ordering import display_key, renumber
from src.modules.llm_providers.errors import (
    GROUP_ALREADY_FIRST,
    GROUP_ALREADY_LAST,
    GROUP_NOT_EMPTY,
    SystemPromptRefusal,
)
from src.modules.llm_providers.models import LlmProvidersSystemPrompt, LlmProvidersSystemPromptGroup

EDITABLE_COLUMNS = frozenset({"title", "description", "icon", "color", "sort"})


async def group_list() -> list[LlmProvidersSystemPromptGroup]:
    async with session_scope() as s:
        rows = (await s.execute(select(LlmProvidersSystemPromptGroup))).scalars().all()
    return sorted(rows, key=display_key)


async def group_get(group_id: int) -> LlmProvidersSystemPromptGroup | None:
    async with session_scope() as s:
        return await s.get(LlmProvidersSystemPromptGroup, group_id)


async def group_create(
    *,
    title: str,
    description: str = "",
    icon: str = "",
    color: str = "",
    sort: int = SORT_DEFAULT,
) -> LlmProvidersSystemPromptGroup:
    async with write_scope() as s:
        row = LlmProvidersSystemPromptGroup(
            title=title, description=description, icon=icon, color=color, sort=sort
        )
        s.add(row)
        await s.flush()
    return row


async def group_update(group_id: int, fields: dict[str, Any]) -> LlmProvidersSystemPromptGroup | None:
    unknown = set(fields) - EDITABLE_COLUMNS
    if unknown:
        raise ValueError(f"not editable: {sorted(unknown)}")
    async with write_scope() as s:
        row = await s.get(LlmProvidersSystemPromptGroup, group_id)
        if row is None:
            return None
        for column, value in fields.items():
            setattr(row, column, value)
        await s.flush()
    return row


async def group_delete_by_id(group_id: int) -> bool:
    """Delete an empty group. A non-empty one is a refusal naming how many prompts to take out."""
    async with write_scope() as s:
        row = await s.get(LlmProvidersSystemPromptGroup, group_id)
        if row is None:
            return False
        inside = (
            await s.execute(
                select(func.count())
                .select_from(LlmProvidersSystemPrompt)
                .where(LlmProvidersSystemPrompt.group_id == group_id)
            )
        ).scalar_one()
        if inside:
            raise SystemPromptRefusal(
                f"Group {row.title!r} holds {inside} prompts: move or delete them before deleting "
                "the group",
                code=GROUP_NOT_EMPTY,
                params={"title": row.title, "count": inside},
            )
        await s.delete(row)
    return True


async def group_move(group_id: int, direction: int) -> LlmProvidersSystemPromptGroup | None:
    """A step of the group up (``-1``) or down (``+1``) among its neighbours; at the edge a refusal.

    A position is a place in the row, not a number: after the step the whole row is renumbered.
    """
    if direction not in (-1, 1):
        raise ValueError("direction must be -1 or 1")
    async with write_scope() as s:
        row = await s.get(LlmProvidersSystemPromptGroup, group_id)
        if row is None:
            return None
        ordered = sorted(
            (await s.execute(select(LlmProvidersSystemPromptGroup))).scalars().all(),
            key=display_key,
        )
        at = next(i for i, item in enumerate(ordered) if item.id == group_id)
        target = at + direction
        if not 0 <= target < len(ordered):
            first = direction < 0
            raise SystemPromptRefusal(
                f"Group {row.title!r} is already {'first' if first else 'last'}",
                code=GROUP_ALREADY_FIRST if first else GROUP_ALREADY_LAST,
                params={"title": row.title},
            )
        ordered[at], ordered[target] = ordered[target], ordered[at]
        renumber(ordered)
        await s.flush()
    return row


__all__ = [
    "EDITABLE_COLUMNS",
    "group_list",
    "group_get",
    "group_create",
    "group_update",
    "group_delete_by_id",
    "group_move",
]
