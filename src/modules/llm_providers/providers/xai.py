"""The xAI (Grok) provider over the Responses API — through the ``core_connectors`` connector.

The transport is ``XaiConnector.responses()`` (``POST /v1/responses``), and the key is the ``xai``
access record, opened **on every call**: a key changed in «Integrations» is seen at once, and an
empty or switched-off record refuses typed and before the network.

How the normalised request becomes the Responses API ``input`` items (checked live, without item
``id``s):

- the person's message — ``{role: user, content: str}``;
- the model's text answer — ``{role: assistant, content: str}``;
- a function call by the model — ``{type: function_call, call_id, name, arguments}``;
- a function's result — ``{type: function_call_output, call_id, output}``;
- reasoning — ``{type: reasoning, summary, encrypted_content}``, and only when there is
  ``encrypted_content``: without it xAI will not replay the reasoning, and retelling it as the
  model's text would be a forgery.

xAI's ``input_tokens`` include what was read from the cache; it goes out without it (see
``UsageStats``). ``cost_in_usd_ticks`` is the cost billed by xAI itself; a tick is 1e-10 USD.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, cast

import httpx

from src.modules.core_connectors.connectors.xai import (
    XaiConnector,
    XaiResponsesParams,
    json_schema_text,
)
from src.modules.core_connectors.errors import ConnectorsError
from src.modules.core_connectors.service import open_connector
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
    PROVIDER_XAI,
    ROLE_ASSISTANT,
)
from src.modules.llm_providers.providers.base import (
    CONTENT_TOOL_RESULT,
    ContentBlock,
    LlmRequest,
    LlmResponse,
    Message,
    ModelInfo,
    UnsupportedRequest,
    UsageStats,
)

USD_PER_TICK = 1e-10
# xAI catalogue prices are in ten-thousandths of a dollar per 1M tokens: 12500 → $1.25.
_PRICE_UNITS_PER_USD = 10_000

# The ``XaiResponsesParams`` fields the provider fills itself from ``LlmRequest``; ``extra`` cannot
# override them — otherwise one value would have two sources.
_MAPPED_FIELDS = frozenset(
    {"model", "input", "instructions", "tools", "temperature", "max_output_tokens", "text"}
)
_EXTRA_FIELDS = frozenset(XaiResponsesParams.model_fields) - _MAPPED_FIELDS

_INCOMPLETE_REASONS = {
    "max_output_tokens": FINISH_LENGTH,
    "content_filter": FINISH_CONTENT_FILTER,
}

_TOOL_ERROR_MARK = "[tool error] "


def classify_error(exc: BaseException) -> str:
    """The journal's refusal type — by xAI's answer, not by the exception's text."""
    if isinstance(exc, ConnectorsError):
        return ERROR_TYPE_NOT_CONFIGURED
    if isinstance(exc, (asyncio.TimeoutError, httpx.TimeoutException)):
        return ERROR_TYPE_TIMEOUT
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status in (401, 403):
            return ERROR_TYPE_AUTH
        if status == 429:
            return ERROR_TYPE_RATE_LIMIT
        if status >= 500:
            return ERROR_TYPE_SERVER
        body = exc.response.text.lower()
        if status == 400 and "context" in body and "token" in body:
            return ERROR_TYPE_CONTEXT_LENGTH
        return ERROR_TYPE_OTHER
    if isinstance(exc, httpx.TransportError):
        return ERROR_TYPE_SERVER
    return ERROR_TYPE_OTHER


def _assistant_items(message: Message) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for block in message.blocks:
        if block.type == KIND_REASONING:
            if block.signature:
                items.append(
                    {
                        "type": "reasoning",
                        "summary": [{"type": "summary_text", "text": block.thinking}],
                        "encrypted_content": block.signature,
                    }
                )
        elif block.type == KIND_TEXT:
            if block.text:
                items.append({"role": ROLE_ASSISTANT, "content": block.text})
        elif block.type == KIND_TOOL_USE:
            items.append(
                {
                    "type": "function_call",
                    "call_id": block.tool_call_id,
                    "name": block.tool_name,
                    "arguments": json.dumps(block.tool_input or {}, ensure_ascii=False),
                }
            )
        else:
            raise UnsupportedRequest(f"xAI: a {block.type!r} block of the model's answer is not replayed")
    return items


def _image_part(block: ContentBlock) -> dict[str, Any]:
    return {
        "type": "input_image",
        "image_url": f"data:{block.media_type};base64,{block.data}",
        "detail": "high",
    }


