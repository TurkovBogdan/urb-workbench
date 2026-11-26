"""The xAI provider without the network and without a database: building the request, parsing the
answers, classifying the refusals.

The answers are live (``fixtures/``). The shape of a replayed history was checked live the same
day: xAI takes ``input`` items without their ``id``, and the test holds exactly that shape.
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from src.modules.core_connectors.errors import AccessNotConfigured, ConnectorDisabled
from src.modules.llm_providers.constants import (
    ERROR_TYPE_AUTH,
    ERROR_TYPE_CONTEXT_LENGTH,
    ERROR_TYPE_NOT_CONFIGURED,
    ERROR_TYPE_OTHER,
    ERROR_TYPE_RATE_LIMIT,
    ERROR_TYPE_SERVER,
    ERROR_TYPE_TIMEOUT,
    FINISH_CONTENT_FILTER,
    FINISH_LENGTH,
    FINISH_STOP,
    FINISH_TOOL_USE,
    KIND_IMAGE,
    KIND_REASONING,
    KIND_TEXT,
    KIND_TOOL_USE,
)
from src.modules.llm_providers.providers.base import (
    CONTENT_TOOL_RESULT,
    ContentBlock,
    LlmRequest,
    Message,
    OutputSchema,
    ToolResultMsg,
    ToolSpec,
    UnsupportedRequest,
)
from src.modules.llm_providers.providers.xai import (
    build_params,
    classify_error,
    model_infos,
    parse_response,
)
from tests.modules.llm_providers.conftest import xai_payload

pytestmark = pytest.mark.pure

_WEATHER = ToolSpec(
    name="get_weather",
    description="Current weather in a city",
    input_schema={
        "type": "object",
        "properties": {"city": {"type": "string"}},
        "required": ["city"],
        "additionalProperties": False,
    },
)


def _status_error(status: int, body: str = "{}") -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.x.ai/v1/responses")
    response = httpx.Response(status, text=body, request=request)
    return httpx.HTTPStatusError("boom", request=request, response=response)


# ── parsing an answer ───────────────────────────────────────────────────


def test_text_answer_keeps_reasoning_before_text():
    response = parse_response(xai_payload("text"))

    assert [b.type for b in response.blocks] == [KIND_REASONING, KIND_TEXT]
    assert response.text == "Hello, Bogdan."
    assert response.blocks[0].thinking == "Preparing a brief greeting for Bogdan."
    assert response.finish_reason == FINISH_STOP
    assert response.model == "grok-4.3"
    assert response.provider_response_id == "bb6b680c-c782-977c-89ef-a28249a22e61"


def test_usage_excludes_cached_input_and_takes_the_billed_cost():
    """206 input tokens, 128 of them from the cache; 5 581 000 ticks = $0.0005581 (a tick is 1e-10
    USD)."""
    usage = parse_response(xai_payload("text")).usage

    assert usage.input_tokens == 78
    assert usage.cache_read_input_tokens == 128
    assert usage.output_tokens == 174
    assert usage.reasoning_tokens == 170
    assert usage.total_tokens == 380
    assert usage.cost_usd == pytest.approx(0.0005581)
    assert usage.raw["cost_in_usd_ticks"] == 5581000


def test_function_call_becomes_tool_use_with_parsed_arguments():
    response = parse_response(xai_payload("tool_call"))

    tool_uses = response.tool_uses
    assert len(tool_uses) == 1
    assert tool_uses[0].tool_name == "get_weather"
    assert tool_uses[0].tool_input == {"city": "Paris"}
    assert tool_uses[0].tool_call_id == "call-9fe6bfac-9611-4691-9c16-0bd195f0344c-0"
    assert response.finish_reason == FINISH_TOOL_USE


def test_reasoning_keeps_encrypted_content_as_signature():
    """Without it the reasoning cannot be replayed in the next step of the tool loop."""
    reasoning = parse_response(xai_payload("tool_call")).blocks[0]

    assert reasoning.type == KIND_REASONING
    assert reasoning.signature.startswith("7jWbNHIB")


def test_structured_answer_is_plain_json_text():
    response = parse_response(xai_payload("structured"))

    assert response.text == '{"city":"Paris","country":"France"}'


def test_malformed_arguments_are_kept_raw_not_dropped():
    raw = {
        "model": "grok-4.3",
        "status": "completed",
        "output": [
            {"type": "function_call", "call_id": "c1", "name": "f", "arguments": "{not json"}
        ],
    }

    assert parse_response(raw).tool_uses[0].tool_input == {"_raw": "{not json"}


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        ("max_output_tokens", FINISH_LENGTH),
        ("content_filter", FINISH_CONTENT_FILTER),
        ("something_new", "something_new"),
    ],
)
def test_incomplete_answer_says_why(reason, expected):
    raw = {"status": "incomplete", "incomplete_details": {"reason": reason}, "output": []}

    assert parse_response(raw).finish_reason == expected


def test_unrequested_server_side_items_are_skipped():
    raw = {
        "status": "completed",
        "output": [
            {"type": "web_search_call", "action": {"sources": []}},
            {"type": "message", "content": [{"type": "output_text", "text": "found"}]},
        ],
    }

    response = parse_response(raw)

    assert [b.type for b in response.blocks] == [KIND_TEXT]


def test_missing_cost_means_zero_not_a_crash():
    usage = parse_response({"status": "completed", "output": [], "usage": {}}).usage

    assert usage.cost_usd == 0.0
    assert usage.input_tokens == 0


# ── building a request ──────────────────────────────────────────────────


def test_replayed_tool_loop_matches_the_shape_xai_accepted_live():
    """A history from a parsed answer → exactly the shape that passed live on 2026-09-26."""
    answer = parse_response(xai_payload("tool_call"))
    request = LlmRequest(
        model="grok-4.3",
        messages=[
            Message(role="user", blocks=[ContentBlock(type=KIND_TEXT, text="Weather in Paris?")]),
            Message(role="assistant", blocks=answer.blocks),
        ],
        tool_results=[ToolResultMsg(tool_call_id=answer.tool_uses[0].tool_call_id, content="18C")],
        tools=[_WEATHER],
    )

    items = build_params(request).to_payload()["input"]

    assert items[0] == {"role": "user", "content": "Weather in Paris?"}
    assert items[1]["type"] == "reasoning"
    assert items[1]["encrypted_content"] == answer.blocks[0].signature
    assert items[2] == {
        "type": "function_call",
        "call_id": "call-9fe6bfac-9611-4691-9c16-0bd195f0344c-0",
        "name": "get_weather",
        "arguments": '{"city": "Paris"}',
    }
    assert items[3] == {
        "type": "function_call_output",
        "call_id": "call-9fe6bfac-9611-4691-9c16-0bd195f0344c-0",
        "output": "18C",
    }
    assert all("id" not in item for item in items)


def test_tool_result_blocks_inside_a_user_message_keep_their_order():
    request = LlmRequest(
        model="m",
        messages=[
            Message(
                role="user",
                blocks=[
                    ContentBlock(type=KIND_TEXT, text="before "),
                    ContentBlock(type=CONTENT_TOOL_RESULT, tool_call_id="c1", text="42"),
                    ContentBlock(type=KIND_TEXT, text="after"),
                ],
            )
        ],
    )

    items = build_params(request).to_payload()["input"]

    assert items == [
        {"role": "user", "content": "before "},
        {"type": "function_call_output", "call_id": "c1", "output": "42"},
        {"role": "user", "content": "after"},
    ]


def test_an_error_result_reaches_the_model_marked():
    """``function_call_output`` has no error flag — a tool's refusal goes with a mark in the text."""
    request = LlmRequest(
        model="m",
        messages=[
            Message(
                role="user",
                blocks=[
                    ContentBlock(
                        type=CONTENT_TOOL_RESULT,
                        tool_call_id="c1",
                        text="no such model",
                        tool_result_is_error=True,
                    ),
                    ContentBlock(type=CONTENT_TOOL_RESULT, tool_call_id="c2", text="42"),
                ],
            )
        ],
    )

    items = build_params(request).to_payload()["input"]

    assert items == [
        {"type": "function_call_output", "call_id": "c1", "output": "[tool error] no such model"},
        {"type": "function_call_output", "call_id": "c2", "output": "42"},
    ]


