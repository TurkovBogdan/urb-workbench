"""HTTP API of the ``llm_providers`` module (internal zone, ``/llm-providers``).

The model registry — reading, the person's edit, deletion and the sync with the providers. The
list comes whole: models number in tens, and the screen filters by provider and name on every
keystroke.

The journal — reading the sessions with their timeline and cost, plus a dialogue turn: the message
and the model's answer in one request. The answer is synchronous — a model call lasts seconds, not
hours.

Refusals a person fixes answer 409, not a five hundred: an unfilled or switched-off access record,
a history the provider will not take. The provider's own refusal is 502 with its status code, and
the call already lies in the journal as a row with ``status=error``.

The installation's MCP servers are switched on in a chat whole: ``GET /mcp-servers`` lists them
with their tools, the codes of the switched-on ones lie in the chat's ``meta.mcp_servers`` and
change by the same ``PATCH`` as the model. A chat turn with servers switched on opens connections
to them for the time of the turn, through the source registered in ``tools/source.py``.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field, StringConstraints

from src.core.api import ApiError
from src.core.router.origin import same_origin_only
from src.core.utils.date import DatetimeUTCStr
from src.modules.core_connectors.errors import ConnectorsError, UnknownConnector
from src.modules.core_connectors.service import access_available
from src.modules.core_storage.dto import StoredFile
from src.modules.core_storage.errors import FileTooLarge
from src.modules.core_storage.services.files import file_get_many
from src.modules.core_storage_view.services.links import public_file_path
from src.modules.llm_providers.api_system_prompts import router as system_prompts_router
from src.modules.llm_providers.client import llm_client
from src.modules.llm_providers.constants import (
    CHAT_MCP_SERVERS_MAX,
    KIND_IMAGE,
    MAX_TOKENS_MAX,
    MAX_TOKENS_MIN,
    MCP_SERVER_CODE_MAX,
    MODEL_MAX,
    MODULE_NAME,
    PROMPT_CODE_MAX,
    PROVIDER_MAX,
    PROVIDER_XAI,
    SESSION_PAGE_SIZE_DEFAULT,
    SESSION_PAGE_SIZE_MAX,
    SESSION_SORT_DESC,
    SESSION_SORT_DIRECTIONS,
    SESSION_SORT_LAST_ACTIVITY,
    SESSION_SORTS,
    SESSION_TYPE_CHAT,
    SESSION_TYPES,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
    TITLE_MAX,
)
from src.modules.llm_providers.crud import block as block_crud
from src.modules.llm_providers.crud import completion as completion_crud
from src.modules.llm_providers.crud import llm_model as model_crud
from src.modules.llm_providers.crud import session as session_crud
from src.modules.llm_providers.crud.system_prompt import prompt_get_by_code, prompt_text_by_code
from src.modules.llm_providers.crud.tool_result import tool_results_by_session
from src.modules.llm_providers.errors import (
    IMAGE_MODEL_REFUSES,
    IMAGE_NOT_STORED,
    IMAGE_TOO_LARGE,
    IMAGE_TOO_MANY,
    MODEL_ENABLED_REQUIRED,
    MODEL_NOT_FOUND,
    MODEL_UNAVAILABLE,
    PROVIDER_HTTP_ERROR,
    PROVIDER_UNKNOWN,
    PROVIDER_UNREACHABLE,
    SESSION_DIRECTION_UNKNOWN,
    SESSION_MODEL_REQUIRED,
    SESSION_NOT_A_CHAT,
    SESSION_NOT_FOUND,
    SESSION_SERVERS_REQUIRED,
    SESSION_SORT_UNKNOWN,
    SESSION_TYPE_UNKNOWN,
    SYSTEM_PROMPT_MISSING,
    TURN_EMPTY,
    TURN_MODEL_NOT_CHOSEN,
    TURN_UNSUPPORTED,
    SystemPromptMissing,
)
from src.modules.llm_providers.models import (
    LlmProvidersBlock,
    LlmProvidersBlockToolResult,
    LlmProvidersCompletion,
    LlmProvidersModel,
    LlmProvidersSession,
)
from src.modules.llm_providers.providers.base import UnsupportedRequest
from src.modules.llm_providers.services import sessions
from src.modules.llm_providers.services.cost import SessionCost, session_cost
from src.modules.llm_providers.services.images import ImageLimits, ImageRefused, prepare_image
from src.modules.llm_providers.services.registry import SyncReport, sync_models
from src.modules.llm_providers.storage import release_chat_files, store_chat_image
from src.modules.llm_providers.tools.base import ToolBox
from src.modules.llm_providers.tools.source import tool_source

router = APIRouter()
router.include_router(system_prompts_router)

_BAD_GATEWAY = 502
_AUTO_TITLE_MAX = 80
# The title of an untitled chat started with a picture and no text.
_IMAGE_TITLE = "Image"
# The session key the server list is read under: listing binds nothing, and a key of its own keeps
# it out of every chat's session and out of the shared box of calls without a header.
_SERVERS_SESSION_KEY = f"{MODULE_NAME}-servers"


# ── DTO ─────────────────────────────────────────────────────────────────


class ModelRow(BaseModel):
    model_config = {"from_attributes": True}

    code: str
    enabled: bool
    provider: str
    model: str
    input_text: bool | None
    input_image: bool | None
    input_audio: bool | None
    input_video: bool | None
    output_text: bool | None
    output_image: bool | None
    output_audio: bool | None
    output_video: bool | None
    supports_chat: bool | None
    supports_function: bool | None
    supports_structured: bool | None
    supports_reasoning: bool | None
    supports_temperature: bool | None
    context_window: int | None
    price_input: float | None
    cached_price_input: float | None
    price_output: float | None
    published_at: DatetimeUTCStr | None
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr


class ModelUpdate(BaseModel):
    """The person's edit: a field sent is written, ``null`` is a deliberate «don't know»."""

    model_config = {"extra": "forbid"}

    enabled: bool | None = None
    input_text: bool | None = None
    input_image: bool | None = None
    input_audio: bool | None = None
    input_video: bool | None = None
    output_text: bool | None = None
    output_image: bool | None = None
    output_audio: bool | None = None
    output_video: bool | None = None
    supports_chat: bool | None = None
    supports_function: bool | None = None
    supports_structured: bool | None = None
    supports_reasoning: bool | None = None
    supports_temperature: bool | None = None
    context_window: int | None = Field(default=None, ge=1)
    price_input: float | None = Field(default=None, ge=0)
    cached_price_input: float | None = Field(default=None, ge=0)
    price_output: float | None = Field(default=None, ge=0)
    published_at: datetime | None = None


class SyncReportView(BaseModel):
    providers_synced: int
    models_total: int
    models_added: int
    models_updated: int
    errors: list[str]


class ProviderView(BaseModel):
    """A provider the module can call, and whether its access record is ready."""

    name: str
    access_ready: bool


class SessionRow(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    type: str
    title: str | None
    status: str
    meta: dict[str, Any]
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr


class SessionListItem(SessionRow):
    """A row of the chat table: the session and what the journal says about it — the last
    activity, the person's messages and the failed calls."""

    last_activity_at: DatetimeUTCStr
    turns: int
    failed: int