def _user_items(message: Message) -> list[dict[str, Any]]:
    """A message without pictures goes as a string; with pictures as a list of parts in order."""
    items: list[dict[str, Any]] = []
    text_parts: list[str] = []
    image_parts: list[dict[str, Any]] = []

    def flush_text() -> None:
        if image_parts:
            parts = [{"type": "input_text", "text": "".join(text_parts)}] if text_parts else []
            items.append({"role": message.role, "content": parts + image_parts})
            image_parts.clear()
        elif text_parts:
            items.append({"role": message.role, "content": "".join(text_parts)})
        text_parts.clear()

    for block in message.blocks:
        if block.type == KIND_TEXT:
            text_parts.append(block.text)
        elif block.type == KIND_IMAGE:
            image_parts.append(_image_part(block))
        elif block.type == CONTENT_TOOL_RESULT:
            flush_text()
            # function_call_output has no error flag: without the mark a tool's refusal would look
            # to the model like an ordinary answer.
            output = f"{_TOOL_ERROR_MARK}{block.text}" if block.tool_result_is_error else block.text
            items.append(
                {
                    "type": "function_call_output",
                    "call_id": block.tool_call_id,
                    "output": output,
                }
            )
        else:
            raise UnsupportedRequest(f"xAI: a {block.type!r} block from the user is not sent")
    flush_text()
    return items


def build_params(request: LlmRequest) -> XaiResponsesParams:
    """A normalised request → the body of ``POST /v1/responses``."""
    if request.budget_tokens is not None:
        raise UnsupportedRequest(
            "xAI: budget_tokens is an Anthropic notion; the reasoning depth is set by "
            "extra={'reasoning': {'effort': …}}"
        )
    unknown = set(request.extra) - _EXTRA_FIELDS
    if unknown:
        raise UnsupportedRequest(f"xAI: unknown extra fields: {sorted(unknown)}")

    items: list[dict[str, Any]] = []
    for message in request.messages:
        if message.role == ROLE_ASSISTANT:
            items.extend(_assistant_items(message))
        else:
            items.extend(_user_items(message))
    for result in request.tool_results:
        items.append(
            {"type": "function_call_output", "call_id": result.tool_call_id, "output": result.content}
        )

    payload: dict[str, Any] = {
        "model": request.model,
        "input": items,
        "instructions": request.system,
        "temperature": request.temperature,
        "max_output_tokens": request.max_tokens,
        # The answer is not stored at xAI: the journal is ours, and someone else's 30-day copy of
        # the conversation gives nothing. The reasoning is asked for encrypted — only so can it be
        # replayed in the next step of the tool loop.
        "store": False,
        "include": ["reasoning.encrypted_content"],
    }
    if request.tools:
        payload["tools"] = [
            {
                "type": "function",
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.input_schema,
            }
            for tool in request.tools
        ]
    if request.output_schema is not None:
        schema = request.output_schema
        payload["text"] = json_schema_text(schema.name, schema.schema, strict=schema.strict)
    payload.update(request.extra)
    return XaiResponsesParams(**payload)


def _parse_arguments(raw: str | None) -> dict[str, Any]:
    try:
        parsed = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {"_raw": raw}
    return parsed if isinstance(parsed, dict) else {"_raw": raw}


def _finish_reason(raw: dict[str, Any], blocks: list[ContentBlock]) -> str | None:
    if raw.get("status") == "incomplete":
        reason = (raw.get("incomplete_details") or {}).get("reason")
        return _INCOMPLETE_REASONS.get(reason, reason)
    if any(block.type == KIND_TOOL_USE for block in blocks):
        return FINISH_TOOL_USE
    return FINISH_STOP


def _usage(raw_usage: dict[str, Any]) -> UsageStats:
    cached = int((raw_usage.get("input_tokens_details") or {}).get("cached_tokens") or 0)
    ticks = raw_usage.get("cost_in_usd_ticks")
    return UsageStats(
        input_tokens=int(raw_usage.get("input_tokens") or 0) - cached,
        output_tokens=int(raw_usage.get("output_tokens") or 0),
        reasoning_tokens=int(
            (raw_usage.get("output_tokens_details") or {}).get("reasoning_tokens") or 0
        ),
        cache_read_input_tokens=cached,
        total_tokens=int(raw_usage.get("total_tokens") or 0),
        cost_usd=float(ticks) * USD_PER_TICK if ticks else 0.0,
        raw=raw_usage,
    )


