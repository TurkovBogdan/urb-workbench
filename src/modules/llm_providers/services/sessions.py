"""A dialogue over the journal: open a session, take a turn, assemble the history for replay.

A turn is the person's message into the journal, then a model call with the session's whole
history. The history is assembled from the blocks, not held in memory: the journal is the state of
the dialogue, and after a process restart the conversation goes on from the same place.

A model turn with tool calls is replayed together with their results (``crud/tool_result.py``):
it is followed by a message of ``tool_result`` blocks in the order of the calls. A call without a
recorded result — the turn broke off between the call and the record — is replayed with an error
result: otherwise one broken attempt would close the chat for good.

A picture in the journal is a link to a storage file; the base64 is assembled from the original on
every turn by the module's current limits (``services/images.py``).

The chat's model, its settings, the system prompt (a code from the library) and the switched-on MCP
servers lie in the session's ``meta`` and change at any moment: every turn takes the ones set now.
A turn reads the model, the settings and the prompt once, before the loop, and the servers before
every model call.

A chat turn with servers switched on is a loop: a model call, its tool calls one by one
(``services/tool_calls.py``), a model call again with their results — until the model answers with
text or uses up ``agent_max_iterations`` calls per message. A turn without servers is the same
loop of one call.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import Any

from src.modules.core_storage.errors import FileNotFound
from src.modules.core_storage.services.files import file_get, file_path
from src.modules.llm_providers.client import CompleteResult, llm_client
from src.modules.llm_providers.constants import (
    FINISH_TOOL_USE,
    KIND_IMAGE,
    KIND_REASONING,
    KIND_TEXT,
    KIND_TOOL_USE,
    PROVIDER_XAI,
    ROLE_SYSTEM,
    ROLE_USER,
    SESSION_TYPE_CHAT,
    TURN_STOPPED_LIMIT,
)
from src.modules.llm_providers.crud.block import block_append_user_turn, block_list_by_session
from src.modules.llm_providers.crud.session import session_create, session_get
from src.modules.llm_providers.crud.tool_result import tool_results_by_session
from src.modules.llm_providers.models import (
    LlmProvidersBlock,
    LlmProvidersBlockToolResult,
    LlmProvidersSession,
)
from src.modules.llm_providers.providers.base import (
    CONTENT_TOOL_RESULT,
    ContentBlock,
    LlmRequest,
    Message,
    OutputSchema,
    UnsupportedRequest,
)
from src.modules.llm_providers.services.images import ImageLimits, ImageRefused, prepare_image
from src.modules.llm_providers.services.tool_calls import (
    calls_of,
    log_unavailable,
    offered,
    run_calls,
    turn_system,
)
from src.modules.llm_providers.tools.base import ToolBox


@dataclass(frozen=True)
class ChatSettings:
    """The chat's model, its settings, the system prompt and the MCP servers from ``meta``.
    ``None`` in a setting is the module's default; ``None`` in the model — the chat was opened
    without a model, and the turn names it. ``system_prompt`` is a prompt code from the library,
    ``None`` — no prompt. ``mcp_servers`` are the codes of the switched-on installation servers:
    the model is offered all their tools."""

    provider: str | None = None
    model: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    system_prompt: str | None = None
    mcp_servers: tuple[str, ...] = ()


def chat_settings(session: LlmProvidersSession) -> ChatSettings:
    meta = session.meta or {}
    return ChatSettings(
        provider=meta.get("provider"),
        model=meta.get("model"),
        temperature=meta.get("temperature"),
        max_tokens=meta.get("max_tokens"),
        system_prompt=meta.get("system_prompt") or None,
        mcp_servers=tuple(meta.get("mcp_servers") or ()),
    )


async def chat_open(
    title: str | None = None,
    *,
    provider: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    system_prompt: str | None = None,
    mcp_servers: Sequence[str] = (),
) -> LlmProvidersSession:
    """A new chat. A named model is remembered in ``meta`` and answers when a turn does not name
    one; the settings go next to it only when a model is named. The prompt and the servers — only
    when chosen."""
    meta: dict[str, Any] = (
        {"provider": provider, "model": model, "temperature": temperature, "max_tokens": max_tokens}
        if model
        else {}
    )
    if system_prompt:
        meta["system_prompt"] = system_prompt
    if mcp_servers:
        meta["mcp_servers"] = list(mcp_servers)
    return await session_create(type_=SESSION_TYPE_CHAT, title=title, meta=meta)


def session_model(session: LlmProvidersSession) -> tuple[str | None, str | None]:
    """``(provider, model)`` the chat was opened with; ``None`` — opened without a model."""
    settings = chat_settings(session)
    return settings.provider, settings.model


def _message_block(
    block: LlmProvidersBlock, images: Mapping[int, ContentBlock]
) -> ContentBlock:
    content = block.content or {}
    if block.kind == KIND_TEXT:
        return ContentBlock(type=KIND_TEXT, text=content.get("text") or "")
    if block.kind == KIND_REASONING:
        return ContentBlock(
            type=KIND_REASONING,
            thinking=content.get("thinking") or "",
            signature=content.get("signature") or "",
        )
    if block.kind == KIND_IMAGE:
        try:
            return images[block.id]
        except KeyError:
            raise ValueError(f"block {block.id}: the picture is not prepared for sending") from None
    if block.kind == KIND_TOOL_USE:
        return ContentBlock(
            type=KIND_TOOL_USE,
            tool_call_id=block.tool_call_id or content.get("id") or "",
            tool_name=block.tool_name or content.get("name") or "",
            tool_input=dict(content.get("input") or {}),
        )
    raise UnsupportedRequest(f"block {block.id}: kind {block.kind!r} is not replayed")


_RESULT_MISSING = "The result of this call was not recorded: the turn broke off before the tool answered."


def _tool_results_message(
    calls: list[LlmProvidersBlock], results: Mapping[int, LlmProvidersBlockToolResult]
) -> Message:
    """The answer to a model turn's calls — a message of ``tool_result`` blocks in call order."""
    blocks: list[ContentBlock] = []
    for call in calls:
        result = results.get(call.id)
        blocks.append(
            ContentBlock(
                type=CONTENT_TOOL_RESULT,
                tool_call_id=call.tool_call_id or (call.content or {}).get("id") or "",
                text=result.content if result is not None else _RESULT_MISSING,
                tool_result_is_error=result.is_error if result is not None else True,
            )
        )
    return Message(role=ROLE_USER, blocks=blocks)


