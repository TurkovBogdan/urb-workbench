"""The ``research`` server mounted the way the application mounts it — over HTTP, behind the token.

The in-memory client is blind to both layers this test is for: the mount at ``/mcp/research`` next
to ``/mcp/workbench`` (``mount_mcp_servers``, ``stateless_http``) and the one token resolver of the
module, which guards the second server as it guards the first. A wrong bearer is turned away at the
door, before any tool; the right one reaches the tools — and none of them asks for a workspace.
"""

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from httpx2 import ASGITransport, AsyncClient

from src.core.config import Config
from src.core.router.mcp import mount_mcp_servers
from src.modules.workbench import WorkbenchModule, auth

from tests.modules.workbench.research.test_surface_snapshot import URB_RESEARCH_TOOLS

pytestmark = pytest.mark.db

_TOKEN = "research-test-token"
_URL = "http://test/mcp/research/"


@pytest.fixture
async def mounted(db, config: Config, monkeypatch):
    """FastAPI with the module's servers mounted and the sub-apps' lifespans entered — in a task of
    their own, as ``test_mcp_session_http.py`` explains: the fork's lifespan must be left in the task
    that entered it."""
    monkeypatch.setattr(auth, "Config", lambda: SimpleNamespace(mcp_token=_TOKEN))
    app = FastAPI()
    lifespans = mount_mcp_servers(app, [WorkbenchModule()], config)
    up, down = asyncio.Event(), asyncio.Event()

    async def hold() -> None:
        async with AsyncExitStack() as stack:
            for lifespan in lifespans:
                await stack.enter_async_context(lifespan)
            up.set()
            await down.wait()

    holder = asyncio.create_task(hold())
    await up.wait()
    try:
        yield app
    finally:
        down.set()
        await holder


def _client(app: FastAPI) -> Client:
    """A client over the app on ``httpx2``, the stack the fork's transports run on — as
    ``test_mcp_session_http.py`` explains."""

    def factory(**kwargs):
        kwargs.pop("timeout", None)
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test", **kwargs)

    return Client(StreamableHttpTransport(_URL, auth=_TOKEN, httpx_client_factory=factory))


async def test_both_servers_are_mounted_under_their_codes(mounted):
    assert list(mounted.state.mcp_servers) == ["workbench", "research"]


async def test_the_research_server_answers_over_http_without_a_workspace(mounted):
    async with _client(mounted) as client:
        names = [tool.name for tool in await client.list_tools()]
        await client.call_tool("research_create", {"title": "Парки"})
        listed = await client.call_tool("research_list", {})

    assert names == URB_RESEARCH_TOOLS
    assert [row["title"] for row in listed.structured_content["result"]] == ["Парки"]


@pytest.mark.parametrize("bearer", [None, "wrong-token"], ids=["none", "wrong"])
async def test_the_one_resolver_turns_a_bad_bearer_away_at_the_door(mounted, bearer):
    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    headers = {"Accept": "application/json, text/event-stream"}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"

    async with AsyncClient(transport=ASGITransport(app=mounted), base_url="http://test") as http:
        answer = await http.post("/mcp/research/", json=body, headers=headers)

    assert answer.status_code == 401
