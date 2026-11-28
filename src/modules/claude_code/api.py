"""HTTP of ``claude_code`` (internal zone, ``/claude-code``).

A message answers 202 at once: the turn runs in the background, and the page reads its events after
the last ``id`` it holds (``GET /sessions/{id}/events``) while the session is busy. An interrupt and
the answer to a permission question go to the process at once, past the message queue: otherwise an
approval would wait for itself.
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from src.core.api import ApiError
from src.core.router.origin import same_origin_only
from src.core.utils.date import DatetimeUTCStr
from src.modules.claude_code import crud
from src.modules.claude_code.constants import (
    CWD_MAX,
    EVENTS_PAGE_MAX,
    MODEL_MAX,
    PERMISSION_MODES,
    PROMPT_MAX,
    SYSTEM_PROMPT_APPEND_MAX,
    TITLE_MAX,
    WORKSPACE_MAX,
)
from src.modules.claude_code.errors import (
    CWD_INVALID,
    LIVE_LIMIT,
    PERMISSION_MODE_UNKNOWN,
    PERMISSION_NOT_PENDING,
    SERVER_UNKNOWN,
    SESSION_BUSY,
    SESSION_NOT_FOUND,
    TURN_EMPTY,
    TURN_NOT_RUNNING,
)
from src.modules.claude_code.models import ClaudeCodeEvent, ClaudeCodeSession, ClaudeCodeTurn
from src.modules.claude_code.runtime import (
    LiveLimit,
    PermissionNotPending,
    SessionBusy,
    TurnNotRunning,
    runtime,
)

router = APIRouter()

_VERSION_TIMEOUT_S = 10


# ── DTO ─────────────────────────────────────────────────────────────────


class SessionView(BaseModel):
    id: int
    title: str
    cwd: str
    model: str | None
    permission_mode: str
    system_prompt_append: str
    mcp_servers: list[str]
    inherit_mcp: bool
    workspace: str | None
    cli_session_id: str | None
    status: str
    error: str | None
    live: bool
    running: bool
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr
    last_activity_at: DatetimeUTCStr


class SessionListItem(SessionView):
    turns: int
    total_cost_usd: float | None


class TurnView(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    number: int
    prompt: str
    status: str
    result_subtype: str | None
    stop_reason: str | None
    is_error: bool
    error: str | None
    num_turns: int | None
    duration_ms: int | None
    duration_api_ms: int | None
    total_cost_usd: float | None
    usage: dict[str, Any] | None
    started_at: DatetimeUTCStr
    finished_at: DatetimeUTCStr | None


class EventView(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    turn_id: int | None
    type: str
    subtype: str | None
    parent_tool_use_id: str | None
    payload: dict[str, Any]
    created_at: DatetimeUTCStr


class PendingView(BaseModel):
    request_id: str
    tool_name: str
    input: dict[str, Any]
    title: str | None


class SessionDetail(BaseModel):
    session: SessionView
    turns: list[TurnView]
    events: list[EventView]
    pending: list[PendingView]


class EventsPage(BaseModel):
    session: SessionView
    turns: list[TurnView]
    events: list[EventView]
    pending: list[PendingView]


class SessionCreate(BaseModel):
    model_config = {"extra": "forbid"}

    title: str = Field(default="", max_length=TITLE_MAX)
    cwd: str = Field(min_length=1, max_length=CWD_MAX)
    model: str | None = Field(default=None, max_length=MODEL_MAX)
    permission_mode: str | None = None
    system_prompt_append: str = Field(default="", max_length=SYSTEM_PROMPT_APPEND_MAX)
    mcp_servers: list[str] = Field(default_factory=list)
    inherit_mcp: bool = False
    workspace: str | None = Field(default=None, max_length=WORKSPACE_MAX)


class SessionPatch(BaseModel):
    """A field sent is written; a field not sent is left alone."""

    model_config = {"extra": "forbid"}

    title: str | None = Field(default=None, max_length=TITLE_MAX)
    cwd: str | None = Field(default=None, min_length=1, max_length=CWD_MAX)
    model: str | None = Field(default=None, max_length=MODEL_MAX)
    permission_mode: str | None = None
    system_prompt_append: str | None = Field(default=None, max_length=SYSTEM_PROMPT_APPEND_MAX)
    mcp_servers: list[str] | None = None
    inherit_mcp: bool | None = None
    workspace: str | None = Field(default=None, max_length=WORKSPACE_MAX)


class TurnCreate(BaseModel):
    model_config = {"extra": "forbid"}

    text: str = Field(max_length=PROMPT_MAX)


class PermissionAnswer(BaseModel):
    model_config = {"extra": "forbid"}

    allow: bool


class OptionsView(BaseModel):
    """What the new session form offers: the installation's MCP servers and the defaults."""

    servers: list[str]
    permission_modes: list[str]
    default_model: str
    default_permission_mode: str


