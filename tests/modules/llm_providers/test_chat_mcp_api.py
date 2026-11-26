"""The MCP servers of a chat over HTTP: the registry ``GET /mcp-servers``, the chat's servers in the
session's ``POST`` and ``PATCH``, a turn with the tools of the switched-on servers and their results
in ``GET /sessions/{id}``, the workspace binding a deleted chat lets go.

A chat switches servers on whole. The installation's servers are in-memory FastMCP ones:
``app.state.mcp_servers`` gives their codes, and the registered source is ``workbench``'s
``InstallationMcpTools`` whose client factory opens the in-memory server instead of HTTP and
records every target — so the session key each connection carries is seen. Without a registered
source the chat has no tools.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastmcp import Client, FastMCP
from httpx import ASGITransport, AsyncClient

from src.core.api import register_exception_handlers
from src.core.config import Config
from src.core.database import write_scope
from src.core.module_state import module_store
from src.modules.llm_providers.api import router
from src.modules.llm_providers.client import llm_client
from src.modules.llm_providers.constants import (
    FINISH_STOP,
    FINISH_TOOL_USE,
    KIND_TEXT,
    KIND_TOOL_USE,
    SESSION_STATUS_ACTIVE,
)
from src.modules.llm_providers.crud.llm_model import model_upsert_many
from src.modules.llm_providers.crud.session import session_merge_meta
from src.modules.llm_providers.errors import SESSION_NOT_A_CHAT
from src.modules.llm_providers.models import LlmProvidersSession
from src.modules.llm_providers.module import LlmProvidersModule
from src.modules.llm_providers.providers.base import ContentBlock, LlmRequest, LlmResponse, UsageStats
from src.modules.llm_providers.tools.source import register_tool_source
from src.modules.workbench.chat_tools import InstallationMcpTools, McpTarget

pytestmark = pytest.mark.db

_BASE = LlmProvidersModule.internal_router_prefix
PROVIDER = "scripted"


class ScriptedProvider:
    name = PROVIDER

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []
        self.answers: list[LlmResponse] = []
        # What to do during a call, one per call: so the test changes the chat mid-turn.
        self.during: list[Callable[[], Awaitable[None]]] = []

    async def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        if self.during:
            await self.during.pop(0)()
        return self.answers.pop(0)

    async def list_models(self) -> list:
        return []

    async def check_local(self) -> bool:
        return True


@pytest.fixture
async def scripted(db):
    provider = ScriptedProvider()
    llm_client.register_provider(provider)
    await model_upsert_many([{"provider": PROVIDER, "model": "m"}])
    yield provider
    llm_client._providers.pop(PROVIDER, None)


def _kit() -> FastMCP:
    mcp = FastMCP(name="kit", instructions="Kit server.")

    @mcp.tool
    def echo(text: str) -> str:
        """Repeat the text."""
        return text

    @mcp.tool
    def shout(text: str) -> str:
        """Upper case."""
        return text.upper()

    return mcp


@pytest.fixture
def servers() -> dict[str, FastMCP]:
    """The installation's servers by code; a code missing among them is a server «not answering»."""
    return {"kit": _kit()}


@pytest.fixture
def connected(servers) -> list[McpTarget]:
    """The registered source: ``workbench``'s, over the in-memory servers. Returns every target a
    connection was opened for."""
    targets: list[McpTarget] = []

    def in_memory(target: McpTarget) -> Client:
        targets.append(target)
        if target.code not in servers:
            raise ConnectionRefusedError("[Errno 111] Connection refused")
        return Client(servers[target.code])

    config = Config(server_host="127.0.0.1", server_port=22240, mcp_token="secret")
    register_tool_source(InstallationMcpTools(config, client_factory=in_memory))
    return targets


@pytest.fixture
async def api(db, servers):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(router, prefix=_BASE)
    app.state.mcp_servers = dict(servers)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        client.app = app  # type: ignore[attr-defined]
        yield client


def _answer(*blocks: ContentBlock, finish: str = FINISH_STOP) -> LlmResponse:
    return LlmResponse(provider=PROVIDER, model="m", blocks=list(blocks), finish_reason=finish, usage=UsageStats())


async def _chat(api: AsyncClient, **body: Any) -> dict[str, Any]:
    response = await api.post(f"{_BASE}/sessions", json={"provider": PROVIDER, "model": "m", **body})
    assert response.status_code == 201, response.text
    return response.json()


async def test_the_registry_lists_every_server_with_its_tools_or_its_error(api, servers, connected):
    api.app.state.mcp_servers = {"kit": servers["kit"], "dead": _kit()}

    response = await api.get(f"{_BASE}/mcp-servers")

    assert response.status_code == 200
    dead, kit = response.json()
    assert dead["code"] == "dead" and dead["tools"] == [] and "ConnectionRefusedError" in dead["error"]
    assert kit["code"] == "kit" and kit["error"] is None
    assert [tool["name"] for tool in kit["tools"]] == ["kit__echo", "kit__shout"]
    assert kit["tools"][0]["description"] == "Repeat the text."
    assert kit["tools"][0]["input_schema"]["required"] == ["text"]


