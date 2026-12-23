"""The tree of a research: what hangs under what, which parent must be alive, how one deletion
marks a branch.

The tree is research → area → search → source, and research → note; a group stands beside it, a
layout rather than a parent. A soft delete takes the live rows under its root and puts **one mark**
(``deleted_at``) on all of them; a restore brings back exactly the rows that carry the root's mark —
a row deleted earlier, on its own, keeps its own mark and stays in the trash. The mark has
one-second precision (``utc_now``), and two deletions within one second would share one:
``fresh_stamp`` moves a new mark past every mark the branch already holds.

A live row always has live parents: a deletion marks every live row under it, and a restore under
a deleted parent is refused (``require_live_*``). So a list under a live parent shows its live
children, and a list under a deleted one shows them all — they left with it or before it.

A purge (``hard=True``) is a physical ``DELETE`` of the root, and the foreign keys cascade it down
the tree; the codes of what goes with it are read first, because the change feed sees bulk
statements only by the codes named to it.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from src.core.utils.date import utc_now
from src.modules.core_changes import UPDATED, mark_changes
from src.modules.research.codes import tagged
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    AREA_ENTITY,
    GROUP_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    NOTE_ENTITY,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_ENTITY,
    SOURCE_QUERY_CODE_PREFIX,
    SOURCE_QUERY_ENTITY,
)
from src.modules.research.errors import (
    AREA_DELETED,
    AREA_NOT_FOUND,
    GROUP_DELETED,
    GROUP_NOT_FOUND,
    NOTE_DELETED,
    NOTE_NOT_FOUND,
    QUERY_DELETED,
    QUERY_NOT_FOUND,
    RESEARCH_DELETED,
    RESEARCH_NOT_FOUND,
    ResearchRuleError,
)
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)

Part = tuple[type, ColumnElement[bool], str]
"""One table of a branch: the model, the condition that picks its rows under the root, and the
change-feed entity its rows go out as."""

_SYNC_OFF = {"synchronize_session": False}

# Everything a research holds, in the order a purge would name it.
_UNDER_RESEARCH = (
    (ResearchArea, AREA_ENTITY),
    (ResearchNote, NOTE_ENTITY),
    (ResearchSourceQuery, SOURCE_QUERY_ENTITY),
    (ResearchSourceDocument, SOURCE_DOCUMENT_ENTITY),
)


def research_branch(codes: Sequence[str]) -> tuple[Part, ...]:
    """What these researches hold: their areas, notes, searches and sources."""
    return tuple((model, model.research_code.in_(codes), entity) for model, entity in _UNDER_RESEARCH)


def area_branch(code: str) -> tuple[Part, ...]:
    """What an area holds: its searches and their sources. Notes belong to the research."""
    return (
        (ResearchSourceQuery, ResearchSourceQuery.area_code == code, SOURCE_QUERY_ENTITY),
        (ResearchSourceDocument, ResearchSourceDocument.area_code == code, SOURCE_DOCUMENT_ENTITY),
    )


def query_branch(code: str) -> tuple[Part, ...]:
    """What a search holds: the sources its run found."""
    return ((ResearchSourceDocument, ResearchSourceDocument.query_code == code, SOURCE_DOCUMENT_ENTITY),)


def shown_with_research(model) -> ColumnElement[bool]:
    """A child shows on its research's page: a live one under a live research, every one under a
    deleted research. For a query that joins or correlates ``Research``."""
    return or_(model.deleted_at.is_(None), Research.deleted_at.is_not(None))


async def fresh_stamp(s: AsyncSession, parts: Sequence[Part]) -> datetime:
    """A deletion mark no row of the branch carries yet: now, moved a second forward while it
    collides with an earlier deletion inside the branch."""
    taken: set[datetime] = set()
    for model, condition, _ in parts:
        taken.update(
            await s.scalars(select(model.deleted_at).where(condition, model.deleted_at.is_not(None)))
        )
    stamp = utc_now()
    while stamp in taken:
        stamp += timedelta(seconds=1)
    return stamp


async def mark_branch(s: AsyncSession, parts: Sequence[Part], stamp: datetime) -> None:
    """Put ``stamp`` on the live rows of every part — the rows this deletion takes with it."""
    for model, condition, entity in parts:
        codes = list(await s.scalars(select(model.code).where(condition, model.deleted_at.is_(None))))
        if codes:
            await s.execute(
                update(model)
                .where(model.code.in_(codes))
                .values(deleted_at=stamp)
                .execution_options(**_SYNC_OFF)
            )
            mark_changes(s, entity, UPDATED, codes)


async def unmark_branch(s: AsyncSession, parts: Sequence[Part], stamp: datetime) -> None:
    """Take ``stamp`` off the rows of every part that left with it; an earlier mark stays."""
    for model, condition, entity in parts:
        codes = list(await s.scalars(select(model.code).where(condition, model.deleted_at == stamp)))
        if codes:
            await s.execute(
                update(model)
                .where(model.code.in_(codes))
                .values(deleted_at=None)
                .execution_options(**_SYNC_OFF)
            )
            mark_changes(s, entity, UPDATED, codes)


async def branch_codes(s: AsyncSession, parts: Sequence[Part]) -> list[tuple[str, list[str]]]:
    """``(entity, codes)`` of every row of the branch, deleted ones included — what a purge of
    the root takes with it."""
    found = []
    for model, condition, entity in parts:
        codes = list(await s.scalars(select(model.code).where(condition)))
        if codes:
            found.append((entity, codes))
    return found


def _alive(row, code: str, *, noun: str, prefix: str, missing: str, deleted: str):
    """``row`` when it exists and is live; otherwise the refusal naming it by its prefixed code."""
    tagged_code = tagged(prefix, code)
    if row is None:
        raise ResearchRuleError(missing, f"{noun} {tagged_code} not found.", params={"code": tagged_code})
    if row.deleted_at is not None:
        raise ResearchRuleError(
            deleted, f"{noun} {tagged_code} is deleted — restore it first.", params={"code": tagged_code}
        )
    return row


async def require_live_group(s: AsyncSession, code: str) -> ResearchGroup:
    """The live group ``code``; missing or deleted — a refusal naming it."""
    return _alive(
        await s.get(ResearchGroup, code),
        code,
        noun="Group",
        prefix=GROUP_CODE_PREFIX,
        missing=GROUP_NOT_FOUND,
        deleted=GROUP_DELETED,
    )


async def require_live_research(s: AsyncSession, code: str) -> Research:
    """The live research ``code``; missing or deleted — a refusal naming it."""
    return _alive(
        await s.get(Research, code),
        code,
        noun="Research",
        prefix=RESEARCH_CODE_PREFIX,
        missing=RESEARCH_NOT_FOUND,
        deleted=RESEARCH_DELETED,
    )


async def require_live_area(s: AsyncSession, code: str, *, lock: bool = False) -> ResearchArea:
    """The live area ``code``; missing or deleted — a refusal naming it. Its research is live by
    the tree's rule. ``lock`` holds the row until the transaction ends: a row written under the
    area then takes the research a concurrent move gave it (``crud.move``)."""
    return _alive(
        await s.get(ResearchArea, code, with_for_update=True if lock else None),
        code,
        noun="Area",
        prefix=AREA_CODE_PREFIX,
        missing=AREA_NOT_FOUND,
        deleted=AREA_DELETED,
    )


async def require_live_query(s: AsyncSession, code: str) -> ResearchSourceQuery:
    """The live search ``code``; missing or deleted — a refusal naming it."""
    return _alive(
        await s.get(ResearchSourceQuery, code),
        code,
        noun="Search",
        prefix=SOURCE_QUERY_CODE_PREFIX,
        missing=QUERY_NOT_FOUND,
        deleted=QUERY_DELETED,
    )


async def require_live_note(s: AsyncSession, code: str) -> ResearchNote:
    """The live note ``code``; missing or deleted — a refusal naming it."""
    return _alive(
        await s.get(ResearchNote, code),
        code,
        noun="Note",
        prefix=NOTE_CODE_PREFIX,
        missing=NOTE_NOT_FOUND,
        deleted=NOTE_DELETED,
    )


__all__ = [
    "Part",
    "area_branch",
    "branch_codes",
    "fresh_stamp",
    "mark_branch",
    "query_branch",
    "require_live_area",
    "require_live_group",
    "require_live_note",
    "require_live_query",
    "require_live_research",
    "research_branch",
    "shown_with_research",
    "unmark_branch",
]
