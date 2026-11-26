"""Where a chat's tools come from: a source a module above registers.

A chat switches on the installation's MCP servers, and connecting to them is the agent surface's
business — ``workbench``, which this level-1 module may not import. So ``workbench`` registers a
source from its ``configure()``, and a chat turn opens its tools through whatever is registered.
Without a source a chat has no tools: the server list is empty and a turn is a plain answer.

``open`` connects for one turn: the servers by code, under the session key that keeps a chat's
binding to a workspace apart from every other chat's. ``forget`` lets that binding go when the chat
is deleted: SQLite gives the id of a deleted newest chat to the next one, and the new chat would
start bound to the old one's workspace.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from typing import Protocol

from src.modules.llm_providers.tools.base import ToolBox


class ToolSource(Protocol):
    def open(
        self, codes: Sequence[str], *, session_key: str
    ) -> AbstractAsyncContextManager[ToolBox]: ...

    async def forget(self, session_key: str) -> None: ...


_source: ToolSource | None = None


def register_tool_source(source: ToolSource) -> None:
    """Make ``source`` the chats' tools. A second registration replaces the first — ``configure``
    runs again in a test harness."""
    global _source
    _source = source


def tool_source() -> ToolSource | None:
    return _source


def reset_tool_source() -> None:
    global _source
    _source = None


__all__ = ["ToolSource", "register_tool_source", "reset_tool_source", "tool_source"]
