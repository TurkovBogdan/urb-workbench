"""CRUD of ``LlmProvidersSession``. A database session per function."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import case, delete, distinct, func, select, update

from src.core.database import session_scope, write_scope
from src.modules.llm_providers.constants import (
    COMPLETION_STATUS_ERROR,
    ROLE_USER,
    SESSION_PAGE_SIZE_DEFAULT,
    SESSION_SORT_ASC,
    SESSION_SORT_CREATED,
    SESSION_SORT_DESC,
    SESSION_SORT_DIRECTIONS,
    SESSION_SORT_LAST_ACTIVITY,
    SESSION_SORT_TITLE,
    SESSION_SORTS,
    SESSION_STATUS_ACTIVE,
    SESSION_STATUSES,
    SESSION_TYPES,
)
from src.modules.llm_providers.crud.search import text_hit
from src.modules.llm_providers.models import (
    LlmProvidersBlock,
    LlmProvidersCompletion,
    LlmProvidersSession,
)
from src.modules.llm_providers.ordering import title_key


@dataclass(frozen=True)
class SessionListRow:
    """A row of the chat list: the session and what the journal says about it."""

    session: LlmProvidersSession
    last_activity_at: datetime
    turns: int
    failed: int


def _require_type(type_: str) -> None:
    if type_ not in SESSION_TYPES:
        raise ValueError(f"unknown session type: {type_!r}")


def _require_status(status: str) -> None:
    if status not in SESSION_STATUSES:
        raise ValueError(f"unknown session status: {status!r}")


async def session_get(session_id: int) -> LlmProvidersSession | None:
    async with session_scope() as s:
        return await s.get(LlmProvidersSession, session_id)


async def session_list(
    *, status: str | None = None, type_: str | None = None, limit: int = 100, offset: int = 0
) -> list[LlmProvidersSession]:
    """Sessions from the newest to the oldest."""
    stmt = select(LlmProvidersSession)
    if status is not None:
        _require_status(status)
        stmt = stmt.where(LlmProvidersSession.status == status)
    if type_ is not None:
        _require_type(type_)
        stmt = stmt.where(LlmProvidersSession.type == type_)
    stmt = (
        stmt.order_by(LlmProvidersSession.created_at.desc(), LlmProvidersSession.id.desc())
        .limit(limit)
        .offset(offset)
    )
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


async def _ids_titled(query: str, filters: list[Any]) -> list[int]:
    """Ids of the sessions whose title holds ``query``, case aside — matched in Python
    (``crud/search.py``), so the page and the count below stay in SQL."""
    stmt = select(LlmProvidersSession.id, LlmProvidersSession.title).where(*filters)
    async with session_scope() as s:
        rows = (await s.execute(stmt)).all()
    return [session_id for session_id, title in rows if text_hit(query, title)]


async def _ids_by_title(filters: list[Any], *, ascending: bool) -> list[int]:
    """Ids of the sessions under ``filters`` in title order, compared in Python
    (``ordering.title_key``): ``ORDER BY title`` would put capitals before small letters on SQLite
    and follow the collation on PostgreSQL."""
    stmt = select(LlmProvidersSession.id, LlmProvidersSession.title).where(*filters)
    async with session_scope() as s:
        rows = (await s.execute(stmt)).all()
    ordered = sorted(rows, key=lambda row: (title_key(row.title), row.id), reverse=not ascending)
    return [session_id for session_id, _ in ordered]


async def session_page(
    *,
    type_: str | None = None,
    query: str | None = None,
    sort: str = SESSION_SORT_LAST_ACTIVITY,
    direction: str = SESSION_SORT_DESC,
    limit: int = SESSION_PAGE_SIZE_DEFAULT,
    offset: int = 0,
) -> tuple[list[SessionListRow], int]:
    """A page of the chat list and their total under the same filters.

    The last activity is the time of the journal's last block, for a chat without blocks the time
    it was created; turns are the person's messages; failures are the calls with
    ``status=error``. The page is one query with subqueries over the blocks and the calls: the
    session has no columns of its own for these. The title order is computed in Python
    (``_ids_by_title``), and the page then reads only its own sessions.
    """
    if sort not in SESSION_SORTS:
        raise ValueError(f"unknown session sort: {sort!r}")
    if direction not in SESSION_SORT_DIRECTIONS:
        raise ValueError(f"unknown sort direction: {direction!r}")
    blocks = (
        select(
            LlmProvidersBlock.session_id.label("session_id"),
            func.max(LlmProvidersBlock.created_at).label("last_block_at"),
            func.count(
                distinct(case((LlmProvidersBlock.role == ROLE_USER, LlmProvidersBlock.turn_index)))
            ).label("turns"),
        )
        .group_by(LlmProvidersBlock.session_id)
        .subquery()
    )
    failures = (
        select(
            LlmProvidersCompletion.session_id.label("session_id"),
            func.count().label("failed"),
        )
        .where(LlmProvidersCompletion.status == COMPLETION_STATUS_ERROR)
        .group_by(LlmProvidersCompletion.session_id)
        .subquery()
    )
    last_activity = func.coalesce(blocks.c.last_block_at, LlmProvidersSession.created_at)

    filters: list[Any] = []
    if type_ is not None:
        _require_type(type_)
        filters.append(LlmProvidersSession.type == type_)
    needle = (query or "").strip()
    if needle:
        filters.append(LlmProvidersSession.id.in_(await _ids_titled(needle, filters)))

    ascending = direction == SESSION_SORT_ASC
    page = (
        select(
            LlmProvidersSession,
            last_activity.label("last_activity_at"),
            func.coalesce(blocks.c.turns, 0),
            func.coalesce(failures.c.failed, 0),
        )
        .outerjoin(blocks, blocks.c.session_id == LlmProvidersSession.id)
        .outerjoin(failures, failures.c.session_id == LlmProvidersSession.id)
    )
    if sort == SESSION_SORT_TITLE:
        ordered = await _ids_by_title(filters, ascending=ascending)
        wanted = ordered[offset : offset + limit]
        async with session_scope() as s:
            found = (await s.execute(page.where(LlmProvidersSession.id.in_(wanted)))).all()
        place = {session_id: index for index, session_id in enumerate(wanted)}
        rows = sorted(found, key=lambda row: place[row[0].id])
        total = len(ordered)
    else:
        sort_column = {
            SESSION_SORT_LAST_ACTIVITY: last_activity,
            SESSION_SORT_CREATED: LlmProvidersSession.created_at,
        }[sort]
        stmt = (
            page.where(*filters)
            .order_by(
                sort_column.asc() if ascending else sort_column.desc(),
                LlmProvidersSession.id.asc() if ascending else LlmProvidersSession.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        count = select(func.count()).select_from(LlmProvidersSession).where(*filters)
        async with session_scope() as s:
            rows = (await s.execute(stmt)).all()
            total = (await s.execute(count)).scalar_one()
    return [
        SessionListRow(session=session, last_activity_at=last_at, turns=int(turns), failed=int(failed))
        for session, last_at, turns, failed in rows
    ], int(total)


async def session_create(
    *,
    type_: str,
    title: str | None = None,
    status: str = SESSION_STATUS_ACTIVE,
    meta: dict[str, Any] | None = None,
) -> LlmProvidersSession:
    _require_type(type_)
    _require_status(status)
    async with write_scope() as s:
        row = LlmProvidersSession(type=type_, title=title, status=status, meta=meta or {})
        s.add(row)
        await s.flush()
    return row


async def session_set_status(session_id: int, status: str) -> bool:
    _require_status(status)
    stmt = (
        update(LlmProvidersSession)
        .where(LlmProvidersSession.id == session_id)
        .values(status=status)
    )
    async with write_scope() as s:
        result = await s.execute(stmt)
    return (result.rowcount or 0) > 0


async def session_set_title(session_id: int, title: str) -> bool:
    stmt = (
        update(LlmProvidersSession)
        .where(LlmProvidersSession.id == session_id)
        .values(title=title)
    )
    async with write_scope() as s:
        result = await s.execute(stmt)
    return (result.rowcount or 0) > 0


async def session_merge_meta(session_id: int, changes: dict[str, Any]) -> LlmProvidersSession | None:
    """Add keys to ``meta``; the session's other keys stay as they were."""
    async with write_scope() as s:
        row = await s.get(LlmProvidersSession, session_id)
        if row is None:
            return None
        row.meta = {**(row.meta or {}), **changes}
        await s.flush()
    return row


async def session_delete_by_id(session_id: int) -> bool:
    """Delete a session; its calls and blocks go with it by cascade."""
    async with write_scope() as s:
        result = await s.execute(
            delete(LlmProvidersSession).where(LlmProvidersSession.id == session_id)
        )
    return (result.rowcount or 0) > 0


__all__ = [
    "SessionListRow",
    "session_get",
    "session_list",
    "session_page",
    "session_create",
    "session_set_status",
    "session_set_title",
    "session_merge_meta",
    "session_delete_by_id",
]
