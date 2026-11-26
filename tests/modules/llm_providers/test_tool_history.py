"""Replaying a turn with tool calls, and the journal of their results.

A model turn with calls is replayed together with the results: it is followed by a message of
``tool_result`` blocks in call order, and the provider gets exactly the shape xAI took live. A call
without a recorded result — the turn broke off — is replayed with an error result instead of
closing the chat.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError

from src.core.database import write_scope
from src.modules.llm_providers.client import block_content
from src.modules.llm_providers.constants import (
    KIND_TEXT,
    KIND_TOOL_USE,
    ROLE_ASSISTANT,
    ROLE_USER,
    SESSION_TYPE_CHAT,
)
from src.modules.llm_providers.crud.session import session_create, session_delete_by_id
from src.modules.llm_providers.crud.tool_result import tool_result_add, tool_results_by_session
from src.modules.llm_providers.models import LlmProvidersBlock, LlmProvidersBlockToolResult
from src.modules.llm_providers.providers.base import CONTENT_TOOL_RESULT, LlmRequest
from src.modules.llm_providers.providers.xai import build_params, parse_response
from src.modules.llm_providers.services.sessions import history_messages
from src.modules.llm_providers.tools.base import ToolResult
from tests.modules.llm_providers.conftest import xai_payload


def _block(block_id: int, turn: int, role: str, content: dict[str, Any], position: int = 0) -> LlmProvidersBlock:
    kind = content["type"]
    return LlmProvidersBlock(
        id=block_id,
        session_id=1,
        turn_index=turn,
        role=role,
        kind=kind,
        content=content,
        position=position,
        tool_call_id=content.get("id") if kind == KIND_TOOL_USE else None,
        tool_name=content.get("name") if kind == KIND_TOOL_USE else None,
    )


def _text(block_id: int, turn: int, role: str, text: str) -> LlmProvidersBlock:
    return _block(block_id, turn, role, {"type": KIND_TEXT, "text": text})


def _call(block_id: int, turn: int, call_id: str, position: int, name: str = "kit__echo") -> LlmProvidersBlock:
    content = {"type": KIND_TOOL_USE, "id": call_id, "name": name, "input": {"text": call_id}}
    return _block(block_id, turn, ROLE_ASSISTANT, content, position)


def _result(block_id: int, content: str, *, is_error: bool = False) -> LlmProvidersBlockToolResult:
    return LlmProvidersBlockToolResult(block_id=block_id, content=content, is_error=is_error)


@pytest.mark.pure
def test_a_tool_turn_from_the_journal_replays_in_the_shape_xai_accepted_live():
    answer = parse_response(xai_payload("tool_call"))
    blocks = [_text(1, 0, ROLE_USER, "Weather in Paris?")]
    blocks += [
        LlmProvidersBlock(
            id=10 + position,
            session_id=1,
            completion_id=7,
            turn_index=1,
            role=ROLE_ASSISTANT,
            kind=block.type,
            content=block_content(block),
            position=position,
            tool_call_id=block.tool_call_id or None,
            tool_name=block.tool_name or None,
        )
        for position, block in enumerate(answer.blocks)
    ]
    call = next(block for block in blocks if block.kind == KIND_TOOL_USE)

    _, messages = history_messages(blocks, results={call.id: _result(call.id, "18C")})
    items = build_params(LlmRequest(model="grok-4.3", messages=messages)).to_payload()["input"]

    call_id = "call-9fe6bfac-9611-4691-9c16-0bd195f0344c-0"
    assert items[0] == {"role": "user", "content": "Weather in Paris?"}
    assert items[1]["type"] == "reasoning"
    assert items[1]["encrypted_content"] == answer.blocks[0].signature
    assert items[2] == {
        "type": "function_call",
        "call_id": call_id,
        "name": "get_weather",
        "arguments": '{"city": "Paris"}',
    }
    assert items[3] == {"type": "function_call_output", "call_id": call_id, "output": "18C"}
    assert len(items) == 4


@pytest.mark.pure
def test_calls_are_answered_in_their_order_and_an_error_keeps_its_flag():
    blocks = [
        _text(1, 0, ROLE_USER, "go"),
        _text(2, 1, ROLE_ASSISTANT, "two calls"),
        _call(3, 1, "c-b", position=1),
        _call(4, 1, "c-a", position=2),
    ]
    results = {3: _result(3, "refused: no", is_error=True), 4: _result(4, "a")}

    _, messages = history_messages(blocks, results=results)

    assert [message.role for message in messages] == [ROLE_USER, ROLE_ASSISTANT, ROLE_USER]
    answer = messages[2].blocks
    assert [block.type for block in answer] == [CONTENT_TOOL_RESULT, CONTENT_TOOL_RESULT]
    assert [(block.tool_call_id, block.text, block.tool_result_is_error) for block in answer] == [
        ("c-b", "refused: no", True),
        ("c-a", "a", False),
    ]
    calls = [block for block in messages[1].blocks if block.type == KIND_TOOL_USE]
    assert [(call.tool_call_id, call.tool_name, call.tool_input) for call in calls] == [
        ("c-b", "kit__echo", {"text": "c-b"}),
        ("c-a", "kit__echo", {"text": "c-a"}),
    ]


@pytest.mark.pure
def test_a_call_without_a_result_is_replayed_as_an_error_result():
    blocks = [_text(1, 0, ROLE_USER, "go"), _call(2, 1, "c-1", position=0), _call(3, 1, "c-2", position=1)]

    _, messages = history_messages(blocks, results={2: _result(2, "done")})

    first, second = messages[2].blocks
    assert (first.text, first.tool_result_is_error) == ("done", False)
    assert second.tool_call_id == "c-2"
    assert second.tool_result_is_error is True
    assert second.text


@pytest.mark.pure
def test_every_tool_turn_is_followed_by_its_own_results_before_the_next_turn():
    blocks = [
        _text(1, 0, ROLE_USER, "go"),
        _call(2, 1, "c-1", position=0),
        _call(3, 2, "c-2", position=0),
        _text(4, 3, ROLE_ASSISTANT, "done"),
        _text(5, 4, ROLE_USER, "thanks"),
    ]
    results = {2: _result(2, "one"), 3: _result(3, "two")}

    _, messages = history_messages(blocks, results=results)

    assert [message.role for message in messages] == [
        ROLE_USER,
        ROLE_ASSISTANT,
        ROLE_USER,
        ROLE_ASSISTANT,
        ROLE_USER,
        ROLE_ASSISTANT,
        ROLE_USER,
    ]
    assert [block.tool_call_id for block in messages[2].blocks] == ["c-1"]
    assert [block.tool_call_id for block in messages[4].blocks] == ["c-2"]
    assert messages[5].blocks[0].text == "done"
    assert messages[6].blocks[0].text == "thanks"


@pytest.mark.pure
def test_a_dialogue_without_calls_gets_no_results_message():
    blocks = [_text(1, 0, ROLE_USER, "hi"), _text(2, 1, ROLE_ASSISTANT, "hello")]

    _, messages = history_messages(blocks)

    assert [message.role for message in messages] == [ROLE_USER, ROLE_ASSISTANT]


async def _call_block(session_id: int, call_id: str) -> int:
    async with write_scope() as s:
        row = LlmProvidersBlock(
            session_id=session_id,
            turn_index=1,
            role=ROLE_ASSISTANT,
            kind=KIND_TOOL_USE,
            content={"type": KIND_TOOL_USE, "id": call_id, "name": "kit__echo", "input": {}},
            position=0,
            tool_call_id=call_id,
            tool_name="kit__echo",
        )
        s.add(row)
        await s.flush()
        return row.id


@pytest.mark.db
async def test_results_are_kept_per_call_and_read_by_their_session(db):
    first = await session_create(type_=SESSION_TYPE_CHAT, title="a", meta={})
    second = await session_create(type_=SESSION_TYPE_CHAT, title="b", meta={})
    mine = await _call_block(first.id, "c-1")
    theirs = await _call_block(second.id, "c-2")

    await tool_result_add(mine, ToolResult("ok", duration_ms=12))
    await tool_result_add(theirs, ToolResult("refused", is_error=True, duration_ms=3))

    results = await tool_results_by_session(first.id)
    assert list(results) == [mine]
    row = results[mine]
    assert (row.content, row.is_error, row.duration_ms) == ("ok", False, 12)
    assert (await tool_results_by_session(second.id))[theirs].is_error is True


@pytest.mark.db
async def test_a_call_takes_one_result(db):
    session = await session_create(type_=SESSION_TYPE_CHAT, title="a", meta={})
    call = await _call_block(session.id, "c-1")
    await tool_result_add(call, ToolResult("first"))

    with pytest.raises(IntegrityError):
        await tool_result_add(call, ToolResult("second"))


@pytest.mark.db
async def test_deleting_the_chat_takes_the_results_along(db):
    session = await session_create(type_=SESSION_TYPE_CHAT, title="a", meta={})
    call = await _call_block(session.id, "c-1")
    await tool_result_add(call, ToolResult("ok"))

    assert await session_delete_by_id(session.id)

    assert await tool_results_by_session(session.id) == {}
    async with write_scope() as s:
        assert await s.get(LlmProvidersBlockToolResult, 1) is None
