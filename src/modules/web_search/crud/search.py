"""CRUD of ``web_search`` — search runs. Each function owns its session.

A status moves only from the one expected (``UPDATE … WHERE status IN …``), together with
``status_at``: a run the reaper has closed meanwhile is not brought back by a late step of its
own coroutine — the update finds nothing, and the caller stops.

The list filters the query text in Python (``crud.listing``): SQL keeps the other filters and the
order and gets back only the codes of the page shown.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.web_search.constants import (
    ERROR_TEXT_MAX,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.web_search.crud.listing import codes_holding_text, rows_by_codes_in_order
from src.modules.web_search.crud.writing import cut, free_code
from src.modules.web_search.models.search import WebSearch

# The columns a list may be sorted by — a whitelist: an unknown key falls back to ``created_at``.
SEARCH_SORT_COLUMNS = {
    "created_at": WebSearch.created_at,
    "status_at": WebSearch.status_at,
    "status": WebSearch.status,
    "search_engine": WebSearch.search_engine,
    "query": WebSearch.query,
}


async def search_create(
    *, search_engine: str, fetch_route: str | None, query: str, params: dict[str, Any] | None
) -> WebSearch:
    """A new run in ``pending``."""
    now = utc_now()
    async with write_scope() as s:
        row = WebSearch(
            code=await free_code(s, WebSearch),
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


async def search_get(code: str, *, include_deleted: bool = False) -> WebSearch | None:
    statement = select(WebSearch).where(WebSearch.code == code)
    if not include_deleted:
        statement = statement.where(WebSearch.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def search_list_by_codes(codes: list[str], *, include_deleted: bool = False) -> list[WebSearch]:
    """Runs by codes; the order is not kept. Deleted ones too with ``include_deleted`` — the
    previews of their codes and the consumers that keep a run's code answer for them."""
    if not codes:
        return []
    statement = select(WebSearch).where(WebSearch.code.in_(codes))
    if not include_deleted:
        statement = statement.where(WebSearch.deleted_at.is_(None))
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def search_move(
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
        update(WebSearch)
        .where(WebSearch.code == code, WebSearch.status.in_(expected))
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


async def search_query_put(code: str, query: str) -> bool:
    """Write a run's query as given — a deleted run too; ``False`` — no such run.

    The content repair's write (``content_repair``): a query is never changed once the run starts,
    and rewriting the codes it quotes moves data rather than restarting anything.
    """
    async with write_scope() as s:
        row = await s.get(WebSearch, code)
        if row is None:
            return False
        row.query = query
    return True


async def search_count_busy_by_engine(search_engine: str, *, since: datetime) -> int:
    """How many runs of this engine hold a slot: ``processing`` set no earlier than ``since``.

    A run older than that is one the reaper is about to close — a crashed process must not hold
    a slot until it does.
    """
    statement = (
        select(func.count())
        .select_from(WebSearch)
        .where(
            WebSearch.status == STATUS_PROCESSING,
            WebSearch.search_engine == search_engine,
            WebSearch.status_at >= since,
        )
    )
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one()


async def search_reap(*, status: str, before: datetime, reason: str) -> int:
    """Close the runs standing in ``status`` since before ``before`` with ``error``; how many."""
    now = utc_now()
    statement = (
        update(WebSearch)
        .where(WebSearch.status == status, WebSearch.status_at < before)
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


def _conditions(*, status: str | None, search_engine: str | None) -> list[Any]:
    """The filters SQL applies: live runs, the status and the engine asked."""
    conditions = [WebSearch.deleted_at.is_(None)]
    if status:
        conditions.append(WebSearch.status == status)
    if search_engine:
        conditions.append(WebSearch.search_engine == search_engine)
    return conditions


async def search_list(
    *,
    query: str | None = None,
    status: str | None = None,
    search_engine: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    offset: int = 0,
    limit: int = 50,
) -> list[WebSearch]:
    """Live runs by the filters — text in the query, status, engine; ``code`` breaks ties in the
    same direction."""
    column = SEARCH_SORT_COLUMNS.get(sort_by, WebSearch.created_at)
    if sort_dir == "asc":
        order = (column.asc(), WebSearch.code.asc())
    else:
        order = (column.desc(), WebSearch.code.desc())
    conditions = _conditions(status=status, search_engine=search_engine)
    async with session_scope() as s:
        if not query:
            rows = await s.execute(
                select(WebSearch).where(*conditions).order_by(*order).offset(offset).limit(limit)
            )
            return list(rows.scalars().all())
        matched = await codes_holding_text(
            s, select(WebSearch.code, WebSearch.query).where(*conditions).order_by(*order), query
        )
        return await rows_by_codes_in_order(s, WebSearch, matched[offset : offset + limit])


async def search_count(
    *, query: str | None = None, status: str | None = None, search_engine: str | None = None
) -> int:
    conditions = _conditions(status=status, search_engine=search_engine)
    async with session_scope() as s:
        if query:
            statement = select(WebSearch.code, WebSearch.query).where(*conditions)
            return len(await codes_holding_text(s, statement, query))
        statement = select(func.count()).select_from(WebSearch).where(*conditions)
        return (await s.execute(statement)).scalar_one()


__all__ = [
    "SEARCH_SORT_COLUMNS",
    "search_count",
    "search_count_busy_by_engine",
    "search_create",
    "search_get",
    "search_list",
    "search_list_by_codes",
    "search_move",
    "search_query_put",
    "search_reap",
]
