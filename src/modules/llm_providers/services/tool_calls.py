"""The tool calls of a model's answer, and what a turn with tools tells the model.

A chat switches on MCP servers whole: the model is offered every tool of the switched-on servers,
and the server of a call is known by the name's prefix ``<server code>__``.

The calls of one answer run one by one, in the model's order, not in parallel: two ``content_*``
calls on one description would read the same text, and the second would overwrite the first's
edit. The order of the journal's records then matches what the model asked for.

A call's result goes into the journal right after it (``crud/tool_result.py``), and a line goes to
the ``llm_providers/tools`` log: the session, the tool, the start of the arguments, the outcome,
the milliseconds — in the same form as ``mcp/audit`` on the server side.

The loop itself — the model call, the tool calls, the model again — lives in
``services/sessions.py::chat_turn``: it needs the history assembly.
"""

from __future__ import annotations

import json
import time
from collections.abc import Collection, Mapping
from typing import Any

from src.core.loggers import get_logger
from src.modules.llm_providers.client import CompleteResult
from src.modules.llm_providers.constants import KIND_TOOL_USE, MODULE_NAME
from src.modules.llm_providers.crud.tool_result import tool_result_add
from src.modules.llm_providers.providers.base import ContentBlock, ToolSpec
from src.modules.llm_providers.tools.base import ServerTools, Tool, ToolResult, server_code_of

_LOG = get_logger(f"{MODULE_NAME}/tools")
# A log is not a journal: the full arguments and answer lie in the journal, the log line holds
# their start.
_LOG_TEXT_MAX = 200


def _clipped(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= _LOG_TEXT_MAX else text[:_LOG_TEXT_MAX] + "…"


def log_unavailable(session_id: int, servers: list[ServerTools]) -> None:
    """A switched-on server the turn did not connect to — a line in the log: the model simply will
    not see its tools, and without the line the turn would look ordinary."""
    for server in servers:
        if server.error:
            _LOG.warning("session=%s server=%s unavailable: %s", session_id, server.code, server.error)


def calls_of(result: CompleteResult) -> list[tuple[int, ContentBlock]]:
    """The answer's tool calls with the ids of their journal blocks — in the model's order."""
    return [
        (block_id, block)
        for block_id, block in zip(result.block_ids, result.response.blocks, strict=True)
        if block.type == KIND_TOOL_USE
    ]


def offered(tools: Mapping[str, Tool], servers: Collection[str]) -> list[ToolSpec]:
    """What to offer the model: the turn's tools of the servers switched on in the chat now."""
    return [
        ToolSpec(name=tool.name, description=tool.description, input_schema=tool.input_schema)
        for name, tool in tools.items()
        if server_code_of(name) in servers
    ]


def turn_system(
    system: str | None, instructions: Mapping[str, str], servers: Collection[str]
) -> str | None:
    """The turn's system text: the chat's own text, then the instructions of the switched-on
    servers. A server's instructions name its tools without the prefix — the line before them
    tells the model under which name it has them."""
    parts = [system] if system else []
    parts += [
        f"The tools of MCP server {code} are named here with the prefix {code}__. "
        f"The server's instructions:\n{text}"
        for code, text in instructions.items()
        if code in servers and text
    ]
    return "\n\n".join(parts) or None


async def _run(call: ContentBlock, tools: Mapping[str, Tool], servers: Collection[str]) -> ToolResult:
    if server_code_of(call.tool_name) not in servers:
        return ToolResult(
            f"The server of tool {call.tool_name} is switched off in this chat; the call did not run.",
            is_error=True,
            duration_ms=0,
        )
    tool = tools.get(call.tool_name)
    if tool is None:
        return ToolResult(
            f"Tool {call.tool_name} is not available now: its server did not connect or it is gone.",
            is_error=True,
            duration_ms=0,
        )
    started = time.monotonic()
    try:
        return await tool.call(dict(call.tool_input or {}))
    except Exception as exc:  # noqa: BLE001 — a tool's failure is an answer to the model, not a broken turn
        return ToolResult(
            f"{type(exc).__name__}: {exc}",
            is_error=True,
            duration_ms=int((time.monotonic() - started) * 1000),
        )


async def run_calls(
    session_id: int,
    calls: list[tuple[int, ContentBlock]],
    tools: Mapping[str, Tool],
    servers: Collection[str],
) -> list[ToolResult]:
    """Run the answer's calls one by one: each result into the journal and as a line in the log.

    A call of a tool whose server was switched off in the chat while the model was thinking does
    not run: the model gets a refusal with the reason.
    """
    results: list[ToolResult] = []
    for block_id, call in calls:
        result = await _run(call, tools, servers)
        await tool_result_add(block_id, result)
        _LOG.info(
            "session=%s tool=%s args=%s %s %sms",
            session_id,
            call.tool_name,
            _clipped(call.tool_input or {}),
            f"err={_clipped(result.content)}" if result.is_error else "ok",
            result.duration_ms,
        )
        results.append(result)
    return results


__all__ = ["calls_of", "log_unavailable", "offered", "run_calls", "turn_system"]
