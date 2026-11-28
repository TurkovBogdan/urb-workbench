"""The ``claude_code`` module — Claude Code sessions run by the local CLI, from the interface.

**Level 1**: depends on the core only. Self-contained: its own tables, API and frontend feature;
nothing is shared with ``llm_providers``. The agent reaches the installation's MCP servers the way
an outside client does — over HTTP with ``MCP_TOKEN`` — so the module imports no ``fastmcp``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

from fastapi import FastAPI

from src.core.config import Config
from src.core.module import Module
from src.modules.claude_code import models  # noqa: F401 — registers the tables in Base.metadata
from src.modules.claude_code.api import router
from src.modules.claude_code.constants import MODULE_NAME
from src.modules.claude_code.runtime import runtime
from src.modules.claude_code.settings import SCHEMA

_HERE = Path(__file__).resolve().parent


class ClaudeCodeModule(Module):
    name: ClassVar[str] = MODULE_NAME
    description: ClassVar[str] = (
        "Claude Code sessions run by the local claude CLI under the person's login: a live process "
        "per session, the stream of its answer, permission questions, the saved feed."
    )
    migrations_dir = _HERE / "migrations" / "versions"
    settings_schema = SCHEMA
    internal_router = router
    internal_router_prefix = "/claude-code"

    def configure(self, app: FastAPI, config: Config) -> None:
        runtime.bind(config, lambda: getattr(app.state, "mcp_servers", None) or {})

    def on_settings_change(self, store: Any) -> None:
        runtime.apply_settings(store)

    async def on_startup(self, app: FastAPI) -> None:
        await runtime.recover()

    async def shutdown(self, app: FastAPI) -> None:
        await runtime.shutdown()


__all__ = ["ClaudeCodeModule"]