def test_images_turn_the_user_message_into_input_text_and_input_image_parts():
    request = LlmRequest(
        model="m",
        messages=[
            Message(role="user", blocks=[ContentBlock(type=KIND_TEXT, text="plain")]),
            Message(
                role="user",
                blocks=[
                    ContentBlock(type=KIND_TEXT, text="what is it?"),
                    ContentBlock(type=KIND_IMAGE, media_type="image/png", data="AAA"),
                    ContentBlock(type=KIND_IMAGE, media_type="image/jpeg", data="BBB"),
                ],
            ),
            Message(
                role="user",
                blocks=[ContentBlock(type=KIND_IMAGE, media_type="image/png", data="CCC")],
            ),
        ],
    )

    items = build_params(request).to_payload()["input"]

    assert items == [
        {"role": "user", "content": "plain"},
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": "what is it?"},
                {"type": "input_image", "image_url": "data:image/png;base64,AAA", "detail": "high"},
                {"type": "input_image", "image_url": "data:image/jpeg;base64,BBB", "detail": "high"},
            ],
        },
        {
            "role": "user",
            "content": [
                {"type": "input_image", "image_url": "data:image/png;base64,CCC", "detail": "high"},
            ],
        },
    ]


def test_reasoning_without_signature_is_not_replayed_as_text():
    request = LlmRequest(
        model="m",
        messages=[
            Message(
                role="assistant",
                blocks=[
                    ContentBlock(type=KIND_REASONING, thinking="secret thoughts"),
                    ContentBlock(type=KIND_TEXT, text="answer"),
                ],
            )
        ],
    )

    items = build_params(request).to_payload()["input"]

    assert items == [{"role": "assistant", "content": "answer"}]


