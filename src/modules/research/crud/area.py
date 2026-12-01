"""CRUD of ``ResearchArea`` — the areas of a research. Each function owns its session.

A field longer than its column or holding a control character is refused (``fit``, ``clean``),
never cut; the body has no limit. An area is made under a live research only. A
soft delete takes the area's searches and sources under its mark — the notes belong to the
research and stay; a restore under a deleted research is refused.
"""

from __future__ import annotations

from sqlalchemy import func, select

from src.core.database import session_scope, write_scope
from src.modules.core_changes import DELETED, mark_changes
from src.modules.research.constants import AREA_BRIEF_MAX, AREA_DESCRIPTION_MAX, AREA_TITLE_MAX
from src.modules.research.crud.common import clean, fit, free_code
from src.modules.research.crud.tree import (
    area_branch,
    branch_codes,
    fresh_stamp,
    mark_branch,
    require_live_research,
    shown_with_research,
    unmark_branch,
)
from src.modules.research.models import Research, ResearchArea


async def area_create(
    *,
    research_code: str,
    title: str,
    description: str | None = None,
    objective: str | None = None,
    scope: str | None = None,
    expectations: str | None = None,
) -> ResearchArea:
    """A new area of a live research, with its brief; the body is written later."""
    async with write_scope() as s:
        await require_live_research(s, research_code)
        row = ResearchArea(
            code=await free_code(s, ResearchArea),
            research_code=research_code,
            title=fit(title, AREA_TITLE_MAX, "Area title"),
            description=fit(description, AREA_DESCRIPTION_MAX, "Area description", prose=True),
            objective=fit(objective, AREA_BRIEF_MAX, "Area objective", prose=True),
            scope=fit(scope, AREA_BRIEF_MAX, "Area scope", prose=True),
            expectations=fit(expectations, AREA_BRIEF_MAX, "Area expectations", prose=True),
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def area_get(code: str, *, include_deleted: bool = False) -> ResearchArea | None:
    statement = select(ResearchArea).where(ResearchArea.code == code)
    if not include_deleted:
        statement = statement.where(ResearchArea.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def areas_any(codes: list[str]) -> list[ResearchArea]:
    """Areas by codes, deleted ones included — for the previews of their codes."""
    if not codes:
        return []
    async with session_scope() as s:
        return list(await s.scalars(select(ResearchArea).where(ResearchArea.code.in_(codes))))


async def area_list_by_research(
    research_code: str, *, include_deleted: bool = False
) -> list[ResearchArea]:
    """The areas of a research in the order they were made."""
    statement = select(ResearchArea).where(ResearchArea.research_code == research_code)
    if not include_deleted:
        statement = statement.where(ResearchArea.deleted_at.is_(None))
    statement = statement.order_by(ResearchArea.created_at.asc(), ResearchArea.code.asc())
    async with session_scope() as s:
        return list(await s.scalars(statement))


async def area_update(
    code: str,
    *,
    title: str | None = None,
    description: str | None = None,
    objective: str | None = None,
    scope: str | None = None,
    expectations: str | None = None,
    body: str | None = None,
) -> ResearchArea | None:
    """Change the fields passed (``None`` — keep; the body without a limit); ``None`` — no live
    area."""
    async with write_scope() as s:
        row = await s.get(ResearchArea, code)
        if row is None or row.deleted_at is not None:
            return None
        if title is not None:
            row.title = fit(title, AREA_TITLE_MAX, "Area title")
        if description is not None:
            row.description = fit(description, AREA_DESCRIPTION_MAX, "Area description", prose=True)
        if objective is not None:
            row.objective = fit(objective, AREA_BRIEF_MAX, "Area objective", prose=True)
        if scope is not None:
            row.scope = fit(scope, AREA_BRIEF_MAX, "Area scope", prose=True)
        if expectations is not None:
            row.expectations = fit(expectations, AREA_BRIEF_MAX, "Area expectations", prose=True)
        if body is not None:
            row.body = clean(body, "Area body", prose=True)
        await s.flush()
        await s.refresh(row)
    return row


async def area_delete(code: str, *, hard: bool = False) -> bool:
    """Delete an area with its searches and sources; the research and its notes stay. ``True`` —
    it existed. Soft by default; an area deleted already stays as it is."""
    async with write_scope() as s:
        row = await s.get(ResearchArea, code)
        if row is None:
            return False
        parts = area_branch(code)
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


async def area_restore(code: str) -> bool:
    """Bring back an area and what left with it. ``True`` — it was deleted and is back; under a
    deleted research — a refusal naming the research."""
    async with write_scope() as s:
        row = await s.get(ResearchArea, code)
        if row is None or row.deleted_at is None:
            return False
        await require_live_research(s, row.research_code)
        await unmark_branch(s, area_branch(code), row.deleted_at)
        row.deleted_at = None
    return True


async def area_bodies_by_research(
    research_code: str, *, include_deleted: bool = False
) -> list[tuple[str, str]]:
    """``(code, body)`` of a research's areas — the corpus of the deep search.

    Two columns only: the bodies of areas weigh megabytes, and whole rows are not needed to search
    them.
    """
    statement = select(ResearchArea.code, ResearchArea.body).where(
        ResearchArea.research_code == research_code
    )
    if not include_deleted:
        statement = statement.where(ResearchArea.deleted_at.is_(None))
    async with session_scope() as s:
        return [(code, body) for code, body in (await s.execute(statement)).all()]


async def area_search_texts() -> list[tuple[str, str]]:
    """``(research_code, the area's whole text in one string)`` for every area its research's
    page shows.

    The brief (objective / scope / expectations) is searched on par with the synthesis: it is
    written in the person's words too. What an area consists of for the search its CRUD knows —
    the search service lists no columns.
    """
    statement = (
        select(
            ResearchArea.research_code,
            ResearchArea.title,
            ResearchArea.description,
            ResearchArea.objective,
            ResearchArea.scope,
            ResearchArea.expectations,
            ResearchArea.body,
        )
        .join(Research, Research.code == ResearchArea.research_code)
        .where(shown_with_research(ResearchArea))
    )
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [(research_code, "\n".join(filter(None, texts))) for research_code, *texts in rows]


async def area_count_by_research_codes(research_codes: list[str]) -> dict[str, int]:
    """``research_code → how many areas its page shows`` in one ``GROUP BY``."""
    if not research_codes:
        return {}
    statement = (
        select(ResearchArea.research_code, func.count())
        .join(Research, Research.code == ResearchArea.research_code)
        .where(ResearchArea.research_code.in_(research_codes), shown_with_research(ResearchArea))
        .group_by(ResearchArea.research_code)
    )
    async with session_scope() as s:
        return {code: count for code, count in (await s.execute(statement)).all()}


__all__ = [
    "area_bodies_by_research",
    "area_count_by_research_codes",
    "area_create",
    "area_delete",
    "area_get",
    "area_list_by_research",
    "area_restore",
    "area_search_texts",
    "area_update",
    "areas_any",
]
