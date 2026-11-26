"""CRUD of ``Research`` — researches. Each function owns its session.

Reads that need the group's name join ``research_group`` by ``group_code`` and return pairs
``(research, group | None)``: the name is never copied into the research, only the reference is.

A soft delete takes the research's areas, notes, searches and sources under one mark, and a
restore brings back what carries it (``crud.tree``). A purge leaves the cascade to the foreign
keys. The pages behind the sources belong to content_search and stay either way.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.sql.selectable import Select

from src.core.database import session_scope, write_scope
from src.modules.core_changes import DELETED, mark_changes
from src.modules.research.constants import (
    DOC_FILTERED,
    DOC_KEPT,
    RESEARCH_DESCRIPTION_MAX,
    RESEARCH_TITLE_MAX,
)
from src.modules.research.crud.common import clean, fit, free_code
from src.modules.research.crud.tree import (
    branch_codes,
    fresh_stamp,
    mark_branch,
    require_live_group,
    research_branch,
    shown_with_research,
    unmark_branch,
)
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchSourceDocument,
    ResearchSourceQuery,
)

ResearchWithGroup = tuple[Research, ResearchGroup | None]


def _filtered(
    statement: Select,
    *,
    codes: list[str] | None = None,
    group_code: str | None = None,
    include_deleted: bool = False,
) -> Select:
    """The filters of a list: the trash, a set of codes, a group.

    ``codes`` is the answer of the text search (``services.search``), done over the bodies in
    Python: ``None`` — no search, an empty list — searched and found nothing. ``group_code``:
    ``None`` — any, ``""`` — only the ungrouped (the one way to ask for ``NULL``), a code — that
    group.
    """
    if not include_deleted:
        statement = statement.where(Research.deleted_at.is_(None))
    if codes is not None:
        statement = statement.where(Research.code.in_(codes))
    if group_code == "":
        statement = statement.where(Research.group_code.is_(None))
    elif group_code is not None:
        statement = statement.where(Research.group_code == group_code)
    return statement


def _with_group() -> Select:
    """A research and its group; an outer join keeps the ungrouped rows."""
    return select(Research, ResearchGroup).outerjoin(
        ResearchGroup, Research.group_code == ResearchGroup.code
    )


def _children_count(model, *conditions):
    """A scalar subquery «how many children of this research its page shows».

    Correlated with the outer ``Research``, so it fits straight into ``ORDER BY``: the row counts
    its children by separate ``GROUP BY`` queries, but a list sorts by them only in SQL.
    """
    return (
        select(func.count())
        .select_from(model)
        .where(model.research_code == Research.code, shown_with_research(model), *conditions)
        .scalar_subquery()
    )


# What the list may be sorted by — a whitelist: an unknown key falls back to the default. The
# columns of the registry table plus the date of creation.
RESEARCH_SORT_COLUMNS = {
    "created_at": Research.created_at,
    "updated_at": Research.updated_at,
    "title": Research.title,
    "area_count": _children_count(ResearchArea),
    "query_count": _children_count(ResearchSourceQuery),
    "document_count": _children_count(ResearchSourceDocument),
    "document_kept": _children_count(ResearchSourceDocument, ResearchSourceDocument.status == DOC_KEPT),
    "document_filtered": _children_count(
        ResearchSourceDocument, ResearchSourceDocument.status == DOC_FILTERED
    ),
}
RESEARCH_SORT_DEFAULT = "created_at"


async def research_create(
    *,
    title: str,
    description: str | None = None,
    body: str | None = None,
    group_code: str | None = None,
) -> Research:
    """A new research; ``group_code`` — a live group, empty — none."""
    async with write_scope() as s:
        if group_code:
            await require_live_group(s, group_code)
        row = Research(
            code=await free_code(s, Research),
            group_code=group_code or None,
            title=fit(title, RESEARCH_TITLE_MAX, "Research title"),
            description=fit(description, RESEARCH_DESCRIPTION_MAX, "Research description", prose=True),
            body=clean(body, "Research body", prose=True) or "",
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def research_get(code: str, *, include_deleted: bool = False) -> Research | None:
    statement = select(Research).where(Research.code == code)
    if not include_deleted:
        statement = statement.where(Research.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def research_get_with_group(
    code: str, *, include_deleted: bool = False
) -> ResearchWithGroup | None:
    statement = _filtered(_with_group(), include_deleted=include_deleted).where(Research.code == code)
    async with session_scope() as s:
        row = (await s.execute(statement)).first()
    return (row[0], row[1]) if row else None


async def researches_any(codes: list[str]) -> list[Research]:
    """Researches by codes, deleted ones included — for the previews of their codes."""
    if not codes:
        return []
    async with session_scope() as s:
        return list(await s.scalars(select(Research).where(Research.code.in_(codes))))


async def research_list_paged(
    *,
    codes: list[str] | None = None,
    sort_by: str = RESEARCH_SORT_DEFAULT,
    sort_dir: str = "desc",
    offset: int = 0,
    limit: int = 200,
    group_code: str | None = None,
    include_deleted: bool = False,
) -> list[ResearchWithGroup]:
    """A page of the list, sorted by a key of ``RESEARCH_SORT_COLUMNS`` (an unknown one —
    ``created_at``); the code breaks ties in the same direction."""
    column = RESEARCH_SORT_COLUMNS.get(sort_by, Research.created_at)
    if sort_dir == "asc":
        order = (column.asc(), Research.code.asc())
    else:
        order = (column.desc(), Research.code.desc())
    statement = (
        _filtered(_with_group(), codes=codes, group_code=group_code, include_deleted=include_deleted)
        .order_by(*order)
        .offset(offset)
        .limit(limit)
    )
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [(row[0], row[1]) for row in rows]


async def research_count(
    *, codes: list[str] | None = None, group_code: str | None = None, include_deleted: bool = False
) -> int:
    statement = _filtered(
        select(func.count()).select_from(Research),
        codes=codes,
        group_code=group_code,
        include_deleted=include_deleted,
    )
    async with session_scope() as s:
        return int((await s.execute(statement)).scalar_one())


async def research_list_with_group(*, group_code: str | None = None) -> list[ResearchWithGroup]:
    """Live researches, the most recently updated first — the agent's list."""
    statement = _filtered(_with_group(), group_code=group_code).order_by(
        Research.updated_at.desc(), Research.code.desc()
    )
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [(row[0], row[1]) for row in rows]