def test_system_tools_schema_and_limits_map_to_responses_fields():
    request = LlmRequest(
        model="grok-4.3",
        messages=[Message(role="user", blocks=[ContentBlock(type=KIND_TEXT, text="hi")])],
        system="Be brief.",
        tools=[_WEATHER],
        temperature=0.3,
        max_tokens=100,
        output_schema=OutputSchema(name="capital", schema={"type": "object"}, strict=True),
    )

    payload = build_params(request).to_payload()

    assert payload["instructions"] == "Be brief."
    assert payload["temperature"] == 0.3
    assert payload["max_output_tokens"] == 100
    assert payload["tools"] == [
        {
            "type": "function",
            "name": "get_weather",
            "description": "Current weather in a city",
            "parameters": _WEATHER.input_schema,
        }
    ]
    assert payload["text"]["format"] == {
        "type": "json_schema",
        "name": "capital",
        "strict": True,
        "schema": {"type": "object"},
    }
    assert payload["store"] is False
    assert payload["include"] == ["reasoning.encrypted_content"]


def test_extra_passes_known_fields_through():
    request = LlmRequest(model="m", messages=[], extra={"reasoning": {"effort": "high"}})

    assert build_params(request).to_payload()["reasoning"] == {"effort": "high"}


@pytest.mark.parametrize("extra", [{"frequency_penalty": 1}, {"model": "other"}])
def test_extra_refuses_unknown_and_already_mapped_fields(extra):
    """An unknown field would vanish silently; an already mapped one would get two sources."""
    request = LlmRequest(model="m", messages=[], extra=extra)

    with pytest.raises(UnsupportedRequest, match=next(iter(extra))):
        build_params(request)


def test_budget_tokens_is_refused_by_name():
    request = LlmRequest(model="m", messages=[], budget_tokens=1024)

    with pytest.raises(UnsupportedRequest, match="budget_tokens"):
        build_params(request)


# ── classifying the refusals ────────────────────────────────────────────


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (_status_error(401), ERROR_TYPE_AUTH),
        (_status_error(403), ERROR_TYPE_AUTH),
        (_status_error(429), ERROR_TYPE_RATE_LIMIT),
        (_status_error(500), ERROR_TYPE_SERVER),
        (_status_error(503), ERROR_TYPE_SERVER),
        (
            _status_error(400, '{"error":"maximum context length is 1000000 tokens"}'),
            ERROR_TYPE_CONTEXT_LENGTH,
        ),
        (_status_error(400, '{"error":"bad"}'), ERROR_TYPE_OTHER),
        (_status_error(404, '{"code":"not-found"}'), ERROR_TYPE_OTHER),
        (httpx.ReadTimeout("slow"), ERROR_TYPE_TIMEOUT),
        (asyncio.TimeoutError(), ERROR_TYPE_TIMEOUT),
        (httpx.ConnectError("down"), ERROR_TYPE_SERVER),
        (AccessNotConfigured("xai"), ERROR_TYPE_NOT_CONFIGURED),
        (ConnectorDisabled("xai"), ERROR_TYPE_NOT_CONFIGURED),
        (RuntimeError("?"), ERROR_TYPE_OTHER),
    ],
)
def test_classify_error(exc, expected):
    assert classify_error(exc) == expected


# ── the model catalogue ─────────────────────────────────────────────────


def _catalogue():
    payload = xai_payload("models")
    return {info.model_id: info for info in model_infos(payload["models"], payload["language_models"])}


def test_catalogue_lists_every_model_of_the_key():
    assert len(_catalogue()) == 13


def test_prices_are_converted_from_ten_thousandths_of_a_dollar():
    """12500 → $1.25/M, 2000 → $0.20/M, 25000 → $2.50/M."""
    grok = _catalogue()["grok-4.3"]

    assert grok.price_input == pytest.approx(1.25)
    assert grok.cached_price_input == pytest.approx(0.2)
    assert grok.price_output == pytest.approx(2.5)
    assert grok.max_context_length == 1000000


def test_language_model_gets_modalities_and_chat():
    grok = _catalogue()["grok-4.3"]

    assert grok.supports_chat is True
    assert (grok.input_text, grok.input_image, grok.input_audio) == (True, True, False)
    assert (grok.output_text, grok.output_image) == (True, False)
    assert grok.supports_reasoning is True


def test_reasoning_support_is_only_stated_when_xai_says_so():
    catalogue = _catalogue()

    assert catalogue["grok-4.20-0309-non-reasoning"].supports_reasoning is False
    assert catalogue["grok-4.20-0309-reasoning"].supports_reasoning is True
    assert catalogue["grok-4.20-multi-agent-0309"].supports_reasoning is None


def test_function_and_structured_support_stay_unknown():
    """xAI does not speak of them — «nobody said», not «cannot»."""
    grok = _catalogue()["grok-4.3"]

    assert grok.supports_function is None
    assert grok.supports_structured is None


def test_image_and_video_generators_are_not_chat_models():
    catalogue = _catalogue()

    assert catalogue["grok-imagine-image"].supports_chat is False
    assert catalogue["grok-imagine-image"].output_image is True
    assert catalogue["grok-imagine-video"].supports_chat is False
    assert catalogue["grok-imagine-video"].output_image is None
    assert catalogue["grok-imagine-video"].price_input is None