def parse_response(raw: dict[str, Any]) -> LlmResponse:
    """A raw Responses API answer → a normalised answer.

    ``output`` items the provider did not order (calls of xAI's server-side tools like
    ``web_search_call``) are skipped: their outcome is already part of the answer's text.
    """
    blocks: list[ContentBlock] = []
    for item in raw.get("output") or []:
        kind = item.get("type")
        if kind == "reasoning":
            summary = "".join(part.get("text", "") for part in item.get("summary") or [])
            blocks.append(
                ContentBlock(
                    type=KIND_REASONING,
                    thinking=summary,
                    signature=item.get("encrypted_content") or "",
                )
            )
        elif kind == "message":
            text = "".join(
                part.get("text") or part.get("refusal") or ""
                for part in item.get("content") or []
                if part.get("type") in ("output_text", "refusal")
            )
            if text:
                blocks.append(ContentBlock(type=KIND_TEXT, text=text))
        elif kind == "function_call":
            blocks.append(
                ContentBlock(
                    type=KIND_TOOL_USE,
                    tool_call_id=item.get("call_id") or "",
                    tool_name=item.get("name") or "",
                    tool_input=_parse_arguments(item.get("arguments")),
                )
            )
    return LlmResponse(
        provider=PROVIDER_XAI,
        model=raw.get("model") or "",
        blocks=blocks,
        finish_reason=_finish_reason(raw, blocks),
        usage=_usage(raw.get("usage") or {}),
        provider_response_id=raw.get("id"),
    )


def _price(entry: dict[str, Any], key: str) -> float | None:
    value = entry.get(key)
    return None if value is None else float(value) / _PRICE_UNITS_PER_USD


def _modalities(present: list[str] | None, prefix: str) -> dict[str, bool]:
    if present is None:
        return {}
    return {f"{prefix}_{kind}": kind in present for kind in ("text", "image", "audio", "video")}


def _reasoning_support(entry: dict[str, Any]) -> bool | None:
    if (entry.get("capabilities") or {}).get("reasoning_effort"):
        return True
    if entry["id"].endswith("-non-reasoning"):
        return False
    if entry["id"].endswith("-reasoning"):
        return True
    return None


def model_infos(catalogue: dict[str, Any], language: dict[str, Any]) -> list[ModelInfo]:
    """xAI's catalogue → registry records.

    ``/v1/models`` knows every model of the key with prices and the context window, but not the
    modalities; ``/v1/language-models`` knows the modalities, but only of the language models. A
    model outside the second list generates pictures or video: it is not a chat, and that is the
    one thing said about it firmly. What xAI does not say (function calling, structured output)
    stays empty — «nobody said», not «cannot».
    """
    language_by_id = {entry["id"]: entry for entry in language.get("models") or []}
    infos: list[ModelInfo] = []
    for entry in catalogue.get("data") or []:
        model_id = entry["id"]
        chat = language_by_id.get(model_id)
        capabilities: dict[str, Any] = {}
        if chat is not None:
            capabilities.update(_modalities(chat.get("input_modalities"), "input"))
            capabilities.update(_modalities(chat.get("output_modalities"), "output"))
            capabilities["supports_chat"] = True
            capabilities["supports_reasoning"] = _reasoning_support(entry)
        else:
            capabilities["supports_chat"] = False
            if entry.get("image_price") is not None:
                capabilities["output_image"] = True
        infos.append(
            ModelInfo(
                provider=PROVIDER_XAI,
                model_id=model_id,
                name=model_id,
                created=int(entry.get("created") or 0),
                max_context_length=entry.get("context_length"),
                price_input=_price(entry, "prompt_text_token_price"),
                cached_price_input=_price(entry, "cached_prompt_text_token_price"),
                price_output=_price(entry, "completion_text_token_price"),
                **capabilities,
            )
        )
    return infos


class XaiProvider:
    """Grok. No state: the access record is opened on every call."""

    name = PROVIDER_XAI

    async def _connector(self) -> XaiConnector:
        return cast(XaiConnector, await open_connector(PROVIDER_XAI))

    async def complete(self, request: LlmRequest) -> LlmResponse:
        params = build_params(request)
        connector = await self._connector()
        call = connector.responses(params)
        raw = await (asyncio.wait_for(call, request.timeout) if request.timeout else call)
        return parse_response(raw)

    async def list_models(self) -> list[ModelInfo]:
        connector = await self._connector()
        catalogue, language = await asyncio.gather(
            connector.models(), connector.language_models()
        )
        return model_infos(catalogue, language)

    async def check_local(self) -> bool:
        return True


__all__ = [
    "USD_PER_TICK",
    "XaiProvider",
    "build_params",
    "classify_error",
    "model_infos",
    "parse_response",
]