class CliView(BaseModel):
    path: str | None
    version: str | None
    error: str | None


# ── helpers ─────────────────────────────────────────────────────────────


def _session_view(row: ClaudeCodeSession) -> SessionView:
    return SessionView(
        id=row.id,
        title=row.title,
        cwd=row.cwd,
        model=row.model,
        permission_mode=row.permission_mode,
        system_prompt_append=row.system_prompt_append,
        mcp_servers=list(row.mcp_servers or []),
        inherit_mcp=row.inherit_mcp,
        workspace=row.workspace,
        cli_session_id=row.cli_session_id,
        status=row.status,
        error=row.error,
        live=runtime.is_live(row.id),
        running=runtime.is_running(row.id),
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_activity_at=row.last_activity_at,
    )


def _pending(session_id: int) -> list[PendingView]:
    return [PendingView(**item) for item in runtime.pending(session_id)]


def _events(rows: list[ClaudeCodeEvent]) -> list[EventView]:
    return [EventView.model_validate(row) for row in rows]


def _turns(rows: list[ClaudeCodeTurn]) -> list[TurnView]:
    return [TurnView.model_validate(row) for row in rows]


async def _session(session_id: int) -> ClaudeCodeSession:
    row = await crud.session_get(session_id)
    if row is None:
        raise ApiError.not_found(f"No session {session_id}", code=SESSION_NOT_FOUND, params={"id": session_id})
    return row


def _busy(session_id: int) -> ApiError:
    return ApiError.conflict(f"Session {session_id} is running a turn", code=SESSION_BUSY, params={"id": session_id})


def _checked_cwd(raw: str) -> str:
    path = Path(raw.strip()).expanduser()
    if not path.is_absolute() or not path.is_dir():
        raise ApiError.validation(
            f"Not an existing directory: {raw!r}", fields={"cwd": raw}, code=CWD_INVALID, params={"cwd": raw}
        )
    return str(path.resolve())


def _checked_mode(mode: str) -> str:
    if mode not in PERMISSION_MODES:
        raise ApiError.validation(
            f"Unknown permission mode {mode!r}",
            fields={"permission_mode": mode},
            code=PERMISSION_MODE_UNKNOWN,
            params={"mode": mode},
        )
    return mode


def _checked_servers(codes: list[str]) -> list[str]:
    known = runtime.server_codes()
    unique = list(dict.fromkeys(codes))
    for code in unique:
        if code not in known:
            raise ApiError.validation(
                f"No MCP server {code!r} in this installation",
                fields={"mcp_servers": code},
                code=SERVER_UNKNOWN,
                params={"code": code},
            )
    return unique


