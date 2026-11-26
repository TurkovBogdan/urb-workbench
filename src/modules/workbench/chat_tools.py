"""The installation's MCP servers as the tools of an ``llm_providers`` chat — a fastmcp client
opened for one turn.

A server is reached the way an outside client sees it: over HTTP at ``/mcp/<code>/`` with
``MCP_TOKEN``. The chat's model gets the same surface as Claude Code behind the same token, and
every call it makes leaves the same ``mcp/audit`` line on the server side. The connection carries
the chat's own session key (``x-workbench-session``): a workspace the chat's model binds with
``workspace_use`` stays that chat's and lives from turn to turn, instead of landing in the shared
box of calls without a header (``session.py``).

The connection lives one turn (``open_tools``): connect, take the tool list, work the loop, close.
A server added or changed is seen from the next turn without a restart.

This lives here, not in ``llm_providers``: the client is code of the agent surface, which only
this module holds. ``WorkbenchModule.configure`` registers ``InstallationMcpTools`` as the chats'
tool source. ``fastmcp`` is imported inside the functions only: this file is imported by the
worker too, and the fork weighs 13 MB.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Callable, Iterable, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from src.core.backend_launch import base_url
from src.core.config import Config
from src.core.mcp_headers import MCP_SESSION_HEADER
from src.core.router.mcp import MCP_PREFIX
from src.modules.llm_providers.tools.base import ServerTools, ToolBox, ToolResult, tool_name
from src.modules.workbench import session

if TYPE_CHECKING:
    from fastmcp import Client

# The installation's server answers from the same machine; longer means it is not up or is stuck.
_CONNECT_TIMEOUT_S = 10
# A call waits longer than the connection: a tool may work with the database and files.
_CALL_TIMEOUT_S = 120


@dataclass(frozen=True)
class McpTarget:
    """Where to connect: the server's code — also the prefix of its tools' names — the address,
    the token and the session key."""

    code: str
    url: str
    token: str | None = None
    session_key: str = ""


ClientFactory = Callable[[McpTarget], "Client"]


def own_targets(config: Config, codes: Iterable[str], *, session_key: str) -> list[McpTarget]:
    """The installation's servers by their codes — by the path the stdio bridge takes to them."""
    root = base_url(config)
    token = config.mcp_token or None
    return [
        McpTarget(code=code, url=f"{root}{MCP_PREFIX}/{code}/", token=token, session_key=session_key)
        for code in sorted(codes)
    ]


def http_client(target: McpTarget) -> "Client":
    """A server's client over HTTP; an empty token — no header, the way a server without a token
    lets one in."""
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    headers = {MCP_SESSION_HEADER: target.session_key} if target.session_key else None
    return Client(
        StreamableHttpTransport(target.url, headers=headers, auth=target.token),
        timeout=_CALL_TIMEOUT_S,
        init_timeout=_CONNECT_TIMEOUT_S,
    )


def result_text(result: Any) -> str:
    """The text of a tool's answer for the model: the text parts in order.

    A non-text part of the answer reaches the model as a line with its type: the repr of a picture
    or a resource tells it nothing, and the request would swell with base64.
    """
    parts: list[str] = []
    for item in result.content or []:
        text = getattr(item, "text", None)
        parts.append(text if text is not None else f"[{getattr(item, 'type', 'content')}]")
    if not parts and result.structured_content is not None:
        parts.append(json.dumps(result.structured_content, ensure_ascii=False))
    return "\n".join(parts)


def _elapsed_ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


class McpTool:
    """A server's tool in the turn's connection. A refusal of the server, the network or the
    protocol is a result with an error, not an exception: the loop does not break off, the model
    reads what went wrong."""

    def __init__(self, client: "Client", code: str, spec: Any) -> None:
        self._client = client
        self._remote_name: str = spec.name
        self.server = code
        self.name = tool_name(code, spec.name)
        self.description: str = spec.description or ""
        self.input_schema: dict[str, Any] = dict(spec.input_schema or {"type": "object"})

    async def call(self, args: dict[str, Any]) -> ToolResult:
        start = time.monotonic()
        try:
            result = await self._client.call_tool(self._remote_name, args, raise_on_error=False)
        except Exception as exc:  # noqa: BLE001 — the network and the protocol become an error result
            return ToolResult(f"{type(exc).__name__}: {exc}", is_error=True, duration_ms=_elapsed_ms(start))
        return ToolResult(result_text(result), is_error=bool(result.is_error), duration_ms=_elapsed_ms(start))


async def _close_quietly(client: "Client") -> None:
    # The turn has already worked: a server gone by the time the connection closes must not turn a
    # successful turn into a refusal.
    try:
        await client.__aexit__(None, None, None)
    except Exception:  # noqa: BLE001
        pass


async def _connect(stack: AsyncExitStack, factory: ClientFactory, target: McpTarget) -> ServerTools:
    try:
        client = factory(target)
        await client.__aenter__()
    except Exception as exc:  # noqa: BLE001 — one server does not break the others
        return ServerTools(code=target.code, error=f"{type(exc).__name__}: {exc}")
    stack.push_async_callback(_close_quietly, client)
    try:
        specs = await client.list_tools()
    except Exception as exc:  # noqa: BLE001
        return ServerTools(code=target.code, error=f"{type(exc).__name__}: {exc}")
    # fastmcp 4 keeps the server's instructions on the client; ``initialize_result`` stays ``None``.
    return ServerTools(
        code=target.code,
        tools=[McpTool(client, target.code, spec) for spec in specs],
        instructions=client.instructions or None,
    )


@asynccontextmanager
async def open_tools(
    targets: Sequence[McpTarget], *, client_factory: ClientFactory | None = None
) -> AsyncIterator[ToolBox]:
    """Connect to the servers one by one and hold the connections while the context is open.

    A server that cannot be connected to comes with ``error``; the others' tools work.
    ``client_factory`` is what the tests replace — with an in-memory server instead of HTTP.
    """
    factory = client_factory or http_client
    async with AsyncExitStack() as stack:
        yield ToolBox([await _connect(stack, factory, target) for target in targets])


class InstallationMcpTools:
    """The chats' tool source (``llm_providers/tools/source.py``): the installation's own MCP
    servers over HTTP."""

    def __init__(self, config: Config, *, client_factory: ClientFactory | None = None) -> None:
        self._config = config
        self._client_factory = client_factory

    def open(self, codes: Sequence[str], *, session_key: str) -> AbstractAsyncContextManager[ToolBox]:
        targets = own_targets(self._config, codes, session_key=session_key)
        return open_tools(targets, client_factory=self._client_factory)

    async def forget(self, session_key: str) -> None:
        await session.forget(session_key)


__all__ = [
    "ClientFactory",
    "InstallationMcpTools",
    "McpTarget",
    "McpTool",
    "http_client",
    "open_tools",
    "own_targets",
    "result_text",
]
