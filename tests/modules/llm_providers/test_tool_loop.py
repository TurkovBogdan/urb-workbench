"""The tool loop of a chat turn: the model → its calls one by one → the results into the journal →
the model again.

The provider is scripted: it gives prepared answers and remembers the requests. The tools are
plain Python ones satisfying the ``Tool`` contract, in a ``ToolBox`` as the registered source
hands it to a turn — the connection to real MCP servers is ``workbench``'s and is tested there
(``tests/modules/workbench/test_chat_tools.py``).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from src.modules.llm_providers.client import llm_client
from src.modules.llm_providers.constants import (
    COMPLETION_STATUS_ERROR,
    COMPLETION_STATUS_OK,
    FINISH_STOP,
    FINISH_TOOL_USE,
    KIND_TEXT,
    KIND_TOOL_USE,
    TURN_STOPPED_LIMIT,
)
from src.modules.llm_providers.crud.completion import completion_list_by_session
from src.modules.llm_providers.crud.session import session_merge_meta
from src.modules.llm_providers.crud.tool_result import tool_results_by_session
from src.modules.llm_providers.providers.base import (
    CONTENT_TOOL_RESULT,
    ContentBlock,
    LlmRequest,
    LlmResponse,
    UsageStats,
)
from src.modules.llm_providers.services import tool_calls
from src.modules.llm_providers.services.sessions import chat_open, chat_turn
from src.modules.llm_providers.tools.base import ServerTools, Tool, ToolBox, ToolResult, tool_name

pytestmark = pytest.mark.db

PROVIDER = "scripted"


class ScriptedProvider:
    """Gives the answers in turn; ``before`` — what to do before an answer (the person changes the
    chat)."""

    name = PROVIDER

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []
        self.answers: list[LlmResponse | BaseException] = []
        self.before: dict[int, Any] = {}

    async def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        hook = self.before.get(len(self.requests))
        if hook is not None:
            await hook()
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    async def list_models(self) -> list:
        return []

    async def check_local(self) -> bool:
        return True


@pytest.fixture
def scripted():
    provider = ScriptedProvider()
    llm_client.register_provider(provider)
    yield provider
    llm_client._providers.pop(PROVIDER, None)


def _text(text: str) -> LlmResponse:
    return LlmResponse(
        provider=PROVIDER,
        model="m",
        blocks=[ContentBlock(type=KIND_TEXT, text=text)],
        finish_reason=FINISH_STOP,
        usage=UsageStats(),
    )


def _calls(*calls: tuple[str, str, dict[str, Any]]) -> LlmResponse:
    return LlmResponse(
        provider=PROVIDER,
        model="m",
        blocks=[
            ContentBlock(type=KIND_TOOL_USE, tool_call_id=call_id, tool_name=name, tool_input=args)
            for call_id, name, args in calls
        ],
        finish_reason=FINISH_TOOL_USE,
        usage=UsageStats(),
    )


class _Tool:
    def __init__(self, server: str, remote: str, run: Callable[[dict[str, Any]], Awaitable[ToolResult]]) -> None:
        self.name = tool_name(server, remote)
        self.description = f"{remote} of {server}"
        self.input_schema: dict[str, Any] = {"type": "object"}
        self._run = run

    async def call(self, args: dict[str, Any]) -> ToolResult:
        return await self._run(args)


class Kit:
    """A server's tools that remember what was called and in which order."""

    def __init__(self, code: str = "kit") -> None:
        self.code = code
        self.log: list[str] = []

    def _tools(self) -> list[Tool]:
        async def echo(args: dict[str, Any]) -> ToolResult:
            self.log.append(f"echo:{args['text']}")
            return ToolResult(args["text"], duration_ms=1)

        async def refuse(args: dict[str, Any]) -> ToolResult:
            self.log.append(f"refuse:{args['reason']}")
            return ToolResult(f"refused: {args['reason']}", is_error=True, duration_ms=1)

        async def slow(args: dict[str, Any]) -> ToolResult:
            self.log.append(f"{args['name']}-start")
            await asyncio.sleep(args["seconds"])
            self.log.append(f"{args['name']}-end")
            return ToolResult(args["name"], duration_ms=1)

        async def crash(args: dict[str, Any]) -> ToolResult:
            self.log.append("crash")
            raise RuntimeError("disk on fire")

        return [
            _Tool(self.code, "echo", echo),
            _Tool(self.code, "refuse", refuse),
            _Tool(self.code, "slow", slow),
            _Tool(self.code, "crash", crash),
        ]

    def server(self) -> ServerTools:
        return ServerTools(
            code=self.code, tools=self._tools(), instructions=f"{self.code} server: echo, refuse, slow."
        )


