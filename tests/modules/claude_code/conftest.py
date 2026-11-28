"""``claude_code`` fixtures: an in-memory database with the module's tables, the module's router
over HTTP, and a scripted client in place of the SDK's ``ClaudeSDKClient`` — no CLI, no subscription.

A script is a list of steps per turn: an SDK message to yield, or a callable that gets the options
(and so the permission callback) and may await before the next step.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.api import register_exception_handlers
from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.runtime import Base
from src.modules.claude_code.api import router
from src.modules.claude_code.module import ClaudeCodeModule
from src.modules.claude_code.runtime import runtime

Step = Any | Callable[[Any], Awaitable[None]]


def text(value: str) -> AssistantMessage:
    return AssistantMessage(content=[TextBlock(text=value)], model="claude-test")


def result(session_id: str = "cli-1", **fields: Any) -> ResultMessage:
    defaults: dict[str, Any] = {
        "subtype": "success",
        "duration_ms": 10,
        "duration_api_ms": 8,
        "is_error": False,
        "num_turns": 1,
        "session_id": session_id,
        "total_cost_usd": 0.01,
        "usage": {"input_tokens": 3, "output_tokens": 2},
    }
    return ResultMessage(**{**defaults, **fields})


class ScriptedClient:
    def __init__(self, options: Any, scripts: list[list[Step]], log: dict[str, Any]) -> None:
        self.options = options
        self._scripts = scripts
        self._log = log
        log.setdefault("clients", []).append(self)
        self.prompts: list[str] = []
        self.interrupted = False
        self.disconnected = False

    async def connect(self) -> None:
        if self._log.get("refuse_connect"):
            raise RuntimeError(self._log["refuse_connect"])

    async def query(self, prompt: str) -> None:
        self.prompts.append(prompt)

    async def receive_response(self):
        steps = self._scripts.pop(0) if self._scripts else [text("ok"), result()]
        for step in steps:
            if callable(step):
                await step(self.options)
                continue
            yield step

    async def interrupt(self) -> None:
        self.interrupted = True

    async def disconnect(self) -> None:
        self.disconnected = True


@pytest.fixture
async def db(config: Config):
    engine = await init_database(config)
    import src.modules.claude_code.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield
    finally:
        await close_database()


@pytest.fixture
def scripts() -> list[list[Step]]:
    return []


@pytest.fixture
def cli_log() -> dict[str, Any]:
    return {}


@pytest.fixture
async def live(db, scripts, cli_log):
    """The module's runtime with the scripted client and one mounted MCP server, ``workbench``."""
    config = Config(server_host="127.0.0.1", server_port=22240, mcp_token="secret")
    runtime.bind(config, lambda: {"workbench": None})
    runtime.use_client_factory(lambda options: ScriptedClient(options, scripts, cli_log))
    yield runtime
    await runtime.shutdown()
    runtime.use_client_factory(None)
    runtime.bind(Config(), lambda: {})


@pytest.fixture
async def client(live):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix=ClaudeCodeModule.internal_router_prefix)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def settled(session_id: int) -> None:
    """Wait until the session's turn task is over."""
    for _ in range(200):
        if not runtime.is_running(session_id):
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"session {session_id} still runs a turn")
