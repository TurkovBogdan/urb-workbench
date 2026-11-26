"""The contract of a tool in the chat's call loop, and the turn's set of them.

A tool is anything with a name, a description, an argument schema and ``call``. The module makes
no tools of its own: they come from the installation's MCP servers through the registered source
(``tools/source.py``). A tool of a chat is called ``<server code>__<tool>`` — the server of a call
is known by that prefix.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from src.modules.llm_providers.constants import TOOL_NAME_SEPARATOR


@dataclass(frozen=True)
class ToolResult:
    """The outcome of a call: the text the model gets, the error flag and the duration.

    A tool's refusal is a result too, not an exception: the model reads the error's text and
    decides what to do next itself.
    """

    content: str
    is_error: bool = False
    duration_ms: int | None = None


@runtime_checkable
class Tool(Protocol):
    name: str
    description: str
    input_schema: dict[str, Any]

    async def call(self, args: dict[str, Any]) -> ToolResult: ...


@dataclass
class ServerTools:
    """A server in the turn's connection: its tools and instructions, or the refusal if it did not
    connect."""

    code: str
    tools: list[Tool] = field(default_factory=list)
    instructions: str | None = None
    error: str | None = None


@dataclass
class ToolBox:
    servers: list[ServerTools]

    @property
    def tools(self) -> dict[str, Tool]:
        return {tool.name: tool for server in self.servers for tool in server.tools}


def tool_name(code: str, remote_name: str) -> str:
    return f"{code}{TOOL_NAME_SEPARATOR}{remote_name}"


def server_code_of(name: str) -> str | None:
    """The server's code from a chat tool's name; ``None`` — the name is not ``<code>__<tool>``."""
    code, separator, remote = name.partition(TOOL_NAME_SEPARATOR)
    return code if separator and code and remote else None


__all__ = ["ServerTools", "Tool", "ToolBox", "ToolResult", "server_code_of", "tool_name"]
