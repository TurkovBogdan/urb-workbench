"""``LlmClient`` and a dialogue turn on in-memory SQLite: what lands in the journal, and how.

The network is replaced at ``XaiConnector.responses`` — everything above it is real, the opening
of the ``core_connectors`` access record included: it decides whether a call reaches the network.
"""

from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from src.modules.core_connectors import service as connectors
from src.modules.core_connectors.errors import AccessNotConfigured, ConnectorDisabled
from src.modules.llm_providers.client import LlmClient, llm_client
from src.modules.llm_providers.constants import (
    COMPLETION_STATUS_ERROR,
    COMPLETION_STATUS_OK,
    ERROR_TYPE_AUTH,
    ERROR_TYPE_NOT_CONFIGURED,
    KIND_REASONING,
    KIND_TEXT,
    PROVIDER_XAI,
    ROLE_ASSISTANT,
    ROLE_USER,
)
from src.modules.llm_providers.crud.block import block_list_by_session
from src.modules.llm_providers.crud.completion import completion_list_by_session
from src.modules.llm_providers.providers.base import (
    ContentBlock,
    LlmRequest,
    Message,
    OutputSchema,
    StructuredOutputValidationError,
)
from src.modules.llm_providers.providers.xai import XaiProvider
from src.modules.llm_providers.services.images import ImageLimits
from src.modules.llm_providers.services.sessions import chat_open, chat_turn
from tests.modules.llm_providers.conftest import xai_payload

pytestmark = pytest.mark.db


def _client() -> LlmClient:
    client = LlmClient(max_concurrent=2)
    client.register_provider(XaiProvider())
    return client


def _hello() -> LlmRequest:
    return LlmRequest(
        model="grok-4.3",
        messages=[Message(role=ROLE_USER, blocks=[ContentBlock(type=KIND_TEXT, text="hi")])],
    )


def _status_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.x.ai/v1/responses")
    return httpx.HTTPStatusError(
        str(status), request=request, response=httpx.Response(status, request=request)
    )


async def test_success_writes_one_completion_and_its_blocks(xai_access, xai_answers):
    xai_answers(xai_payload("text"))
    session = await chat_open("t")

    result = await _client().complete(_hello(), session_id=session.id, provider_name=PROVIDER_XAI)

    completions = await completion_list_by_session(session.id)
    blocks = await block_list_by_session(session.id)
    assert [c.id for c in completions] == [result.completion_id]
    assert completions[0].status == COMPLETION_STATUS_OK
    assert completions[0].model == "grok-4.3"
    assert completions[0].usage["cost_usd"] == pytest.approx(0.0005581)
    assert completions[0].provider_response_id == "bb6b680c-c782-977c-89ef-a28249a22e61"
    assert [(b.kind, b.position, b.completion_id) for b in blocks] == [
        (KIND_REASONING, 0, result.completion_id),
        (KIND_TEXT, 1, result.completion_id),
    ]
    assert {b.role for b in blocks} == {ROLE_ASSISTANT}
    assert [b.id for b in blocks] == result.block_ids


async def test_provider_refusal_is_journaled_without_blocks_and_reraised(xai_access, xai_answers):
    xai_answers(_status_error(401))
    session = await chat_open()

    with pytest.raises(httpx.HTTPStatusError):
        await _client().complete(_hello(), session_id=session.id, provider_name=PROVIDER_XAI)

    [completion] = await completion_list_by_session(session.id)
    assert completion.status == COMPLETION_STATUS_ERROR
    assert completion.error_type == ERROR_TYPE_AUTH
    assert completion.model == "grok-4.3"
    assert await block_list_by_session(session.id) == []


async def test_missing_access_refuses_by_name_before_the_network(db, xai_answers):
    sent = xai_answers()
    session = await chat_open()

    with pytest.raises(AccessNotConfigured):
        await _client().complete(_hello(), session_id=session.id, provider_name=PROVIDER_XAI)

    [completion] = await completion_list_by_session(session.id)
    assert completion.error_type == ERROR_TYPE_NOT_CONFIGURED
    assert sent == []


async def test_disabled_access_refuses_by_name(xai_access, xai_answers):
    sent = xai_answers()
    await connectors.update_access(xai_access.id, enabled=False)
    session = await chat_open()

    with pytest.raises(ConnectorDisabled):
        await _client().complete(_hello(), session_id=session.id, provider_name=PROVIDER_XAI)

    assert sent == []


async def test_key_change_is_seen_by_the_next_call_without_restart(xai_access, monkeypatch):
    """The provider holds no key — the record is opened on every call."""
    from src.modules.core_connectors.connectors.xai import XaiConnector

    keys: list[str] = []

    async def responses(self, params):
        keys.append(self.access.require("api_key"))
        return xai_payload("text")

    monkeypatch.setattr(XaiConnector, "responses", responses)
    client = _client()
    session = await chat_open()

    await client.complete(_hello(), session_id=session.id, provider_name=PROVIDER_XAI)
    await connectors.update_access(xai_access.id, values={"api_key": "xai-rotated"})
    await client.complete(_hello(), session_id=session.id, provider_name=PROVIDER_XAI)

    assert keys == ["xai-test", "xai-rotated"]


