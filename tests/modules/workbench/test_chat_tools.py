"""The installation's MCP servers as the tools of an ``llm_providers`` chat (``chat_tools.py``):
names ``<code>__<tool>``, the server's schemas, the answer's text for the model, the server's
instructions; a refusal of the tool, the server or the protocol is a result with an error, not an
exception; every connection carries the chat's session key.

The servers are in-memory FastMCP ones: ``client_factory`` replaces the HTTP client, the tests need
no network.
"""

from __future__ import annotations

import json

import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.auth.bearer import BearerAuth
from fastmcp.exceptions import ToolError

from src.core.config import Config
from src.core.mcp_headers import MCP_SESSION_HEADER
from src.modules.llm_providers.tools.base import Tool, server_code_of
from src.modules.workbench.chat_tools import (
    InstallationMcpTools,
    McpTarget,
    http_client,
    open_tools,
    own_targets,
)

pytestmark = pytest.mark.pure


def _kit() -> FastMCP:
    mcp = FastMCP(name="kit", instructions="Kit: echo, refuse, crash, card.")

    @mcp.tool
    def echo(text: str, times: int = 1) -> str:
        """Repeat the text."""
        return text * times

    @mcp.tool
    def refuse(reason: str) -> str:
        """Always refuses."""
        raise ToolError(f"refused: {reason}")

    @mcp.tool
    def crash() -> str:
        """Fails inside."""
        raise RuntimeError("disk on fire")

    @mcp.tool
    def card(code: str) -> dict:
        """A structured answer."""
        return {"code": code, "name": "Кот"}

    return mcp


def _factory(servers: dict[str, FastMCP], opened: list[McpTarget] | None = None):
    def build(target: McpTarget) -> Client:
        if opened is not None:
            opened.append(target)
        if target.code not in servers:
            raise ConnectionRefusedError("[Errno 111] Connection refused")
        return Client(servers[target.code])

    return build


def _target(code: str) -> McpTarget:
    return McpTarget(code=code, url=f"http://127.0.0.1:1/mcp/{code}/")


async def test_tools_are_named_by_their_server_and_keep_its_schema_and_instructions():
    async with open_tools([_target("kit")], client_factory=_factory({"kit": _kit()})) as box:
        tools = box.tools
        server = box.servers[0]

    assert list(tools) == ["kit__echo", "kit__refuse", "kit__crash", "kit__card"]
    echo = tools["kit__echo"]
    assert isinstance(echo, Tool)
    assert echo.description == "Repeat the text."
    assert set(echo.input_schema["properties"]) == {"text", "times"}
    assert echo.input_schema["required"] == ["text"]
    assert server.code == "kit"
    assert server.instructions == "Kit: echo, refuse, crash, card."
    assert server.error is None


async def test_a_server_without_instructions_gives_none():
    async with open_tools([_target("bare")], client_factory=_factory({"bare": FastMCP(name="bare")})) as box:
        assert box.servers[0].instructions is None


async def test_a_call_gives_the_model_the_tools_text():
    async with open_tools([_target("kit")], client_factory=_factory({"kit": _kit()})) as box:
        result = await box.tools["kit__echo"].call({"text": "ab", "times": 2})

    assert result.content == "abab"
    assert result.is_error is False
    assert result.duration_ms is not None and result.duration_ms >= 0


async def test_a_structured_answer_reaches_the_model_as_json_text():
    async with open_tools([_target("kit")], client_factory=_factory({"kit": _kit()})) as box:
        result = await box.tools["kit__card"].call({"code": "VAE@1A2B3C4D5E"})

    assert result.is_error is False
    assert json.loads(result.content) == {"code": "VAE@1A2B3C4D5E", "name": "Кот"}


async def test_a_refusal_of_the_tool_is_an_error_result_with_its_text():
    async with open_tools([_target("kit")], client_factory=_factory({"kit": _kit()})) as box:
        result = await box.tools["kit__refuse"].call({"reason": "no such model"})

    assert result.is_error is True
    assert "refused: no such model" in result.content


async def test_a_crash_inside_the_tool_is_an_error_result():
    async with open_tools([_target("kit")], client_factory=_factory({"kit": _kit()})) as box:
        result = await box.tools["kit__crash"].call({})

    assert result.is_error is True
    assert result.content


async def test_arguments_the_schema_refuses_are_an_error_result():
    async with open_tools([_target("kit")], client_factory=_factory({"kit": _kit()})) as box:
        result = await box.tools["kit__echo"].call({"times": "many"})

    assert result.is_error is True