class SessionPage(BaseModel):
    items: list[SessionListItem]
    total: int


class CompletionRow(BaseModel):
    """A model call; ``turn_index`` — the turn of its blocks, for a refusal the turn an answer
    would have taken, ``null`` — the call was recorded before this column. ``system_prompt`` — the
    code of the prompt the call ran under: ``''`` — no prompt, ``null`` — not recorded."""

    model_config = {"from_attributes": True}

    id: int
    turn_index: int | None
    provider: str
    model: str
    system_prompt: str | None
    status: str
    finish_reason: str | None
    error: str | None
    error_type: str | None
    provider_response_id: str | None
    usage: dict[str, Any]
    duration_ms: int | None
    created_at: DatetimeUTCStr


class BlockRow(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    completion_id: int | None
    turn_index: int
    role: str
    kind: str
    content: dict[str, Any]
    position: int
    tool_call_id: str | None
    tool_name: str | None
    created_at: DatetimeUTCStr


class SessionCostView(BaseModel):
    total_cost: float | None
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    completions: int
    failed: int
    duration_ms: int
    per_model: dict[str, float | None]


class ToolResultRow(BaseModel):
    """A tool call's result; ``block_id`` — the ``tool_use`` block of the model turn."""

    model_config = {"from_attributes": True}

    block_id: int
    content: str
    is_error: bool
    duration_ms: int | None
    created_at: DatetimeUTCStr


class SessionDetail(BaseModel):
    session: SessionRow
    completions: list[CompletionRow]
    blocks: list[BlockRow]
    tool_results: list[ToolResultRow]
    cost: SessionCostView


# The code of an installation MCP server — the segment of ``/mcp/<code>``; whether such a server
# exists right now is the turn's business.
McpServerCode = Annotated[
    str,
    StringConstraints(min_length=1, max_length=MCP_SERVER_CODE_MAX, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$"),
]


class SessionCreate(BaseModel):
    """A chat with a model: the model and its settings are remembered in the session's ``meta`` and
    answer every turn. ``null`` in a setting is the module's default. ``system_prompt`` is a prompt
    code from the library, ``mcp_servers`` the servers switched on from the start."""

    title: str | None = Field(default=None, max_length=TITLE_MAX)
    provider: str = Field(default=PROVIDER_XAI, max_length=PROVIDER_MAX)
    model: str | None = Field(default=None, min_length=1, max_length=MODEL_MAX)
    temperature: float | None = Field(default=None, ge=TEMPERATURE_MIN, le=TEMPERATURE_MAX)
    max_tokens: int | None = Field(default=None, ge=MAX_TOKENS_MIN, le=MAX_TOKENS_MAX)
    system_prompt: str | None = Field(default=None, max_length=PROMPT_CODE_MAX)
    mcp_servers: list[McpServerCode] = Field(default_factory=list, max_length=CHAT_MCP_SERVERS_MAX)


class ChatSettingsUpdate(BaseModel):
    """Changing the chat's model, its settings, the system prompt and the MCP servers at any
    moment: only the fields sent are written, the next turn takes the new ones. ``null`` in a
    setting brings back the module's default, ``null`` in ``system_prompt`` clears the prompt; the
    model and the provider cannot be made empty — a chat that had a model is not left without one.
    ``mcp_servers`` replaces the set of switched-on servers whole; an empty list switches all off."""

    model_config = {"extra": "forbid"}

    provider: str | None = Field(default=None, min_length=1, max_length=PROVIDER_MAX)
    model: str | None = Field(default=None, min_length=1, max_length=MODEL_MAX)
    temperature: float | None = Field(default=None, ge=TEMPERATURE_MIN, le=TEMPERATURE_MAX)
    max_tokens: int | None = Field(default=None, ge=MAX_TOKENS_MIN, le=MAX_TOKENS_MAX)
    system_prompt: str | None = Field(default=None, max_length=PROMPT_CODE_MAX)
    mcp_servers: list[McpServerCode] | None = Field(default=None, max_length=CHAT_MCP_SERVERS_MAX)


class McpToolView(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class McpServerView(BaseModel):
    """An installation MCP server and its tools under the names the chat's model calls them by;
    ``error`` — the server could not be connected to."""

    code: str
    error: str | None
    tools: list[McpToolView]


class ChatLimitsView(BaseModel):
    """The limits the chat screen checks before sending, so that a refusal does not come after."""

    image_max_per_message: int
    image_upload_max_mb: int


class ChatTurnResponse(BaseModel):
    """A turn's answer — the last model call. ``iterations`` — how many times the model was called
    in the turn, ``stopped`` — why the turn stopped short of a text answer (``TURN_STOPS``)."""

    completion_id: int
    turn_index: int
    model: str
    finish_reason: str | None
    text: str
    usage: dict[str, Any]
    iterations: int = 1
    stopped: str | None = None


# ── helpers ─────────────────────────────────────────────────────────────


def _model_row(row: LlmProvidersModel) -> ModelRow:
    return ModelRow.model_validate(row)


def _cost_view(cost: SessionCost) -> SessionCostView:
    return SessionCostView(
        total_cost=cost.total_cost,
        input_tokens=cost.input_tokens,
        cached_input_tokens=cost.cached_input_tokens,
        output_tokens=cost.output_tokens,
        completions=cost.completions,
        failed=cost.failed,
        duration_ms=cost.duration_ms,
        per_model=cost.per_model,
    )


def _session_row(row: LlmProvidersSession) -> SessionRow:
    return SessionRow.model_validate(row)


def _session_list_item(row: session_crud.SessionListRow) -> SessionListItem:
    return SessionListItem(
        **SessionRow.model_validate(row.session).model_dump(),
        last_activity_at=row.last_activity_at,
        turns=row.turns,
        failed=row.failed,
    )


def _completion_row(row: LlmProvidersCompletion) -> CompletionRow:
    return CompletionRow.model_validate(row)


def _tool_result_row(row: LlmProvidersBlockToolResult) -> ToolResultRow:
    return ToolResultRow.model_validate(row)


async def _block_rows(rows: list[LlmProvidersBlock]) -> list[BlockRow]:
    """Picture blocks get the file's address: the journal holds a link to the storage, while the
    screen needs an ``<img src>``. The files are read in one query for the whole chat: an address
    goes only to a file the storage has; a code of an earlier storage or a removed file gives
    ``url: null``."""
    codes = [
        str((row.content or {}).get("storage_code"))
        for row in rows
        if row.kind == KIND_IMAGE and (row.content or {}).get("storage_code")
    ]
    stored = await file_get_many(codes)
    return [_block_row(row, stored) for row in rows]


def _block_row(row: LlmProvidersBlock, stored: dict[str, StoredFile]) -> BlockRow:
    block = BlockRow.model_validate(row)
    content = row.content or {}
    if row.kind == KIND_IMAGE and content.get("storage_code"):
        file = stored.get(str(content["storage_code"]).upper())
        block.content = {**content, "url": public_file_path(file.code) if file else None}
    return block


def _session_missing(session_id: int) -> ApiError:
    return ApiError.not_found(
        f"No session {session_id}", code=SESSION_NOT_FOUND, params={"session_id": session_id}
    )


def _require_chat(session: LlmProvidersSession) -> None:
    """Only a chat takes turns and settings here: a session of another type was written by a
    module this installation does not have."""
    if session.type != SESSION_TYPE_CHAT:
        raise ApiError.conflict(
            f"Session {session.id} is a {session.type!r}, not a chat",
            code=SESSION_NOT_A_CHAT,
            params={"session_id": session.id, "type": session.type},
        )


def _require_provider(provider: str) -> None:
    if provider not in llm_client.provider_names:
        raise ApiError.validation(
            f"Provider {provider!r} is not connected",
            fields={"provider": provider},
            code=PROVIDER_UNKNOWN,
            params={"provider": provider},
        )


def _unique(codes: Sequence[str]) -> list[str]:
    """The chat's set of servers without repeats, in the order sent."""
    return list(dict.fromkeys(codes))


def _server_codes(request: Request) -> set[str]:
    """The codes of the installation's MCP servers — of the live instances the core mounted."""
    return set(getattr(request.app.state, "mcp_servers", None) or {})


def _chat_session_key(session_id: int) -> str:
    """The MCP session a chat's tools run under: one per chat, so a workspace a chat's model binds
    stays that chat's and lives from turn to turn."""
    return f"{MODULE_NAME}-chat-{session_id}"


async def _forget_chat_session(session_id: int) -> None:
    """A deleted chat's MCP session goes with it: SQLite gives the id of a deleted newest chat to
    the next one, which would otherwise start bound to the old chat's workspace."""
    source = tool_source()
    if source is not None:
        await source.forget(_chat_session_key(session_id))


@asynccontextmanager
async def _chat_tools(
    request: Request | None, session: LlmProvidersSession, servers: Sequence[str]
) -> AsyncIterator[ToolBox | None]:
    """The turn's connections to the MCP servers switched on in the chat; ``None`` — no servers.

    Only the switched-on servers the installation has are connected: the turn needs no others.
    Without a registered source (``tools/source.py``) the chat has no tools.
    """
    source = tool_source()
    if request is None or source is None or session.type != SESSION_TYPE_CHAT or not servers:
        yield None
        return
    codes = set(servers) & _server_codes(request)
    async with source.open(sorted(codes), session_key=_chat_session_key(session.id)) as box:
        yield box


async def _require_system_prompt(code: str | None) -> None:
    if code and await prompt_get_by_code(code) is None:
        raise ApiError.conflict(
            f"System prompt {code!r} is not in the library",
            code=SYSTEM_PROMPT_MISSING,
            params={"code": code},
        )


async def _chat_system(code: str | None) -> str | None:
    """The text of the chat's system prompt, read now; ``None`` — no prompt chosen.

    A deleted prompt is a 409 before the turn: the message does not go into the journal nor the
    pictures into the storage, and the person picks another prompt instead of getting an answer
    silently without it.
    """
    if not code:
        return None
    try:
        return await prompt_text_by_code(code)
    except SystemPromptMissing as exc:
        raise ApiError.conflict(str(exc), code=exc.code, params=exc.params) from exc


def _title_from(text: str) -> str:
    """The title of an untitled chat — the start of its first message, on one line."""
    line = " ".join(text.split())
    return line if len(line) <= _AUTO_TITLE_MAX else line[: _AUTO_TITLE_MAX - 1] + "…"


def _model_missing(code: str) -> ApiError:
    return ApiError.not_found(
        f"Model {code} is not in the registry", code=MODEL_NOT_FOUND, params={"code": code}
    )


# ── providers ───────────────────────────────────────────────────────────


@router.get("/providers", response_model=list[ProviderView])
async def providers_list() -> list[ProviderView]:
    return [
        ProviderView(name=name, access_ready=await access_available(name))
        for name in llm_client.provider_names
    ]


# ── models ──────────────────────────────────────────────────────────────


@router.get("/models", response_model=list[ModelRow])
async def models_list(
    provider: str | None = Query(default=None, max_length=PROVIDER_MAX),
    enabled: bool | None = None,
    query: str | None = Query(default=None, max_length=MODEL_MAX),
) -> list[ModelRow]:
    rows = await model_crud.model_list(provider=provider, enabled=enabled, query=query)
    return [_model_row(row) for row in rows]


@router.post("/models/sync", response_model=SyncReportView)
async def models_sync() -> SyncReportView:
    report: SyncReport = await sync_models()
    return SyncReportView(
        providers_synced=report.providers_synced,
        models_total=report.models_total,
        models_added=report.models_added,
        models_updated=report.models_updated,
        errors=report.errors,
    )


@router.get("/models/{code:path}", response_model=ModelRow)
async def models_get(code: str) -> ModelRow:
    row = await model_crud.model_get(code)
    if row is None:
        raise _model_missing(code)
    return _model_row(row)


@router.patch("/models/{code:path}", response_model=ModelRow)
async def models_update(code: str, body: ModelUpdate) -> ModelRow:
    fields = body.model_dump(exclude_unset=True)
    if "enabled" in fields and fields["enabled"] is None:
        raise ApiError.validation(
            "Being switched on is never unknown",
            fields={"enabled": "null"},
            code=MODEL_ENABLED_REQUIRED,
        )
    row = await model_crud.model_update(code, fields)
    if row is None:
        raise _model_missing(code)
    return _model_row(row)


@router.delete("/models/{code:path}", status_code=204)
async def models_delete(code: str) -> None:
    if not await model_crud.model_delete_by_code(code):
        raise _model_missing(code)


# ── MCP servers ─────────────────────────────────────────────────────────


@router.get("/mcp-servers", response_model=list[McpServerView])
async def mcp_servers_list(request: Request) -> list[McpServerView]:
    """The installation's MCP servers — what can be switched on in a chat — with their tools.

    The list is read from the servers on every request: a server added or changed is seen at once.
    A server that cannot be connected to comes with ``error`` and no tools. Without a registered
    source the list is empty.
    """
    source = tool_source()
    if source is None:
        return []
    async with source.open(sorted(_server_codes(request)), session_key=_SERVERS_SESSION_KEY) as box:
        return [
            McpServerView(
                code=server.code,
                error=server.error,
                tools=[
                    McpToolView(name=tool.name, description=tool.description, input_schema=tool.input_schema)
                    for tool in server.tools
                ],
            )
            for server in box.servers
        ]


# ── sessions ────────────────────────────────────────────────────────────


@router.get("/sessions", response_model=SessionPage)
async def sessions_list(
    type: str | None = Query(default=None),  # noqa: A002 — the address parameter's name
    q: str | None = Query(default=None, max_length=TITLE_MAX),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=SESSION_PAGE_SIZE_DEFAULT, ge=1, le=SESSION_PAGE_SIZE_MAX),
    sort_by: str = SESSION_SORT_LAST_ACTIVITY,
    sort_dir: str = SESSION_SORT_DESC,
) -> SessionPage:
    """The chat table: a page, a filter by type and a search by title, the order on the backend."""
    if type is not None and type not in SESSION_TYPES:
        raise ApiError.validation(
            f"Unknown chat type {type!r}",
            fields={"type": type},
            code=SESSION_TYPE_UNKNOWN,
            params={"type": type},
        )
    if sort_by not in SESSION_SORTS:
        raise ApiError.validation(
            f"Unknown order {sort_by!r}",
            fields={"sort_by": sort_by},
            code=SESSION_SORT_UNKNOWN,
            params={"sort": sort_by},
        )
    if sort_dir not in SESSION_SORT_DIRECTIONS:
        raise ApiError.validation(
            f"Unknown direction {sort_dir!r}",
            fields={"sort_dir": sort_dir},
            code=SESSION_DIRECTION_UNKNOWN,
            params={"direction": sort_dir},
        )
    rows, total = await session_crud.session_page(
        type_=type,
        query=q,
        sort=sort_by,
        direction=sort_dir,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return SessionPage(items=[_session_list_item(row) for row in rows], total=total)


@router.post("/sessions", response_model=SessionRow, status_code=201)
async def sessions_create(body: SessionCreate) -> SessionRow:
    if body.model is not None:
        await _require_enabled_model(body.provider, body.model)
    await _require_system_prompt(body.system_prompt)
    return _session_row(
        await sessions.chat_open(
            body.title,
            provider=body.provider,
            model=body.model,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            system_prompt=body.system_prompt,
            mcp_servers=_unique(body.mcp_servers),
        )
    )


@router.patch("/sessions/{session_id}", response_model=SessionRow)
async def sessions_update(session_id: int, body: ChatSettingsUpdate) -> SessionRow:
    """The chat's model, its settings, the system prompt and the MCP servers — at any moment; the
    next turn answers with them already, and a tool of a server switched off mid-turn does not run
    in this turn either. A turn reads the prompt before the loop, so a running turn finishes with
    the previous one."""
    session = await session_crud.session_get(session_id)
    if session is None:
        raise _session_missing(session_id)
    _require_chat(session)
    changes = body.model_dump(exclude_unset=True)
    for field in ("provider", "model"):
        if field in changes and changes[field] is None:
            raise ApiError.validation(
                "A chat always has a model: it cannot be made empty",
                fields={field: "null"},
                code=SESSION_MODEL_REQUIRED,
            )
    if "mcp_servers" in changes:
        if changes["mcp_servers"] is None:
            raise ApiError.validation(
                "To switch every server off, send an empty list",
                fields={"mcp_servers": "null"},
                code=SESSION_SERVERS_REQUIRED,
            )
        changes["mcp_servers"] = _unique(changes["mcp_servers"])
    if "system_prompt" in changes:
        changes["system_prompt"] = changes["system_prompt"] or None
        await _require_system_prompt(changes["system_prompt"])
    if "provider" in changes or "model" in changes:
        current = sessions.chat_settings(session)
        provider = changes.get("provider") or current.provider or PROVIDER_XAI
        model = changes.get("model") or current.model
        if model is None:
            raise ApiError.validation(
                "The model is not named", fields={"model": ""}, code=SESSION_MODEL_REQUIRED
            )
        await _require_enabled_model(provider, model)
        changes.update(provider=provider, model=model)
    row = await session_crud.session_merge_meta(session_id, changes)
    if row is None:
        raise _session_missing(session_id)
    return _session_row(row)


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def sessions_get(session_id: int) -> SessionDetail:
    row = await session_crud.session_get(session_id)
    if row is None:
        raise _session_missing(session_id)
    return SessionDetail(
        session=_session_row(row),
        completions=[
            _completion_row(c) for c in await completion_crud.completion_list_by_session(session_id)
        ],
        blocks=await _block_rows(await block_crud.block_list_by_session(session_id)),
        tool_results=[
            _tool_result_row(row) for row in (await tool_results_by_session(session_id)).values()
        ],
        cost=_cost_view(await session_cost(session_id)),
    )


@router.delete("/sessions/{session_id}", status_code=204)
async def sessions_delete(session_id: int) -> None:
    deleted = await session_crud.session_delete_by_id(session_id)
    # Released on a 404 too: a process that died between the deletion and the release left the
    # places held by a chat that is gone, and deleting it again is how they are let go.
    await release_chat_files(session_id)
    await _forget_chat_session(session_id)
    if not deleted:
        raise _session_missing(session_id)


@router.get("/chats/limits", response_model=ChatLimitsView)
async def chats_limits() -> ChatLimitsView:
    limits = llm_client.image_limits
    return ChatLimitsView(
        image_max_per_message=limits.max_per_message,
        image_upload_max_mb=limits.upload_max_mb,
    )


async def _checked_images(
    uploads: list[UploadFile], *, limits: ImageLimits, model: str, accepts_images: bool
) -> list[tuple[bytes, str]]:
    """Every picture check of the turn — before a single one reaches the storage.

    Each picture goes through the same preparation as before sending: one that does not fit the
    limits is better refused now than written into the journal as a message the model never sees.
    """
    if not uploads:
        return []
    if len(uploads) > limits.max_per_message:
        raise ApiError.validation(
            f"No more than {limits.max_per_message} pictures in one message",
            fields={"images": str(len(uploads))},
            code=IMAGE_TOO_MANY,
            params={"max": limits.max_per_message},
        )
    if not accepts_images:
        raise ApiError.conflict(
            f"Model {model} takes no pictures", code=IMAGE_MODEL_REFUSES, params={"model": model}
        )
    checked: list[tuple[bytes, str]] = []
    for upload in uploads:
        name = upload.filename or "image"
        data = await upload.read()
        if len(data) > limits.upload_max_bytes:
            raise ApiError.validation(
                f"{name}: heavier than {limits.upload_max_mb} MB",
                fields={"images": name},
                code=IMAGE_TOO_LARGE,
                params={"name": name, "max_mb": limits.upload_max_mb},
            )
        try:
            await asyncio.to_thread(prepare_image, data, limits)
        except ImageRefused as exc:
            raise ApiError.conflict(
                f"{name}: {exc}", code=exc.code, params={"name": name, **exc.params}
            ) from exc
        checked.append((data, name))
    return checked


# A multipart body is what a simple cross-site request can carry: without the guard a page of
# another site open in the browser could spend the provider key on turns.
@router.post(
    "/sessions/{session_id}/turns",
    response_model=ChatTurnResponse,
    dependencies=[Depends(same_origin_only)],
)
async def sessions_turn(
    session_id: int,
    request: Request,
    text: str = Form(default=""),
    model: str | None = Form(default=None, min_length=1, max_length=MODEL_MAX),
    provider: str | None = Form(default=None, max_length=PROVIDER_MAX),
    system: str | None = Form(default=None),
    images: list[UploadFile] = File(default=[]),
) -> ChatTurnResponse:
    """A dialogue turn: the message (text and/or pictures) and the model's answer. The body is
    multipart: so the pictures travel with the text in one request, and there is never a file
    uploaded but not sent. A model and provider not named here are the session's. The system text
    is the chat's prompt from the library, read now; the turn's ``system`` replaces it. With tools
    switched on the answer is the loop's last model call."""
    session = await session_crud.session_get(session_id)
    if session is None:
        raise _session_missing(session_id)
    _require_chat(session)
    code: str | None = None
    if system is None:
        code = sessions.chat_settings(session).system_prompt or ""
        system = await _chat_system(code)
    result = await _take_turn(
        session,
        text=text,
        images=images,
        model=model,
        provider=provider,
        system=system,
        system_prompt=code,
        request=request,
    )
    response = result.response
    return ChatTurnResponse(
        completion_id=result.completion_id,
        turn_index=result.turn_index,
        model=response.model,
        finish_reason=response.finish_reason,
        text=response.text,
        usage=response.usage.as_jsonb(),
        iterations=result.iterations,
        stopped=result.stopped,
    )


def _access_refused(exc: ConnectorsError) -> ApiError:
    """The access record's refusal keeps the code of ``core_connectors``: its dictionary words it."""
    params = {"connector": exc.service} if isinstance(exc, UnknownConnector) else None
    return ApiError.conflict(str(exc), code=exc.code or None, params=params)


async def _take_turn(
    session: LlmProvidersSession,
    *,
    text: str,
    images: list[UploadFile],
    model: str | None,
    provider: str | None,
    system: str | None,
    system_prompt: str | None = None,
    request: Request | None = None,
) -> sessions.TurnResult:
    """The turn: the checks, the pictures into the storage, the call, translating the refusals.

    The model and the settings are the ones the chat has now; a model the turn names wins over the
    chat's. ``system_prompt`` is the code of the prompt the turn runs under, for the call journal
    (``''`` — no prompt). ``request`` gives the turn the installation's tool servers; a turn
    without it has no tools."""
    session_id = session.id
    text = text.strip()
    if not text and not images:
        raise ApiError.validation(
            "An empty message: neither text nor pictures", fields={"text": ""}, code=TURN_EMPTY
        )
    settings = sessions.chat_settings(session)
    model = model or settings.model
    if model is None:
        raise ApiError.conflict(
            "The chat was opened without a model, and the turn named none",
            code=TURN_MODEL_NOT_CHOSEN,
        )
    provider = provider or settings.provider or PROVIDER_XAI
    _require_provider(provider)
    record = await model_crud.model_get(model_crud.model_code(provider, model))
    accepts_images = record is None or record.input_image is not False
    checked = await _checked_images(
        images, limits=llm_client.image_limits, model=model, accepts_images=accepts_images
    )
    stored: list[dict[str, Any]] = []
    for data, name in checked:
        try:
            stored.append(await store_chat_image(data, session_id=session_id, filename=name))
        except (ImageRefused, FileTooLarge) as exc:
            raise ApiError.conflict(
                f"{name}: the storage did not take it ({exc})",
                code=IMAGE_NOT_STORED,
                params={"name": name},
            ) from exc
    if not session.title:
        await session_crud.session_set_title(session_id, _title_from(text or _IMAGE_TITLE))
    try:
        async with _chat_tools(request, session, settings.mcp_servers) as tools:
            return await sessions.chat_turn(
                session_id,
                text,
                model=model,
                provider=provider,
                system=system,
                system_prompt=system_prompt,
                images=stored,
                temperature=settings.temperature,
                max_tokens=settings.max_tokens,
                accepts_images=accepts_images,
                tools=tools,
            )
    except UnsupportedRequest as exc:
        raise ApiError.conflict(str(exc), code=TURN_UNSUPPORTED, params={"detail": str(exc)}) from exc
    except ConnectorsError as exc:
        raise _access_refused(exc) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        body = exc.response.text[:500]
        raise ApiError(
            _BAD_GATEWAY,
            f"The provider answered HTTP {status}: {body}",
            code=PROVIDER_HTTP_ERROR,
            params={"status": status, "body": body},
        ) from exc
    except httpx.HTTPError as exc:
        error = type(exc).__name__
        raise ApiError(
            _BAD_GATEWAY,
            f"The provider is unreachable: {error}",
            code=PROVIDER_UNREACHABLE,
            params={"error": error},
        ) from exc


async def _require_enabled_model(provider: str, model: str) -> None:
    _require_provider(provider)
    code = model_crud.model_code(provider, model)
    record = await model_crud.model_get(code)
    if record is None or not record.enabled:
        raise ApiError.conflict(
            f"Model {code} is not among the enabled ones in the registry",
            code=MODEL_UNAVAILABLE,
            params={"code": code},
        )


__all__ = ["router"]
