"""CRUD of ``ResearchGroup`` — groups of researches. Each function owns its session.

A group is a layout, so its deletion says what becomes of its researches — ``detach`` (they stay,
ungrouped), ``move`` (into another live group) or ``delete`` (to the trash with everything they
hold) — and does it in the same transaction, the trashed researches included: no research is left
pointing at a deleted group, since nothing draws one and its researches would drop out of every
list. That is also why a restore brings back the group alone. A purge removes the row; the
foreign key ``SET NULL`` lets its researches go.

A title, a description, an icon or a colour longer than its column, or holding a control
character, is refused (``fit``), never cut.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_scope, write_scope
from src.modules.core_changes import UPDATED, mark_changes
from src.modules.research.codes import tagged
from src.modules.research.constants import (
    GROUP_CODE_PREFIX,
    GROUP_COLOR_MAX,
    GROUP_DESCRIPTION_MAX,
    GROUP_ICON_MAX,
    GROUP_RESEARCHES_ACTIONS,
    GROUP_RESEARCHES_DELETE,
    GROUP_RESEARCHES_DETACH,
    GROUP_RESEARCHES_MOVE,
    GROUP_TITLE_MAX,
    RESEARCH_ENTITY,
)
from src.modules.research.crud.common import fit, free_code
from src.modules.research.crud.tree import (
    fresh_stamp,
    mark_branch,
    require_live_group,
    research_branch,
)
from src.modules.research.errors import (
    GROUP_MOVE_TARGET_REQUIRED,
    GROUP_MOVE_TARGET_SELF,
    ResearchRuleError,
)
from src.modules.research.models import Research, ResearchGroup

_SYNC_OFF = {"synchronize_session": False}


async def group_create(
    *,
    title: str,
    description: str | None = None,
    icon: str | None = None,
    color: str | None = None,
    sort: int | None = None,
) -> ResearchGroup:
    """A new group; without ``sort`` it starts at ``GROUP_SORT_DEFAULT``."""
    async with write_scope() as s:
        row = ResearchGroup(
            code=await free_code(s, ResearchGroup),
            title=fit(title, GROUP_TITLE_MAX, "Group title"),
            description=fit(description, GROUP_DESCRIPTION_MAX, "Group description", prose=True),
            icon=fit(icon, GROUP_ICON_MAX, "Group icon"),
            color=fit(color, GROUP_COLOR_MAX, "Group color"),
        )
        if sort is not None:
            row.sort = sort
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def group_get(code: str, *, include_deleted: bool = False) -> ResearchGroup | None:
    statement = select(ResearchGroup).where(ResearchGroup.code == code)
    if not include_deleted:
        statement = statement.where(ResearchGroup.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def groups_any(codes: list[str]) -> list[ResearchGroup]:
    """Groups by codes, deleted ones included — for the previews of their codes."""
    if not codes:
        return []
    async with session_scope() as s:
        return list(await s.scalars(select(ResearchGroup).where(ResearchGroup.code.in_(codes))))


def _of_live_researches(column):
    """A scalar subquery folding ``column`` over the group's live researches.

    Correlated with the outer ``ResearchGroup``, so it fits straight into ``ORDER BY``: the card
    counts its researches by a separate ``GROUP BY``, but a list sorts by them only in SQL.
    """
    return (
        select(column)
        .select_from(Research)
        .where(Research.group_code == ResearchGroup.code, Research.deleted_at.is_(None))
        .scalar_subquery()
    )


# What the list may be sorted by — a whitelist: an unknown key falls back to the default. ``sort_by``
# is the key of the list, ``sort`` the position the person sets by hand — two different things.
GROUP_SORT_BY_COLUMNS = {
    "research_updated_at": _of_live_researches(func.max(Research.updated_at)),
    "sort": ResearchGroup.sort,
    "title": ResearchGroup.title,
    "research_count": _of_live_researches(func.count()),
    "created_at": ResearchGroup.created_at,
}
# By default the group worked in last stands on top: the registry is read to carry on.
GROUP_SORT_BY_DEFAULT = "research_updated_at"


async def group_list(
    *,
    sort_by: str = GROUP_SORT_BY_DEFAULT,
    sort_dir: str = "desc",
    include_deleted: bool = False,
) -> list[ResearchGroup]:
    """Groups in the order of the list; an unknown key falls back to the default.

    The title and the code break ties: every new group has the same ``sort``, and an empty group
    has no date of work — without them equal rows would swap places between requests. An empty
    group sinks in **either** direction: no date is not «the earliest», it is no answer.
    """
    column = GROUP_SORT_BY_COLUMNS.get(sort_by, GROUP_SORT_BY_COLUMNS[GROUP_SORT_BY_DEFAULT])
    ordering = column.asc() if sort_dir == "asc" else column.desc()
    statement = select(ResearchGroup).order_by(
        ordering.nulls_last(), ResearchGroup.title.asc(), ResearchGroup.code.asc()
    )
    if not include_deleted:
        statement = statement.where(ResearchGroup.deleted_at.is_(None))
    async with session_scope() as s:
        return list(await s.scalars(statement))


async def group_search_texts() -> list[tuple[str, str]]:
    """``(code, the group's whole text in one string)`` for every live group — the corpus of the
    registry search."""
    statement = select(ResearchGroup.code, ResearchGroup.title, ResearchGroup.description).where(
        ResearchGroup.deleted_at.is_(None)
    )
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [(code, "\n".join(filter(None, texts))) for code, *texts in rows]


async def group_update(
    code: str,
    *,
    title: str | None = None,
    description: str | None = None,
    icon: str | None = None,
    color: str | None = None,
    sort: int | None = None,
) -> ResearchGroup | None:
    """Change the fields passed (``None`` — keep; ``0`` is a valid ``sort``); ``None`` — no live
    group."""
    async with write_scope() as s:
        row = await s.get(ResearchGroup, code)
        if row is None or row.deleted_at is not None:
            return None
        if title is not None:
            row.title = fit(title, GROUP_TITLE_MAX, "Group title")
        if description is not None:
            row.description = fit(description, GROUP_DESCRIPTION_MAX, "Group description", prose=True)
        if icon is not None:
            row.icon = fit(icon, GROUP_ICON_MAX, "Group icon")
        if color is not None:
            row.color = fit(color, GROUP_COLOR_MAX, "Group color")
        if sort is not None:
            row.sort = sort
        await s.flush()
        await s.refresh(row)
    return row


async def _destination(
    s: AsyncSession, code: str, researches: str, move_to: str | None
) -> str | None:
    """Where the group's researches land: the group ``move_to`` for ``move``, nowhere otherwise.
    Checked before anything is written."""
    if researches not in GROUP_RESEARCHES_ACTIONS:
        raise ValueError(f"researches must be one of: {', '.join(GROUP_RESEARCHES_ACTIONS)}.")
    if researches != GROUP_RESEARCHES_MOVE:
        return None
    if not move_to:
        raise ResearchRuleError(
            GROUP_MOVE_TARGET_REQUIRED, "Name the group to move the researches to (move_to)."
        )
    if move_to == code:
        raise ResearchRuleError(
            GROUP_MOVE_TARGET_SELF,
            "The researches cannot move into the group being deleted — name another one.",
            params={"code": tagged(GROUP_CODE_PREFIX, code)},
        )
    await require_live_group(s, move_to)
    return move_to


async def _take_to_trash(s: AsyncSession, codes: list[str]) -> datetime:
    """Soft-delete these researches with everything they hold, under one mark."""
    parts = ((Research, Research.code.in_(codes), RESEARCH_ENTITY), *research_branch(codes))
    stamp = await fresh_stamp(s, parts)
    await mark_branch(s, parts, stamp)
    return stamp


async def group_delete(
    code: str,
    *,
    hard: bool = False,
    researches: str = GROUP_RESEARCHES_DETACH,
    move_to: str | None = None,
) -> bool:
    """Delete a group: soft (default) or hard. ``True`` — the row existed.

    The soft path settles the researches first, in the same transaction (``researches`` —
    ``detach`` / ``move`` to ``move_to`` / ``delete``); a group deleted already stays as it is.
    The hard path removes the row, and the foreign key ungroups its researches.
    """
    async with write_scope() as s:
        row = await s.get(ResearchGroup, code)
        if row is None:
            return False
        held = list(await s.scalars(select(Research.code).where(Research.group_code == code)))
        if hard:
            await s.delete(row)
            if held:
                mark_changes(s, RESEARCH_ENTITY, UPDATED, held)
            return True
        destination = await _destination(s, code, researches, move_to)
        if row.deleted_at is not None:
            return True
        live = list(
            await s.scalars(
                select(Research.code).where(Research.group_code == code, Research.deleted_at.is_(None))
            )
        )
        if researches == GROUP_RESEARCHES_DELETE and live:
            stamp = await _take_to_trash(s, live)
        else:
            stamp = await fresh_stamp(s, ())
        if held:
            await s.execute(
                update(Research)
                .where(Research.code.in_(held))
                .values(group_code=destination)
                .execution_options(**_SYNC_OFF)
            )
            mark_changes(s, RESEARCH_ENTITY, UPDATED, held)
        row.deleted_at = stamp
    return True


async def group_restore(code: str) -> bool:
    """Clear the deletion mark. ``True`` — the group was deleted and is back, alone."""
    async with write_scope() as s:
        row = await s.get(ResearchGroup, code)
        if row is None or row.deleted_at is None:
            return False
        row.deleted_at = None
    return True


__all__ = [
    "GROUP_SORT_BY_COLUMNS",
    "GROUP_SORT_BY_DEFAULT",
    "group_create",
    "group_delete",
    "group_get",
    "group_list",
    "group_restore",
    "group_search_texts",
    "group_update",
    "groups_any",
]