async def _file_bytes(code: str) -> bytes:
    """The bytes of a storage file; no row, a malformed code or bytes gone from the disk — one
    ``FileNotFound``."""
    stored = await file_get(code)
    try:
        return await asyncio.to_thread(file_path(stored).read_bytes)
    except FileNotFoundError:
        raise FileNotFound(stored.code) from None


async def _prepared_image(block: LlmProvidersBlock, limits: ImageLimits) -> ContentBlock:
    """A picture from the journal → what goes to the model.

    A file gone from the storage, or a picture the new limits no longer let through, does not close
    the chat for good — a turn replays the whole history every time, and one such picture would
    end the conversation. Instead the model gets a line saying a picture was there.
    """
    code = (block.content or {}).get("storage_code") or ""
    try:
        data = await _file_bytes(code)
        prepared = await asyncio.to_thread(prepare_image, data, limits)
    except (FileNotFound, ImageRefused) as exc:
        reason = "the file is gone from the storage" if isinstance(exc, FileNotFound) else str(exc)
        return ContentBlock(type=KIND_TEXT, text=f"[picture {code} unavailable: {reason}]")
    return ContentBlock(
        type=KIND_IMAGE,
        media_type=prepared.media_type,
        data=base64.b64encode(prepared.data).decode("ascii"),
    )


def _image_not_accepted(block: LlmProvidersBlock) -> ContentBlock:
    code = (block.content or {}).get("storage_code") or ""
    return ContentBlock(
        type=KIND_TEXT, text=f"[picture {code} not sent: the model takes no pictures]"
    )


async def prepare_history_images(
    blocks: list[LlmProvidersBlock], limits: ImageLimits, *, accepts_images: bool = True
) -> dict[int, ContentBlock]:
    """Every picture of the history, prepared for sending, by block id.

    A model without pictures (it was changed mid-chat) gets the earlier turns' pictures as a line
    saying a picture was there: otherwise its very first turn would refuse on someone else's
    picture, and the files are not read at all then.
    """
    return {
        block.id: (
            await _prepared_image(block, limits) if accepts_images else _image_not_accepted(block)
        )
        for block in blocks
        if block.kind == KIND_IMAGE
    }