async def test_structured_output_that_breaks_the_schema_is_an_error(xai_access, xai_answers):
    xai_answers(xai_payload("structured"))
    session = await chat_open()
    request = _hello()
    request.output_schema = OutputSchema(
        name="n",
        schema={
            "type": "object",
            "properties": {"population": {"type": "integer"}},
            "required": ["population"],
        },
    )

    with pytest.raises(StructuredOutputValidationError):
        await _client().complete(request, session_id=session.id, provider_name=PROVIDER_XAI)

    [completion] = await completion_list_by_session(session.id)
    assert completion.status == COMPLETION_STATUS_ERROR
    assert await block_list_by_session(session.id) == []


async def test_structured_output_matching_the_schema_passes(xai_access, xai_answers):
    xai_answers(xai_payload("structured"))
    session = await chat_open()
    request = _hello()
    request.output_schema = OutputSchema(
        name="capital",
        schema={
            "type": "object",
            "properties": {"city": {"type": "string"}, "country": {"type": "string"}},
            "required": ["city", "country"],
            "additionalProperties": False,
        },
    )

    result = await _client().complete(request, session_id=session.id, provider_name=PROVIDER_XAI)

    assert result.response.text == '{"city":"Paris","country":"France"}'


async def test_settings_fill_only_what_the_caller_left_empty(xai_access, xai_answers):
    sent = xai_answers(xai_payload("text"), xai_payload("text"))
    client = _client()
    client.apply_settings(
        SimpleNamespace(
            temperature=0.4,
            max_tokens=321,
            max_concurrent=3,
            agent_max_iterations=7,
            image_max_per_message=2,
            image_upload_max_mb=5,
            image_max_side=1024,
            image_max_mb=1.5,
        )
    )
    session = await chat_open()

    await client.complete(_hello(), session_id=session.id, provider_name=PROVIDER_XAI)
    own = _hello()
    own.temperature = 0.0
    own.max_tokens = 7
    await client.complete(own, session_id=session.id, provider_name=PROVIDER_XAI)

    assert (sent[0]["temperature"], sent[0]["max_output_tokens"]) == (0.4, 321)
    assert (sent[1]["temperature"], sent[1]["max_output_tokens"]) == (0.0, 7)
    assert client.image_limits == ImageLimits(
        max_per_message=2, upload_max_mb=5, max_side=1024, max_mb=1.5
    )
    assert client.agent_max_iterations == 7


async def test_unknown_provider_is_refused():
    with pytest.raises(ValueError, match="anthropic"):
        await _client().complete(_hello(), session_id=1, provider_name="anthropic")


async def test_module_client_has_xai_registered():
    assert llm_client.provider_names == [PROVIDER_XAI]


# ── a dialogue turn ─────────────────────────────────────────────────────


async def test_chat_turns_alternate_and_replay_the_history(xai_access, xai_answers):
    sent = xai_answers(xai_payload("text"), xai_payload("structured"))
    session = await chat_open()

    first = await chat_turn(session.id, "Say hello", model="grok-4.3", system="Be brief.")
    second = await chat_turn(session.id, "And the capital?", model="grok-4.3")

    blocks = await block_list_by_session(session.id)
    assert [(b.turn_index, b.role, b.kind) for b in blocks] == [
        (0, ROLE_USER, KIND_TEXT),
        (1, ROLE_ASSISTANT, KIND_REASONING),
        (1, ROLE_ASSISTANT, KIND_TEXT),
        (2, ROLE_USER, KIND_TEXT),
        (3, ROLE_ASSISTANT, KIND_REASONING),
        (3, ROLE_ASSISTANT, KIND_TEXT),
    ]
    assert (first.turn_index, second.turn_index) == (1, 3)
    assert sent[0]["instructions"] == "Be brief."
    # The first answer's reasoning came without encrypted_content — it does not enter the history.
    assert sent[1]["input"] == [
        {"role": "user", "content": "Say hello"},
        {"role": "assistant", "content": "Hello, Bogdan."},
        {"role": "user", "content": "And the capital?"},
    ]


async def test_failed_turn_keeps_the_human_line_and_the_next_turn_retries(
    xai_access, xai_answers
):
    """The person's message stays in the journal after a refusal — the next turn does not lose it."""
    sent = xai_answers(_status_error(503), xai_payload("text"))
    session = await chat_open()

    with pytest.raises(httpx.HTTPStatusError):
        await chat_turn(session.id, "first", model="grok-4.3")
    await chat_turn(session.id, "second", model="grok-4.3")

    assert sent[1]["input"] == [
        {"role": "user", "content": "first"},
        {"role": "user", "content": "second"},
    ]


async def test_a_completion_knows_its_turn_and_a_failure_the_turn_it_would_have_taken(
    xai_access, xai_answers
):
    """The timeline places a refusal by the call's ``turn_index``: a success has the turn of its
    blocks, a refusal the next free turn — the one an answer would have taken."""
    xai_answers(xai_payload("text"), _status_error(503))
    session = await chat_open()

    answered = await chat_turn(session.id, "first", model="grok-4.3")
    with pytest.raises(httpx.HTTPStatusError):
        await chat_turn(session.id, "second", model="grok-4.3")

    completions = await completion_list_by_session(session.id)
    assert [(c.status, c.turn_index) for c in completions] == [
        (COMPLETION_STATUS_OK, answered.turn_index),
        (COMPLETION_STATUS_ERROR, 3),
    ]