async def test_the_registry_is_read_under_a_session_key_of_its_own(api, connected):
    await api.get(f"{_BASE}/mcp-servers")

    assert [(target.code, target.session_key, target.token) for target in connected] == [
        ("kit", "llm_providers-servers", "secret")
    ]
    assert connected[0].url == "http://127.0.0.1:22240/mcp/kit/"


async def test_an_installation_without_servers_lists_nothing(api, connected):
    api.app.state.mcp_servers = {}

    assert (await api.get(f"{_BASE}/mcp-servers")).json() == []


async def test_without_a_registered_source_the_registry_is_empty(api):
    assert (await api.get(f"{_BASE}/mcp-servers")).json() == []


async def test_without_a_registered_source_a_chat_with_servers_answers_without_tools(api, scripted):
    chat = await _chat(api, mcp_servers=["kit"])
    scripted.answers = [_answer(ContentBlock(type=KIND_TEXT, text="plain"))]

    turn = await api.post(f"{_BASE}/sessions/{chat['id']}/turns", data={"text": "hi"})

    assert turn.status_code == 200, turn.text
    assert (turn.json()["text"], turn.json()["iterations"]) == ("plain", 1)
    assert scripted.requests[0].tools == []
    assert scripted.requests[0].system is None


async def test_a_chat_is_created_with_its_servers_without_repeats(api, scripted):
    chat = await _chat(api, mcp_servers=["kit", "spare", "kit"])

    assert chat["meta"]["mcp_servers"] == ["kit", "spare"]


async def test_a_chat_created_without_servers_keeps_no_servers_key(api, scripted):
    chat = await _chat(api)

    assert "mcp_servers" not in chat["meta"]


async def test_the_servers_of_a_chat_are_replaced_and_cleared_by_patch(api, scripted):
    chat = await _chat(api, mcp_servers=["kit"])
    url = f"{_BASE}/sessions/{chat['id']}"

    replaced = await api.patch(url, json={"mcp_servers": ["spare", "spare"]})
    cleared = await api.patch(url, json={"mcp_servers": []})

    assert replaced.json()["meta"]["mcp_servers"] == ["spare"]
    assert replaced.json()["meta"]["model"] == "m"
    assert cleared.json()["meta"]["mcp_servers"] == []


@pytest.mark.parametrize(
    "codes",
    [None, [""], ["gen master"], ["-kit"], ["kit/tools"], ["k" * 65]],
)
async def test_bad_server_sets_are_refused(api, scripted, codes):
    chat = await _chat(api)

    response = await api.patch(f"{_BASE}/sessions/{chat['id']}", json={"mcp_servers": codes})

    assert response.status_code == 422


async def test_the_old_tools_field_is_refused(api, scripted):
    chat = await _chat(api)

    response = await api.patch(f"{_BASE}/sessions/{chat['id']}", json={"tools": ["kit__echo"]})

    assert response.status_code == 422


async def test_a_foreign_session_takes_no_servers(api, scripted):
    async with write_scope() as s:
        foreign = LlmProvidersSession(type="prompt_pair", status=SESSION_STATUS_ACTIVE, meta={})
        s.add(foreign)
        await s.flush()
        foreign_id = foreign.id

    response = await api.patch(f"{_BASE}/sessions/{foreign_id}", json={"mcp_servers": ["kit"]})

    assert response.status_code == 409
    assert response.json()["code"] == SESSION_NOT_A_CHAT


async def test_a_turn_with_a_server_answers_after_the_calls_and_the_detail_shows_them(api, scripted, connected):
    chat = await _chat(api, mcp_servers=["kit"])
    scripted.answers = [
        _answer(
            ContentBlock(type=KIND_TOOL_USE, tool_call_id="c-1", tool_name="kit__shout", tool_input={"text": "hi"}),
            finish=FINISH_TOOL_USE,
        ),
        _answer(ContentBlock(type=KIND_TEXT, text="It said HI.")),
    ]

    turn = await api.post(f"{_BASE}/sessions/{chat['id']}/turns", data={"text": "shout hi"})
    detail = (await api.get(f"{_BASE}/sessions/{chat['id']}")).json()

    assert turn.status_code == 200, turn.text
    assert (turn.json()["text"], turn.json()["iterations"], turn.json()["stopped"]) == ("It said HI.", 2, None)
    assert [tool.name for tool in scripted.requests[0].tools] == ["kit__echo", "kit__shout"]
    call = next(block for block in detail["blocks"] if block["kind"] == KIND_TOOL_USE)
    (result,) = detail["tool_results"]
    assert (result["block_id"], result["content"], result["is_error"]) == (call["id"], "HI", False)
    assert [row["status"] for row in detail["completions"]] == ["ok", "ok"]


