"""CRUD of ``claude_code``: sessions, turns, events. A database session per function."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, select, update

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.claude_code.constants import EVENTS_PAGE_MAX, SESSION_STATUS_IDLE
from src.modules.claude_code.models import ClaudeCodeEvent, ClaudeCodeSession, ClaudeCodeTurn

SESSION_EDITABLE = frozenset(
    {"title", "cwd", "model", "permission_mode", "system_prompt_append", "mcp_servers", "inherit_mcp", "workspace"}
)


@dataclass(frozen=True)
class SessionListRow:
    session: ClaudeCodeSession
    turns: int
    total_cost_usd: float | None


# ── sessions ────────────────────────────────────────────────────────────


async def session_create(**fields: Any) -> ClaudeCodeSession:
    async with write_scope() as s:
        row = ClaudeCodeSession(status=SESSION_STATUS_IDLE, **fields)
        s.add(row)
        await s.flush()
    return row


async def session_get(session_id: int) -> ClaudeCodeSession | None:
    async with session_scope() as s:
        return await s.get(ClaudeCodeSession, session_id)


async def session_list() -> list[SessionListRow]:
    """Every session, the most recently active first, with its turn count and cost."""
    turns = (
        select(
            ClaudeCodeTurn.session_id.label("session_id"),
            func.count().label("turns"),
            func.sum(ClaudeCodeTurn.total_cost_usd).label("cost"),
        )
        .group_by(ClaudeCodeTurn.session_id)
        .subquery()
    )
    stmt = (
        select(ClaudeCodeSession, func.coalesce(turns.c.turns, 0), turns.c.cost)
        .outerjoin(turns, turns.c.session_id == ClaudeCodeSession.id)
        .order_by(ClaudeCodeSession.last_activity_at.desc(), ClaudeCodeSession.id.desc())
    )
    async with session_scope() as s:
        rows = (await s.execute(stmt)).all()
    return [SessionListRow(session=row, turns=int(count), total_cost_usd=cost) for row, count, cost in rows]


async def session_update(session_id: int, changes: dict[str, Any]) -> ClaudeCodeSession | None:
    unknown = set(changes) - SESSION_EDITABLE
    if unknown:
        raise ValueError(f"not editable: {sorted(unknown)}")
    async with write_scope() as s:
        row = await s.get(ClaudeCodeSession, session_id)
        if row is None:
            return None
        for key, value in changes.items():
            setattr(row, key, value)
        await s.flush()
    return row


async def session_set_state(session_id: int, **fields: Any) -> None:
    """The runtime's own columns: status, error, the CLI's session id, the last activity."""
    async with write_scope() as s:
        await s.execute(update(ClaudeCodeSession).where(ClaudeCodeSession.id == session_id).values(**fields))


async def session_delete(session_id: int) -> bool:
    async with write_scope() as s:
        result = await s.execute(delete(ClaudeCodeSession).where(ClaudeCodeSession.id == session_id))
    return (result.rowcount or 0) > 0


# ── turns ───────────────────────────────────────────────────────────────


async def turn_create(session_id: int, prompt: str, status: str) -> ClaudeCodeTurn:
    async with write_scope() as s:
        last = (
            await s.execute(select(func.max(ClaudeCodeTurn.number)).where(ClaudeCodeTurn.session_id == session_id))
        ).scalar_one()
        row = ClaudeCodeTurn(session_id=session_id, number=(last or 0) + 1, prompt=prompt, status=status)
        s.add(row)
        await s.flush()
    return row


async def turn_finish(turn_id: int, **fields: Any) -> None:
    async with write_scope() as s:
        await s.execute(
            update(ClaudeCodeTurn).where(ClaudeCodeTurn.id == turn_id).values(finished_at=utc_now(), **fields)
        )


async def turns_of(session_id: int) -> list[ClaudeCodeTurn]:
    stmt = select(ClaudeCodeTurn).where(ClaudeCodeTurn.session_id == session_id).order_by(ClaudeCodeTurn.number)
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


async def turns_left_running(status: str) -> list[ClaudeCodeTurn]:
    """Turns a stopped process left as running: closed at startup."""
    async with session_scope() as s:
        return list((await s.execute(select(ClaudeCodeTurn).where(ClaudeCodeTurn.status == status))).scalars().all())


# ── events ──────────────────────────────────────────────────────────────


async def event_add(
    session_id: int,
    turn_id: int | None,
    type_: str,
    payload: dict[str, Any],
    *,
    subtype: str | None = None,
    parent_tool_use_id: str | None = None,
) -> ClaudeCodeEvent:
    async with write_scope() as s:
        row = ClaudeCodeEvent(
            session_id=session_id,
            turn_id=turn_id,
            type=type_,
            subtype=subtype,
            parent_tool_use_id=parent_tool_use_id,
            payload=payload,
        )
        s.add(row)
        await s.flush()
    return row


async def events_after(session_id: int, after: int = 0, limit: int = EVENTS_PAGE_MAX) -> list[ClaudeCodeEvent]:
    stmt = (
        select(ClaudeCodeEvent)
        .where(ClaudeCodeEvent.session_id == session_id, ClaudeCodeEvent.id > after)
        .order_by(ClaudeCodeEvent.id)
        .limit(limit)
    )
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


__all__ = [
    "SESSION_EDITABLE",
    "SessionListRow",
    "event_add",
    "events_after",
    "session_create",
    "session_delete",
    "session_get",
    "session_list",
    "session_set_state",
    "session_update",
    "turn_create",
    "turn_finish",
    "turns_left_running",
    "turns_of",
]
