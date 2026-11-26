"""CRUD of ``content_search_query`` — search runs. Each function owns its session.

A status moves only from the one expected (``UPDATE … WHERE status IN …``), together with
``status_at``: a run the reaper has closed meanwhile is not brought back by a late step of its
own coroutine — the update finds nothing, and the caller stops.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.sql.selectable import Select

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.content_search.constants import (
    ERROR_TEXT_MAX,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.content_search.crud.common import cut, free_code
from src.modules.content_search.models.query import ContentSearchQuery


async def query_create(
    *, search_engine: str, fetch_route: str | None, query: str, params: dict[str, Any] | None
) -> ContentSearchQuery:
    """A new run in ``pending``."""
    now = utc_now()
    async with write_scope() as s:
        row = ContentSearchQuery(
            code=await free_code(s, ContentSearchQuery),
            search_engine=search_engine,
            fetch_route=fetch_route,
            status=STATUS_PENDING,
            status_at=now,
            query=query,
            params=params,
            created_at=now,
            updated_at=now,
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def query_get(code: str, *, include_deleted: bool = False) -> ContentSearchQuery | None:
    statement = select(ContentSearchQuery).where(ContentSearchQuery.code == code)
    if not include_deleted:
        statement = statement.where(ContentSearchQuery.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def queries_any(codes: list[str]) -> list[ContentSearchQuery]:
    """Runs by codes, deleted ones included — for the previews of their codes."""
    if not codes:
        return []
    statement = select(ContentSearchQuery).where(ContentSearchQuery.code.in_(codes))
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def query_move(
    code: str,
    *,
    to: str,
    expected: tuple[str, ...],
    error_status: int | None = None,
    error_text: str | None = None,
) -> bool:
    """Move a run to ``to`` from one of ``expected``; ``False`` — it is no longer there."""
    now = utc_now()
    statement = (
        update(ContentSearchQuery)
        .where(ContentSearchQuery.code == code, ContentSearchQuery.status.in_(expected))
        .values(
            status=to,
            status_at=now,
            error_status=error_status,
            error_text=cut(error_text, ERROR_TEXT_MAX),
            updated_at=now,
        )
    )
    async with write_scope() as s:
        return (await s.execute(statement)).rowcount == 1


async def query_busy_slots(search_engine: str, *, since: datetime) -> int:
    """How many runs of this engine hold a slot: ``processing`` set no earlier than ``since``.

    A run older than that is one the reaper is about to close — a crashed process must not hold
    a slot until it does.
    """
    statement = (
        select(func.count())
        .select_from(ContentSearchQuery)
        .where(
            ContentSearchQuery.status == STATUS_PROCESSING,
            ContentSearchQuery.search_engine == search_engine,
            ContentSearchQuery.status_at >= since,
        )
    )
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one()


async def queries_reap(*, status: str, before: datetime, reason: str) -> int:
    """Close the runs standing in ``status`` since before ``before`` with ``error``; how many."""
    now = utc_now()
    statement = (
        update(ContentSearchQuery)
        .where(ContentSearchQuery.status == status, ContentSearchQuery.status_at < before)
        .values(
            status=STATUS_ERROR,
            status_at=now,
            error_status=None,
            error_text=cut(reason, ERROR_TEXT_MAX),
            updated_at=now,
        )
    )
    async with write_scope() as s:
        return (await s.execute(statement)).rowcount or 0


def _filtered(*, query: str | None, status: str | None, search_engine: str | None) -> Select:
    statement = select(ContentSearchQuery).where(ContentSearchQuery.deleted_at.is_(None))
    if query:
        statement = statement.where(ContentSearchQuery.query.ilike(f"%{query}%"))
    if status:
        statement = statement.where(ContentSearchQuery.status == status)
    if search_engine:
        statement = statement.where(ContentSearchQuery.search_engine == search_engine)
    return statement


# The columns a list may be sorted by — a whitelist: an unknown key falls back to ``created_at``.
QUERY_SORT_COLUMNS = {
    "created_at": ContentSearchQuery.created_at,
    "status_at": ContentSearchQuery.status_at,
    "status": ContentSearchQuery.status,
    "search_engine": ContentSearchQuery.search_engine,
    "query": ContentSearchQuery.query,
}


async def query_list(
    *,
    query: str | None = None,
    status: str | None = None,
    search_engine: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    offset: int = 0,
    limit: int = 50,
) -> list[ContentSearchQuery]:
    """Live runs by the filters; ``code`` breaks ties in the same direction."""
    column = QUERY_SORT_COLUMNS.get(sort_by, ContentSearchQuery.created_at)
    if sort_dir == "asc":
        order = (column.asc(), ContentSearchQuery.code.asc())
    else:
        order = (column.desc(), ContentSearchQuery.code.desc())
    statement = (
        _filtered(query=query, status=status, search_engine=search_engine)
        .order_by(*order)
        .offset(offset)
        .limit(limit)
    )
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def query_count(
    *, query: str | None = None, status: str | None = None, search_engine: str | None = None
) -> int:
    statement = _filtered(query=query, status=status, search_engine=search_engine)
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(statement.subquery()))).scalar_one()


__all__ = [
    "QUERY_SORT_COLUMNS",
    "queries_reap",
    "query_busy_slots",
    "query_count",
    "query_create",
    "query_get",
    "query_list",
    "query_move",
    "queries_any",
]