async def test_each_chat_connects_under_its_own_session_key(api, scripted, connected):
    """A workspace one chat's model binds stays that chat's: every chat connects under
    ``llm_providers-chat-<id>``, the same key from turn to turn."""
    first = await _chat(api, mcp_servers=["kit"])
    second = await _chat(api, mcp_servers=["kit"])
    scripted.answers = [_answer(ContentBlock(type=KIND_TEXT, text=text)) for text in ("a", "b", "c")]

    await api.post(f"{_BASE}/sessions/{first['id']}/turns", data={"text": "one"})
    await api.post(f"{_BASE}/sessions/{second['id']}/turns", data={"text": "two"})
    await api.post(f"{_BASE}/sessions/{first['id']}/turns", data={"text": "three"})

    assert [target.session_key for target in connected] == [
        f"llm_providers-chat-{first['id']}",
        f"llm_providers-chat-{second['id']}",
        f"llm_providers-chat-{first['id']}",
    ]


def _binding_key(chat: dict[str, Any]) -> str:
    """Where ``workbench`` keeps the workspace a chat's model bound (``workbench/session.py``)."""
    return f"mcp_session:llm_providers-chat-{chat['id']}"


async def test_a_deleted_chat_takes_its_workspace_binding_along(api, scripted, connected):
    """SQLite gives the id of a deleted newest chat to the next one: a binding left under the old
    chat's key would start the new chat in the old chat's workspace."""
    store = module_store("workspace")
    kept = await _chat(api)
    gone = await _chat(api)
    for chat in (kept, gone):
        await store.set(_binding_key(chat), {"workspace": "0123456789"})

    assert (await api.delete(f"{_BASE}/sessions/{gone['id']}")).status_code == 204
    reborn = await _chat(api)

    assert await store.get(_binding_key(gone)) is None
    assert await store.get(_binding_key(reborn)) is None
    assert await store.get(_binding_key(kept)) == {"workspace": "0123456789"}


async def test_a_turn_of_a_chat_without_servers_opens_no_connection(api, scripted, connected):
    chat = await _chat(api)
    scripted.answers = [_answer(ContentBlock(type=KIND_TEXT, text="hello"))]

    turn = await api.post(f"{_BASE}/sessions/{chat['id']}/turns", data={"text": "hi"})

    assert (turn.json()["iterations"], turn.json()["stopped"]) == (1, None)
    assert scripted.requests[0].tools == []
    assert (await api.get(f"{_BASE}/sessions/{chat['id']}")).json()["tool_results"] == []
    assert connected == []


async def test_a_server_the_installation_no_longer_has_is_skipped(api, scripted, connected):
    chat = await _chat(api, mcp_servers=["gone", "kit"])
    scripted.answers = [_answer(ContentBlock(type=KIND_TEXT, text="fine"))]

    turn = await api.post(f"{_BASE}/sessions/{chat['id']}/turns", data={"text": "hi"})

    assert turn.status_code == 200
    assert [tool.name for tool in scripted.requests[0].tools] == ["kit__echo", "kit__shout"]
    assert [target.code for target in connected] == ["kit"]


async def _library(api: AsyncClient) -> None:
    group = (await api.post(f"{_BASE}/system-prompt-groups", json={"title": "Roles"})).json()
    for code, text in (("pirate", "Answer like a pirate."), ("poet", "Answer in verse.")):
        created = await api.post(
            f"{_BASE}/system-prompts",
            json={"group_id": group["id"], "code": code, "title": code, "text": text},
        )
        assert created.status_code == 201, created.text


async def test_the_chat_prompt_comes_before_the_server_instructions(api, scripted, connected):
    await _library(api)
    chat = await _chat(api, mcp_servers=["kit"], system_prompt="pirate")
    scripted.answers = [_answer(ContentBlock(type=KIND_TEXT, text="Arr."))]

    await api.post(f"{_BASE}/sessions/{chat['id']}/turns", data={"text": "hi"})

    system = scripted.requests[0].system
    assert system.startswith("Answer like a pirate.\n\n")
    assert system.endswith("Kit server.")


async def test_a_prompt_changed_mid_turn_waits_for_the_next_turn(api, scripted, connected):
    await _library(api)
    chat = await _chat(api, mcp_servers=["kit"], system_prompt="pirate")

    async def switch_to_poet() -> None:
        await session_merge_meta(chat["id"], {"system_prompt": "poet"})

    scripted.during = [switch_to_poet]
    scripted.answers = [
        _answer(
            ContentBlock(type=KIND_TOOL_USE, tool_call_id="c-1", tool_name="kit__echo", tool_input={"text": "x"}),
            finish=FINISH_TOOL_USE,
        ),
        _answer(ContentBlock(type=KIND_TEXT, text="Arr, x.")),
        _answer(ContentBlock(type=KIND_TEXT, text="A verse.")),
    ]

    await api.post(f"{_BASE}/sessions/{chat['id']}/turns", data={"text": "echo x"})
    await api.post(f"{_BASE}/sessions/{chat['id']}/turns", data={"text": "again"})

    roles = [request.system.split("\n\n")[0] for request in scripted.requests]
    detail = (await api.get(f"{_BASE}/sessions/{chat['id']}")).json()
    assert roles == ["Answer like a pirate.", "Answer like a pirate.", "Answer in verse."]
    assert [row["system_prompt"] for row in detail["completions"]] == ["pirate", "pirate", "poet"]