def _box(*kits: Kit) -> ToolBox:
    return ToolBox([kit.server() for kit in kits])


@pytest.fixture
def kit() -> Kit:
    return Kit()


async def _chat(*servers: str):
    return await chat_open("t", provider=PROVIDER, model="m", mcp_servers=list(servers))


async def test_a_chat_without_servers_answers_in_one_call(db, scripted):
    scripted.answers = [_text("hello")]
    session = await _chat()

    result = await chat_turn(session.id, "hi", model="m", provider=PROVIDER)

    assert (result.response.text, result.iterations, result.stopped) == ("hello", 1, None)
    assert scripted.requests[0].tools == []


async def test_a_call_then_text_runs_the_tool_and_replays_its_result(db, scripted, kit):
    scripted.answers = [_calls(("c-1", "kit__echo", {"text": "привет"})), _text("done")]
    session = await _chat("kit")

    result = await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    assert (result.response.text, result.iterations, result.stopped) == ("done", 2, None)
    assert kit.log == ["echo:привет"]
    first, second = scripted.requests
    assert [tool.name for tool in first.tools] == ["kit__echo", "kit__refuse", "kit__slow", "kit__crash"]
    assert "kit__" in (first.system or "") and "kit server: echo, refuse, slow." in (first.system or "")
    answer = second.messages[-1]
    assert [(b.type, b.tool_call_id, b.text, b.tool_result_is_error) for b in answer.blocks] == [
        (CONTENT_TOOL_RESULT, "c-1", "привет", False)
    ]
    (stored,) = (await tool_results_by_session(session.id)).values()
    assert (stored.content, stored.is_error) == ("привет", False)
    assert stored.duration_ms is not None


async def test_the_limit_stops_the_turn_after_running_the_last_calls(db, scripted, kit, monkeypatch):
    monkeypatch.setattr(llm_client, "agent_max_iterations", 2)
    scripted.answers = [
        _calls(("c-1", "kit__echo", {"text": "one"})),
        _calls(("c-2", "kit__echo", {"text": "two"})),
    ]
    session = await _chat("kit")

    result = await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    assert (result.iterations, result.stopped) == (2, TURN_STOPPED_LIMIT)
    assert result.response.finish_reason == FINISH_TOOL_USE
    assert len(scripted.requests) == 2
    assert kit.log == ["echo:one", "echo:two"]
    assert sorted(row.content for row in (await tool_results_by_session(session.id)).values()) == ["one", "two"]


async def test_a_tool_error_goes_back_to_the_model_with_its_flag(db, scripted, kit):
    scripted.answers = [_calls(("c-1", "kit__refuse", {"reason": "no such model"})), _text("sorry")]
    session = await _chat("kit")

    await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    (stored,) = (await tool_results_by_session(session.id)).values()
    assert stored.is_error is True
    assert stored.content == "refused: no such model"
    (answer,) = scripted.requests[1].messages[-1].blocks
    assert answer.tool_result_is_error is True


async def test_a_tool_that_raises_is_an_error_result_not_a_broken_turn(db, scripted, kit):
    scripted.answers = [_calls(("c-1", "kit__crash", {})), _text("noted")]
    session = await _chat("kit")

    result = await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    assert result.response.text == "noted"
    (stored,) = (await tool_results_by_session(session.id)).values()
    assert stored.is_error is True
    assert stored.content == "RuntimeError: disk on fire"


async def test_a_failure_mid_loop_keeps_what_ran_before_it(db, scripted, kit):
    scripted.answers = [_calls(("c-1", "kit__echo", {"text": "one"})), RuntimeError("provider down")]
    session = await _chat("kit")

    with pytest.raises(RuntimeError, match="provider down"):
        await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    completions = await completion_list_by_session(session.id)
    # The message is turn 0, the tool call turn 1; the refusal stands on turn 2, after the step
    # with the tool.
    assert [(row.status, row.turn_index) for row in completions] == [
        (COMPLETION_STATUS_OK, 1),
        (COMPLETION_STATUS_ERROR, 2),
    ]
    assert [row.content for row in (await tool_results_by_session(session.id)).values()] == ["one"]


