"""CRUD of ``ResearchSourceQuery`` — the searches of an area. Each function owns its session,
or writes in the caller's when it passes one.

A search is made when an area is searched (``services.search_run``) and ties the area to a run of
content_search; it holds links only. Its research is its area's, read from the area itself rather
than taken from the caller — a chain that does not close is a state the schema cannot refuse. A
soft delete takes the search's sources under its mark; the run and its pages belong to
content_search and stay.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_scope, write_scope
from src.modules.core_changes import DELETED, mark_changes
from src.modules.research.crud.common import free_code, writing
from src.modules.research.crud.tree import (
    branch_codes,
    fresh_stamp,
    mark_branch,
    query_branch,
    require_live_area,
    require_live_research,
    shown_with_research,
    unmark_branch,
)
from src.modules.research.models import Research, ResearchArea, ResearchSourceQuery


async def source_query_create(
    *, area_code: str, search_code: str, query: str, session: AsyncSession | None = None
) -> ResearchSourceQuery:
    """A new search of a live area, tied to the run ``search_code``."""
    async with writing(session) as s:
        area = await require_live_area(s, area_code)
        row = ResearchSourceQuery(
            code=await free_code(s, ResearchSourceQuery),
            research_code=area.research_code,
            area_code=area_code,
            search_code=search_code,
            query=query,
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def source_query_get(code: str, *, include_deleted: bool = False) -> ResearchSourceQuery | None:
    statement = select(ResearchSourceQuery).where(ResearchSourceQuery.code == code)
    if not include_deleted:
        statement = statement.where(ResearchSourceQuery.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def source_queries_any(
    codes: list[str],
) -> list[tuple[ResearchSourceQuery, ResearchArea | None]]:
    """Searches by codes with their areas, deleted ones included — for the previews of their
    codes."""
    if not codes:
        return []
    statement = (
        select(ResearchSourceQuery, ResearchArea)
        .outerjoin(ResearchArea, ResearchArea.code == ResearchSourceQuery.area_code)
        .where(ResearchSourceQuery.code.in_(codes))
    )
    async with session_scope() as s:
        return [(row, area) for row, area in (await s.execute(statement)).all()]


async def _list(condition, *, include_deleted: bool) -> list[ResearchSourceQuery]:
    """Searches by a condition of their level, in the order they were run."""
    statement = select(ResearchSourceQuery).where(condition)
    if not include_deleted:
        statement = statement.where(ResearchSourceQuery.deleted_at.is_(None))
    statement = statement.order_by(ResearchSourceQuery.created_at.asc(), ResearchSourceQuery.code.asc())
    async with session_scope() as s:
        return list(await s.scalars(statement))


async def source_query_list_by_research(
    research_code: str, *, include_deleted: bool = False
) -> list[ResearchSourceQuery]:
    return await _list(ResearchSourceQuery.research_code == research_code, include_deleted=include_deleted)


async def source_query_list_by_area(
    area_code: str, *, include_deleted: bool = False
) -> list[ResearchSourceQuery]:
    return await _list(ResearchSourceQuery.area_code == area_code, include_deleted=include_deleted)


async def source_query_delete(code: str, *, hard: bool = False) -> bool:
    """Delete a search with its sources; the run of content_search stays. ``True`` — it existed.
    Soft by default; a search deleted already stays as it is."""
    async with write_scope() as s:
        row = await s.get(ResearchSourceQuery, code)
        if row is None:
            return False
        parts = query_branch(code)
        if hard:
            gone = await branch_codes(s, parts)
            await s.delete(row)
            for entity, codes in gone:
                mark_changes(s, entity, DELETED, codes)
        elif row.deleted_at is None:
            stamp = await fresh_stamp(s, parts)
            await mark_branch(s, parts, stamp)
            row.deleted_at = stamp
    return True


async def source_query_restore(code: str) -> bool:
    """Bring back a search and its sources that left with it. ``True`` — it was deleted and is
    back; under a deleted research or area — a refusal naming the higher of them."""
    async with write_scope() as s:
        row = await s.get(ResearchSourceQuery, code)
        if row is None or row.deleted_at is None:
            return False
        await require_live_research(s, row.research_code)
        await require_live_area(s, row.area_code)
        await unmark_branch(s, query_branch(code), row.deleted_at)
        row.deleted_at = None
    return True


async def source_query_count_by_research_codes(research_codes: list[str]) -> dict[str, int]:
    """``research_code → how many searches its page shows`` in one ``GROUP BY``."""
    if not research_codes:
        return {}
    statement = (
        select(ResearchSourceQuery.research_code, func.count())
        .join(Research, Research.code == ResearchSourceQuery.research_code)
        .where(
            ResearchSourceQuery.research_code.in_(research_codes),
            shown_with_research(ResearchSourceQuery),
        )
        .group_by(ResearchSourceQuery.research_code)
    )
    async with session_scope() as s:
        return {code: count for code, count in (await s.execute(statement)).all()}


__all__ = [
    "source_queries_any",
    "source_query_count_by_research_codes",
    "source_query_create",
    "source_query_delete",
    "source_query_get",
    "source_query_list_by_area",
    "source_query_list_by_research",
    "source_query_restore",
]