async def research_update(
    code: str,
    *,
    title: str | None = None,
    description: str | None = None,
    body: str | None = None,
    group_code: str | None = None,
) -> Research | None:
    """Change the fields passed (``None`` — keep); ``None`` — no live research.

    ``group_code=""`` takes it out of its group: an empty string is «not set» for every text field
    of the module, and for a reference the one form of «not set» is ``NULL``. A group named must
    be live, and it is checked before anything is written.
    """
    async with write_scope() as s:
        row = await s.get(Research, code)
        if row is None or row.deleted_at is not None:
            return None
        if group_code:
            await require_live_group(s, group_code)
        if title is not None:
            row.title = fit(title, RESEARCH_TITLE_MAX, "Research title")
        if description is not None:
            row.description = fit(description, RESEARCH_DESCRIPTION_MAX, "Research description", prose=True)
        if body is not None:
            row.body = clean(body, "Research body", prose=True)
        if group_code is not None:
            row.group_code = group_code or None
        await s.flush()
        await s.refresh(row)
    return row


async def research_count_by_group_codes(group_codes: list[str]) -> dict[str, int]:
    """``group_code → how many live researches`` in one ``GROUP BY`` — for the list of groups."""
    if not group_codes:
        return {}
    statement = (
        select(Research.group_code, func.count())
        .where(Research.group_code.in_(group_codes), Research.deleted_at.is_(None))
        .group_by(Research.group_code)
    )
    async with session_scope() as s:
        return {code: count for code, count in (await s.execute(statement)).all()}


async def research_updated_at_by_group_codes(group_codes: list[str]) -> dict[str, datetime]:
    """``group_code → the latest update among its live researches`` in one ``GROUP BY``.

    A group without researches is absent: «no work here» is no date, not an early one.
    """
    if not group_codes:
        return {}
    statement = (
        select(Research.group_code, func.max(Research.updated_at))
        .where(Research.group_code.in_(group_codes), Research.deleted_at.is_(None))
        .group_by(Research.group_code)
    )
    async with session_scope() as s:
        return {code: updated_at for code, updated_at in (await s.execute(statement)).all()}


async def research_delete(code: str, *, hard: bool = False) -> bool:
    """Delete a research with everything it holds. ``True`` — it existed.

    Soft (default): its live areas, notes, searches and sources take the research's mark, and a
    research deleted already stays as it is. Hard: the row goes and the foreign keys take the rest.
    """
    async with write_scope() as s:
        row = await s.get(Research, code)
        if row is None:
            return False
        parts = research_branch([code])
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


async def research_restore(code: str) -> bool:
    """Bring back a research and what left with it. ``True`` — it was deleted and is back."""
    async with write_scope() as s:
        row = await s.get(Research, code)
        if row is None or row.deleted_at is None:
            return False
        await unmark_branch(s, research_branch([code]), row.deleted_at)
        row.deleted_at = None
    return True


async def research_search_texts(
    *, include_body: bool = True, include_deleted: bool = False
) -> list[tuple[str, str | None, str]]:
    """``(code, group_code, the research's own text in one string)`` across the registry.

    ``group_code`` rides along because the search by groups asks not «which research matched» but
    «which group holds it»; ``None`` — ungrouped. ``include_body=False`` leaves what a row of the
    list shows — the title and the description: the CRUD decides what a layer is made of, the
    search does not list columns.
    """
    columns = [Research.title, Research.description]
    if include_body:
        columns.append(Research.body)
    statement = select(Research.code, Research.group_code, *columns)
    if not include_deleted:
        statement = statement.where(Research.deleted_at.is_(None))
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [(code, group_code, "\n".join(filter(None, texts))) for code, group_code, *texts in rows]


__all__ = [
    "RESEARCH_SORT_COLUMNS",
    "RESEARCH_SORT_DEFAULT",
    "ResearchWithGroup",
    "research_count",
    "research_count_by_group_codes",
    "research_create",
    "research_delete",
    "research_get",
    "research_get_with_group",
    "research_list_paged",
    "research_list_with_group",
    "research_restore",
    "research_search_texts",
    "research_update",
    "research_updated_at_by_group_codes",
    "researches_any",
]