async def test_calls_of_one_answer_run_one_by_one_in_the_models_order(db, scripted, kit):
    scripted.answers = [
        _calls(
            ("c-b", "kit__slow", {"name": "b", "seconds": 0.05}),
            ("c-a", "kit__slow", {"name": "a", "seconds": 0}),
        ),
        _text("done"),
    ]
    session = await _chat("kit")

    await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    assert kit.log == ["b-start", "b-end", "a-start", "a-end"]
    answers = scripted.requests[1].messages[-1].blocks
    assert [(block.tool_call_id, block.text) for block in answers] == [("c-b", "b"), ("c-a", "a")]


async def test_a_server_turned_off_in_the_chat_is_not_offered_and_its_calls_are_refused(db, scripted, kit):
    spare = Kit("spare")
    scripted.answers = [_calls(("c-1", "spare__echo", {"text": "x"})), _text("ok")]
    session = await _chat("kit")

    await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit, spare))

    assert [tool.name for tool in scripted.requests[0].tools] == [
        "kit__echo",
        "kit__refuse",
        "kit__slow",
        "kit__crash",
    ]
    assert "spare server" not in (scripted.requests[0].system or "")
    assert spare.log == []
    (stored,) = (await tool_results_by_session(session.id)).values()
    assert stored.is_error is True


async def test_a_call_to_a_tool_its_server_does_not_have_is_refused(db, scripted, kit):
    scripted.answers = [_calls(("c-1", "kit__vanished", {})), _text("ok")]
    session = await _chat("kit")

    await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    assert kit.log == []
    (stored,) = (await tool_results_by_session(session.id)).values()
    assert (stored.is_error, stored.duration_ms) == (True, 0)


async def test_a_server_turned_off_while_the_model_thinks_is_not_run(db, scripted, kit):
    scripted.answers = [_calls(("c-1", "kit__echo", {"text": "late"})), _text("ok")]
    session = await _chat("kit")

    async def turn_it_off() -> None:
        await session_merge_meta(session.id, {"mcp_servers": []})

    scripted.before[1] = turn_it_off

    await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    assert kit.log == []
    (stored,) = (await tool_results_by_session(session.id)).values()
    assert stored.is_error is True
    assert scripted.requests[1].tools == []


class _Recorder:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def info(self, message: str, *args: Any) -> None:
        self.lines.append(message % args)

    def warning(self, message: str, *args: Any) -> None:
        self.lines.append(message % args)


async def test_every_call_leaves_a_log_line(db, scripted, kit, monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr(tool_calls, "_LOG", recorder)
    scripted.answers = [
        _calls(("c-1", "kit__echo", {"text": "один"}), ("c-2", "kit__refuse", {"reason": "нет"})),
        _text("done"),
    ]
    session = await _chat("kit")

    await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    assert len(recorder.lines) == 2
    echo, refuse = recorder.lines
    assert f"session={session.id}" in echo and "tool=kit__echo" in echo
    assert '{"text": "один"}' in echo and " ok " in echo
    assert "tool=kit__refuse" in refuse and "err=" in refuse and "refused: нет" in refuse


async def test_a_long_argument_is_clipped_in_the_log_but_whole_in_the_journal(db, scripted, kit, monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr(tool_calls, "_LOG", recorder)
    long_text = "x" * 500
    scripted.answers = [_calls(("c-1", "kit__echo", {"text": long_text})), _text("done")]
    session = await _chat("kit")

    await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=_box(kit))

    (line,) = recorder.lines
    assert "…" in line and long_text not in line
    (stored,) = (await tool_results_by_session(session.id)).values()
    assert stored.content == long_text


async def test_a_server_that_did_not_connect_is_logged_and_the_turn_goes_on(db, scripted, monkeypatch):
    recorder = _Recorder()
    monkeypatch.setattr(tool_calls, "_LOG", recorder)
    scripted.answers = [_text("without tools")]
    session = await _chat("gone")
    box = ToolBox([ServerTools(code="gone", error="ConnectionRefusedError: [Errno 111] Connection refused")])

    result = await chat_turn(session.id, "go", model="m", provider=PROVIDER, tools=box)

    assert result.response.text == "without tools"
    assert scripted.requests[0].tools == []
    assert len(recorder.lines) == 1 and "server=gone unavailable" in recorder.lines[0]