def _blank_to_none(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


# ── routes ──────────────────────────────────────────────────────────────


@router.get("/options", response_model=OptionsView)
async def options() -> OptionsView:
    return OptionsView(
        servers=sorted(runtime.server_codes()),
        permission_modes=list(PERMISSION_MODES),
        default_model=runtime.default_model,
        default_permission_mode=runtime.default_permission_mode,
    )


@router.get("/cli", response_model=CliView)
async def cli() -> CliView:
    path = runtime.cli_path()
    if path is None:
        return CliView(path=None, version=None, error="claude is not found")
    try:
        process = await asyncio.create_subprocess_exec(
            path, "--version", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, err = await asyncio.wait_for(process.communicate(), _VERSION_TIMEOUT_S)
    except (OSError, TimeoutError) as exc:
        return CliView(path=path, version=None, error=f"{type(exc).__name__}: {exc}")
    if process.returncode != 0:
        return CliView(path=path, version=None, error=err.decode(errors="replace").strip()[:500])
    return CliView(path=path, version=out.decode(errors="replace").strip(), error=None)


@router.get("/sessions", response_model=list[SessionListItem])
async def sessions_list() -> list[SessionListItem]:
    return [
        SessionListItem(**_session_view(row.session).model_dump(), turns=row.turns, total_cost_usd=row.total_cost_usd)
        for row in await crud.session_list()
    ]


@router.post("/sessions", response_model=SessionView, status_code=201)
async def sessions_create(body: SessionCreate) -> SessionView:
    row = await crud.session_create(
        title=body.title.strip(),
        cwd=_checked_cwd(body.cwd),
        model=_blank_to_none(body.model) or _blank_to_none(runtime.default_model),
        permission_mode=_checked_mode(body.permission_mode or runtime.default_permission_mode),
        system_prompt_append=body.system_prompt_append,
        mcp_servers=_checked_servers(body.mcp_servers),
        inherit_mcp=body.inherit_mcp,
        workspace=_blank_to_none(body.workspace),
        mcp_key=uuid.uuid4().hex,
    )
    return _session_view(row)


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def sessions_get(session_id: int) -> SessionDetail:
    row = await _session(session_id)
    return SessionDetail(
        session=_session_view(row),
        turns=_turns(await crud.turns_of(session_id)),
        events=_events(await crud.events_after(session_id)),
        pending=_pending(session_id),
    )


@router.get("/sessions/{session_id}/events", response_model=EventsPage)
async def sessions_events(
    session_id: int, after: int = Query(default=0, ge=0), limit: int = Query(default=EVENTS_PAGE_MAX, ge=1, le=EVENTS_PAGE_MAX)
) -> EventsPage:
    row = await _session(session_id)
    return EventsPage(
        session=_session_view(row),
        turns=_turns(await crud.turns_of(session_id)),
        events=_events(await crud.events_after(session_id, after, limit)),
        pending=_pending(session_id),
    )


@router.patch("/sessions/{session_id}", response_model=SessionView)
async def sessions_update(session_id: int, body: SessionPatch) -> SessionView:
    """Settings change the next process: a live one is stopped, the next message resumes the
    conversation in a new process with the new settings."""
    await _session(session_id)
    if runtime.is_running(session_id):
        raise _busy(session_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("title") is not None:
        changes["title"] = changes["title"].strip()
    if "cwd" in changes:
        changes["cwd"] = _checked_cwd(changes["cwd"] or "")
    if "permission_mode" in changes:
        changes["permission_mode"] = _checked_mode(changes["permission_mode"] or "")
    if "mcp_servers" in changes:
        changes["mcp_servers"] = _checked_servers(changes["mcp_servers"] or [])
    for key in ("model", "workspace"):
        if key in changes:
            changes[key] = _blank_to_none(changes[key])
    for key in ("system_prompt_append", "title", "inherit_mcp"):
        if key in changes and changes[key] is None:
            changes.pop(key)
    row = await crud.session_update(session_id, changes)
    if row is None:
        raise ApiError.not_found(f"No session {session_id}", code=SESSION_NOT_FOUND, params={"id": session_id})
    await runtime.stop(session_id)
    return _session_view(row)


@router.delete("/sessions/{session_id}", status_code=204)
async def sessions_delete(session_id: int) -> None:
    await runtime.stop(session_id)
    if not await crud.session_delete(session_id):
        raise ApiError.not_found(f"No session {session_id}", code=SESSION_NOT_FOUND, params={"id": session_id})


# A message is a simple cross-site request: without the guard a page of another site open in the
# browser could spend the person's subscription on turns.
@router.post(
    "/sessions/{session_id}/turns",
    response_model=TurnView,
    status_code=202,
    dependencies=[Depends(same_origin_only)],
)
async def sessions_turn(session_id: int, body: TurnCreate) -> TurnView:
    text = body.text.strip()
    if not text:
        raise ApiError.validation("The message is empty", fields={"text": ""}, code=TURN_EMPTY)
    row = await _session(session_id)
    try:
        turn = await runtime.start_turn(row, text)
    except SessionBusy as exc:
        raise _busy(session_id) from exc
    except LiveLimit as exc:
        raise ApiError.conflict(str(exc), code=LIVE_LIMIT) from exc
    return TurnView.model_validate(turn)


@router.post("/sessions/{session_id}/interrupt", status_code=204)
async def sessions_interrupt(session_id: int) -> None:
    await _session(session_id)
    try:
        await runtime.interrupt(session_id)
    except TurnNotRunning as exc:
        raise ApiError.conflict(str(exc), code=TURN_NOT_RUNNING, params={"id": session_id}) from exc


@router.post("/sessions/{session_id}/permissions/{request_id}", status_code=204)
async def sessions_permission(session_id: int, request_id: str, body: PermissionAnswer) -> None:
    await _session(session_id)
    try:
        runtime.answer(session_id, request_id, body.allow)
    except PermissionNotPending as exc:
        raise ApiError.conflict(str(exc), code=PERMISSION_NOT_PENDING, params={"request_id": request_id}) from exc


@router.post("/sessions/{session_id}/stop", status_code=204)
async def sessions_stop(session_id: int) -> None:
    """Stop the session's process; a running turn ends with it. The next message starts a new one."""
    await _session(session_id)
    await runtime.stop(session_id)


__all__ = ["router"]