async def test_a_server_that_cannot_be_reached_is_named_and_the_others_still_work():
    targets = [_target("dead"), _target("kit")]
    async with open_tools(targets, client_factory=_factory({"kit": _kit()})) as box:
        dead, kit = box.servers
        result = await box.tools["kit__echo"].call({"text": "x"})

    assert dead.code == "dead"
    assert dead.tools == []
    assert "ConnectionRefusedError" in (dead.error or "")
    assert kit.error is None
    assert list(box.tools) == ["kit__echo", "kit__refuse", "kit__crash", "kit__card"]
    assert result.content == "x"


async def test_a_call_after_the_turn_closed_its_connections_is_an_error_result():
    async with open_tools([_target("kit")], client_factory=_factory({"kit": _kit()})) as box:
        echo = box.tools["kit__echo"]

    result = await echo.call({"text": "late"})

    assert result.is_error is True
    assert result.content


def test_own_servers_are_reached_on_the_backend_with_the_token_and_the_session_key():
    config = Config(server_host="0.0.0.0", server_port=22240, mcp_token="secret")

    targets = own_targets(config, ["workbench", "research"], session_key="llm_providers-chat-7")

    assert targets == [
        McpTarget(
            code="research",
            url="http://127.0.0.1:22240/mcp/research/",
            token="secret",
            session_key="llm_providers-chat-7",
        ),
        McpTarget(
            code="workbench",
            url="http://127.0.0.1:22240/mcp/workbench/",
            token="secret",
            session_key="llm_providers-chat-7",
        ),
    ]


def test_an_empty_installation_token_sends_no_token():
    config = Config(server_host="127.0.0.1", server_port=22240, mcp_token="")

    assert own_targets(config, ["workbench"], session_key="k")[0].token is None


def test_the_http_client_carries_the_token_as_a_bearer_and_the_session_key_as_a_header():
    target = McpTarget(
        code="workbench",
        url="http://127.0.0.1:22240/mcp/workbench/",
        token="secret",
        session_key="llm_providers-chat-7",
    )

    client = http_client(target)

    assert client.transport.url == target.url
    assert isinstance(client.transport.auth, BearerAuth)
    assert client.transport.auth.token.get_secret_value() == "secret"
    assert client.transport.headers == {MCP_SESSION_HEADER: "llm_providers-chat-7"}


def test_a_target_without_a_token_or_a_key_sends_neither():
    client = http_client(McpTarget(code="workbench", url="http://127.0.0.1:22240/mcp/workbench/"))

    assert client.transport.auth is None
    assert not client.transport.headers


async def test_the_source_opens_the_codes_asked_under_the_key_given():
    opened: list[McpTarget] = []
    config = Config(server_host="127.0.0.1", server_port=22240, mcp_token="secret")
    source = InstallationMcpTools(config, client_factory=_factory({"kit": _kit()}, opened))

    async with source.open(["kit", "gone"], session_key="llm_providers-chat-3") as box:
        codes = [server.code for server in box.servers]

    assert codes == ["gone", "kit"]
    assert [(target.code, target.session_key, target.token) for target in opened] == [
        ("gone", "llm_providers-chat-3", "secret"),
        ("kit", "llm_providers-chat-3", "secret"),
    ]


def test_configure_gives_the_chats_the_installation_servers_as_their_tools(monkeypatch):
    """``workbench`` is the module that may hold an MCP client, so it registers the chats' tool
    source; the module's other registrations are stubbed to keep the global registries as they
    were."""
    from fastapi import FastAPI

    from src.modules.llm_providers.tools.source import reset_tool_source, tool_source
    from src.modules.workbench import module as workbench_module

    monkeypatch.setattr(workbench_module, "register_type", lambda kind: None)
    monkeypatch.setattr(workbench_module, "register_upload_answer", lambda answer: None)
    reset_tool_source()
    try:
        workbench_module.WorkbenchModule().configure(FastAPI(), Config(server_port=22240, mcp_token="t"))

        assert isinstance(tool_source(), InstallationMcpTools)
    finally:
        reset_tool_source()


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("workbench__task_get", "workbench"),
        ("workbench__content__odd", "workbench"),
        ("task_get", None),
        ("__task_get", None),
        ("workbench__", None),
    ],
)
def test_the_server_of_a_tool_is_read_from_its_name(name, code):
    assert server_code_of(name) == code
