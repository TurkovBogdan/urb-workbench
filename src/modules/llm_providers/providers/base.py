"""The provider contract: the ``LlmProvider`` Protocol and the transport dataclasses.

These structures are internal transport data between ``LlmClient`` and the concrete providers.
They have nothing to do with the module's API DTOs (``api.py``) or with the ORM (``models/``) —
those are two other planes.

Replay semantics (xAI's encrypted reasoning, OpenAI's packed tool_calls and the like) is hidden
inside the providers — outside stick out uniform ``Message`` / ``ContentBlock``. The fields only
Anthropic needs (``cache``, ``cache_system``, ``budget_tokens``) are kept, so that its provider can
move in without touching the shared code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

import jsonschema

from src.modules.llm_providers.constants import KIND_TEXT


# ── Content blocks ──────────────────────────────────────────────────────

CONTENT_TOOL_RESULT = "tool_result"


@dataclass
class ContentBlock:
    """One content block of a provider's answer or of a composed message.

    `type` ∈ ``text`` | ``thinking`` | ``tool_use`` | ``tool_result`` | ``image``.
    ``tool_result`` is for replay only (intermediate tool turns); it never comes in a provider's
    answer and is never written to the database (``blocks.kind``). ``image`` is the person's
    picture, already prepared for sending: ``media_type`` (JPEG/PNG) and ``data`` in base64; the
    journal holds a link to the storage file instead of the bytes.
    """

    type: str = KIND_TEXT
    text: str = ""
    thinking: str = ""
    signature: str = ""
    tool_call_id: str = ""
    tool_name: str = ""
    tool_input: dict[str, Any] = field(default_factory=dict)
    tool_result_is_error: bool = False
    media_type: str = ""
    data: str = ""
    cache: bool = False  # set cache_control: ephemeral on this block (Anthropic only)


@dataclass
class ToolUseBlock:
    """A convenience alias for reading the tool_use results out of an LlmResponse."""

    tool_call_id: str
    tool_name: str
    tool_input: dict[str, Any]


@dataclass
class Message:
    """A message sent to the provider: a role and a list of content blocks."""

    role: str  # user | assistant
    blocks: list[ContentBlock] = field(default_factory=list)


# ── Tools (the provider-side specification) ─────────────────────────────

@dataclass
class ToolSpec:
    """What is sent to the provider: the name, the description, the JSON schema of the arguments."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolResultMsg:
    """The result of a tool_use, attached to the next request as a part of the user turn."""

    tool_call_id: str
    content: str
    is_error: bool = False


# ── Structured output ──────────────────────────────────────────────────


@dataclass
class OutputSchema:
    """Provider-agnostic structured output spec."""

    name: str
    schema: dict[str, Any]
    strict: bool = True


class StructuredOutputNotSupported(Exception):
    """Provider does not support structured JSON output."""


class UnsupportedRequest(ValueError):
    """The request carries what this provider cannot do — a refusal naming the field, not a
    silent skip."""


class StructuredOutputValidationError(Exception):
    """LLM response did not match the requested JSON schema."""


def validate_structured_output(response: LlmResponse, output_schema: OutputSchema) -> None:
    text = response.text.strip()
    if not text:
        raise StructuredOutputValidationError("Response contains no text to validate")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise StructuredOutputValidationError(f"Response is not valid JSON: {exc}") from exc
    try:
        jsonschema.validate(instance=data, schema=output_schema.schema)
    except jsonschema.ValidationError as exc:
        raise StructuredOutputValidationError(f"Response does not match schema: {exc.message}") from exc


# ── Request / Response ──────────────────────────────────────────────────

@dataclass
class LlmRequest:
    """A normalised request to any provider.

    ``messages`` is the timeline, ``tool_results`` the results of the previous turn's tool_use
    calls (the provider assembles them into its own API's format).
    """

    model: str
    messages: list[Message]
    system: str | None = None
    tools: list[ToolSpec] = field(default_factory=list)
    tool_results: list[ToolResultMsg] = field(default_factory=list)
    temperature: float | None = None
    max_tokens: int | None = None
    budget_tokens: int | None = None
    timeout: float | None = None
    output_schema: OutputSchema | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    cache_system: bool = False  # wrap system in cache_control: ephemeral block (Anthropic only)


@dataclass
class UsageStats:
    """Normalised top-level fields plus the provider's raw object in ``raw``.

    ``input_tokens`` are the input tokens **without** those read from the cache, as with
    Anthropic: what was read from the cache lies apart in ``cache_read_input_tokens`` and costs a
    different price. xAI counts otherwise — its cached tokens are part of ``input_tokens`` — and
    its provider subtracts them.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0  # the cost billed by the provider itself; 0 — the provider did not say
    raw: dict[str, Any] = field(default_factory=dict)

    def as_jsonb(self) -> dict[str, Any]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "cache_creation_input_tokens": self.cache_creation_input_tokens,
            "cache_read_input_tokens": self.cache_read_input_tokens,
            "total_tokens": self.total_tokens,
            "cost_usd": self.cost_usd,
            "raw": self.raw,
        }


@dataclass
class LlmResponse:
    """A provider's answer in normalised form."""

    provider: str
    model: str
    blocks: list[ContentBlock]
    finish_reason: str | None
    usage: UsageStats
    provider_response_id: str | None = None

    @property
    def tool_uses(self) -> list[ToolUseBlock]:
        return [
            ToolUseBlock(b.tool_call_id, b.tool_name, dict(b.tool_input))
            for b in self.blocks
            if b.type == "tool_use"
        ]

    @property
    def text(self) -> str:
        return "".join(b.text for b in self.blocks if b.type == KIND_TEXT)


# ── Provider Protocol ───────────────────────────────────────────────────

@dataclass
class ModelInfo:
    """A record about a model, obtained from the provider through its API.

    The capability fields (``input_*``/``output_*``/``supports_*``) and the prices are optional:
    the provider fills in only what its API gives, the rest stays ``None`` and does not enter the
    registry (see ``services/registry.py::registry_rows``). Prices are per 1M tokens (like the
    registry columns ``price_input``/``price_output``).
    """

    provider: str
    model_id: str
    name: str | None = None
    created: int = 0
    quantization: str | None = None
    arch: str | None = None
    model_type: str | None = None
    max_context_length: int | None = None
    input_text: bool | None = None
    input_image: bool | None = None
    input_audio: bool | None = None
    input_video: bool | None = None
    output_text: bool | None = None
    output_image: bool | None = None
    output_audio: bool | None = None
    output_video: bool | None = None
    supports_chat: bool | None = None
    supports_function: bool | None = None
    supports_structured: bool | None = None
    supports_reasoning: bool | None = None
    supports_temperature: bool | None = None
    price_input: float | None = None
    cached_price_input: float | None = None
    price_output: float | None = None


@runtime_checkable
class LlmProvider(Protocol):
    name: str

    async def complete(self, request: LlmRequest) -> LlmResponse: ...

    async def list_models(self) -> list[ModelInfo]: ...

    async def check_local(self) -> bool:
        return True


__all__ = [
    "CONTENT_TOOL_RESULT",
    "ContentBlock",
    "Message",
    "ModelInfo",
    "OutputSchema",
    "StructuredOutputNotSupported",
    "UnsupportedRequest",
    "StructuredOutputValidationError",
    "ToolSpec",
    "ToolResultMsg",
    "ToolUseBlock",
    "LlmRequest",
    "LlmResponse",
    "UsageStats",
    "LlmProvider",
    "validate_structured_output",
]
