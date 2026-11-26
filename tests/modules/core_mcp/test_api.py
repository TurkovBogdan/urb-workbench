"""core_mcp HTTP: the mounted servers as the interface lists them, and the entry each one hands a
client — named for the application, and opening through the shim the very server it is named for.

The servers are read duck-typed (``name`` / ``version`` / ``instructions`` / ``list_tools``), as the
API reads the live ``FastMCP`` instances, so a stand-in carries just that.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.apps.app import mcp_stdio
from src.core.api import register_exception_handlers
from src.modules.core_mcp.api import router

pytestmark = pytest.mark.pure

BASE = "/internal/core-mcp"


class _Mounted:
    def __init__(self, name: str, tools: tuple[str, ...]) -> None:
        self.name = name
        self.version = "1.0"
        self.instructions = f"The {name} server."
        self._tools = tools

    async def list_tools(self, *, run_middleware: bool = True) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(name=tool, description=None, parameters={}, output_schema=None) for tool in self._tools
        ]


_WORKBENCH = _Mounted("workbench", ("tasks_list", "task_get"))
_RESEARCH = _Mounted("research", ("research_list",))


def _client(servers: dict[str, _Mounted]) -> AsyncClient:
    app = FastAPI()
    register_exception_handlers(app)
    app.state.mcp_servers = servers
    app.state.config = SimpleNamespace(mcp_token="", mcp_workspace="")
    app.include_router(router, prefix=BASE)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _entries(servers: dict[str, _Mounted]) -> dict[str, tuple[str, list[str]]]:
    """``code → (the entry's name, its args)`` of every server's connection config."""
    entries = {}
    async with _client(servers) as client:
        for code in servers:
            config = json.loads((await client.get(f"{BASE}/servers/{code}")).json()["connection_config"])
            [(name, server)] = config["mcpServers"].items()
            entries[code] = (name, server["args"])
    return entries


async def test_with_two_servers_each_entry_is_named_for_the_application_and_pinned_to_its_server():
    entries = await _entries({"workbench": _WORKBENCH, "research": _RESEARCH})

    assert {code: (name, args[-1]) for code, (name, args) in entries.items()} == {
        "workbench": ("urb-workbench", "--mcp-stdio=workbench"),
        "research": ("urb-workbench-research", "--mcp-stdio=research"),
    }


async def test_a_sole_server_is_not_pinned_and_keeps_its_name():
    [(name, args)] = (await _entries({"research": _RESEARCH})).values()

    assert (name, args[-1]) == ("urb-workbench-research", "--mcp-stdio")


@pytest.mark.parametrize(
    "servers",
    [{"workbench": _WORKBENCH, "research": _RESEARCH}, {"research": _RESEARCH}, {"workbench": _WORKBENCH}],
    ids=["both", "research-alone", "workbench-alone"],
)
async def test_every_entry_opens_through_the_shim_the_server_it_is_named_for(monkeypatch, servers):
    """The entry goes through the shim's own parser and its rule of picking a server. A research entry
    that fell back on ``workbench`` would connect and look healthy — with the wrong thirty tools."""
    import app

    monkeypatch.setattr("src.apps.app.modules.build_modules", lambda: [SimpleNamespace(mcp_servers=servers)])

    for code, (_, args) in (await _entries(servers)).items():
        parsed = app._parse_args(args[args.index("src/app.py") + 1 :])
        assert mcp_stdio._resolve_code(SimpleNamespace(mcp_stdio_code=parsed.mcp_stdio)) == code


async def test_an_unknown_server_is_404_by_code():
    async with _client({"workbench": _WORKBENCH}) as client:
        r = await client.get(f"{BASE}/servers/research")

    assert (r.status_code, r.json()["code"], r.json()["params"]) == (404, "core_mcp.server.not_found", {"code": "research"})


async def test_the_list_names_every_server_in_the_order_of_its_code_with_its_tool_count():
    async with _client({"workbench": _WORKBENCH, "research": _RESEARCH}) as client:
        rows = (await client.get(f"{BASE}/servers")).json()

    assert [(row["code"], row["name"], row["tool_count"]) for row in rows] == [
        ("research", "research", 1),
        ("workbench", "workbench", 2),
    ]