def history_messages(
    blocks: list[LlmProvidersBlock],
    images: Mapping[int, ContentBlock] | None = None,
    results: Mapping[int, LlmProvidersBlockToolResult] | None = None,
) -> tuple[str | None, list[Message]]:
    """Journal blocks → ``(system, messages)``: one turn — one message, and after a model turn with
    tool calls — a message with their results.

    ``images`` are the prepared pictures by block id (``prepare_history_images``), ``results`` the
    call results by the id of the ``tool_use`` block (``tool_results_by_session``): the assembly
    itself stays a pure function, while reading the database, the files and recompressing live
    outside.
    """
    prepared = images or {}
    answered = results or {}
    system: str | None = None
    messages: list[Message] = []
    for _, turn in groupby(blocks, key=lambda block: block.turn_index):
        turn_blocks = list(turn)
        role = turn_blocks[0].role
        if role == ROLE_SYSTEM:
            system = "".join((b.content or {}).get("text") or "" for b in turn_blocks) or None
            continue
        messages.append(
            Message(role=role, blocks=[_message_block(b, prepared) for b in turn_blocks])
        )
        calls = [b for b in turn_blocks if b.kind == KIND_TOOL_USE]
        if calls:
            messages.append(_tool_results_message(calls, answered))
    return system, messages


@dataclass
class TurnResult(CompleteResult):
    """The outcome of a turn: the last model call, how many times the model was called and why the
    turn stopped short of a text answer, if it did (``TURN_STOPS``)."""

    iterations: int = 1
    stopped: str | None = None


def _turn_result(result: CompleteResult, iterations: int, stopped: str | None = None) -> TurnResult:
    return TurnResult(
        response=result.response,
        completion_id=result.completion_id,
        turn_index=result.turn_index,
        block_ids=result.block_ids,
        iterations=iterations,
        stopped=stopped,
    )


async def _enabled_servers(session_id: int) -> tuple[str, ...]:
    """The MCP servers switched on in the chat now: the person may switch them off mid-turn."""
    session = await session_get(session_id)
    return chat_settings(session).mcp_servers if session is not None else ()


async def _replayed(session_id: int, *, accepts_images: bool) -> tuple[str | None, list[Message]]:
    blocks = await block_list_by_session(session_id)
    prepared = await prepare_history_images(
        blocks, llm_client.image_limits, accepts_images=accepts_images
    )
    return history_messages(blocks, prepared, await tool_results_by_session(session_id))


async def chat_turn(
    session_id: int,
    text: str,
    *,
    model: str,
    provider: str = PROVIDER_XAI,
    system: str | None = None,
    system_prompt: str | None = None,
    output_schema: OutputSchema | None = None,
    images: Sequence[dict[str, Any]] = (),
    temperature: float | None = None,
    max_tokens: int | None = None,
    accepts_images: bool = True,
    tools: ToolBox | None = None,
) -> TurnResult:
    """The person's message (text and pictures already lying in the storage) and the model's
    answer to the session's whole history. The pictures of the whole history go anew with every
    model call; a setting can limit their number later.

    ``system`` is the text of the system prompt for the whole turn, ``system_prompt`` its code in
    the library (``''`` — no prompt, ``None`` — the text is not from the library): the code goes
    into every call of the turn. ``temperature`` and ``max_tokens`` are the chat's settings;
    ``None`` leaves the module's default, the client puts it in. ``accepts_images=False`` — the
    model takes no pictures.

    ``tools`` is the turn's connection to the chat's MCP servers (``tools/source.py``). With it a
    turn is a loop: the model is offered the tools of the servers switched on in the chat at the
    moment of the call, its calls run one by one, and the model is called again, until it answers
    with text or uses up ``agent_max_iterations`` calls. The calls of the last step run then too:
    the model asked for them, and the next message will see their results.
    """
    await block_append_user_turn(session_id, text, list(images))
    available = tools.tools if tools is not None else {}
    instructions = (
        {server.code: server.instructions for server in tools.servers if server.instructions}
        if tools is not None
        else {}
    )
    if tools is not None:
        log_unavailable(session_id, tools.servers)
    limit = max(1, llm_client.agent_max_iterations)
    iterations = 0
    while True:
        iterations += 1
        servers = await _enabled_servers(session_id) if available else ()
        stored_system, messages = await _replayed(session_id, accepts_images=accepts_images)
        request = LlmRequest(
            model=model,
            messages=messages,
            system=turn_system(system if system is not None else stored_system, instructions, servers),
            tools=offered(available, servers),
            temperature=temperature,
            max_tokens=max_tokens,
            output_schema=output_schema,
        )
        result = await llm_client.complete(
            request, session_id=session_id, provider_name=provider, system_prompt=system_prompt
        )
        calls = calls_of(result)
        if result.response.finish_reason != FINISH_TOOL_USE or not calls:
            return _turn_result(result, iterations)
        await run_calls(session_id, calls, available, await _enabled_servers(session_id))
        if iterations >= limit:
            return _turn_result(result, iterations, stopped=TURN_STOPPED_LIMIT)


__all__ = [
    "ChatSettings",
    "TurnResult",
    "chat_open",
    "chat_settings",
    "chat_turn",
    "history_messages",
    "prepare_history_images",
    "session_model",
]
