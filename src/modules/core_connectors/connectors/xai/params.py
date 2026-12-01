"""xAI request parameter models — the Responses API + tokenize.

xAI takes its fields in snake_case (OpenAI-compatible), so no aliases are needed:
``to_payload()`` = ``model_dump(exclude_none=True)``, the unset fields are left out — xAI applies
its own defaults. The shapes follow docs.x.ai. The connector returns the answer native (the mapping
for a domain is the consumer's side).

The Responses API's server-side tools are modelled by the ``Xai*Tool`` classes (a shared base
``_XaiTool`` with ``extra="allow"`` — it lets unverified fields through). In
``XaiResponsesParams.tools`` they are serialized through ``SerializeAsAny`` (by the actual type), so
the list takes both typed tool models and raw dicts.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, SerializeAsAny


class _XaiParams(BaseModel):
    def to_payload(self) -> dict[str, Any]:
        """The request's JSON body: only the fields set explicitly (``None`` ones are left out)."""
        return self.model_dump(exclude_none=True)


class _XaiTool(_XaiParams):
    """The base of a Responses API server-side tool — ``extra="allow"`` to pass unverified fields
    through; a particular tool sets ``type`` and its own fields."""

    model_config = ConfigDict(extra="allow")

    type: str


class XaiWebSearchFilters(_XaiParams):
    allowed_domains: list[str] | None = None  # ≤5; not together with excluded_domains
    excluded_domains: list[str] | None = None  # ≤5


class XaiWebSearchTool(_XaiTool):
    """Web search + browsing pages in real time (``type="web_search"``)."""

    type: str = "web_search"
    filters: XaiWebSearchFilters | None = None
    enable_image_search: bool | None = None  # search for images, insert ![](url) into the answer
    enable_image_understanding: bool | None = None  # analyse the images found (view_image)
    # NB: search_context_size is NOT accepted on input (400 «Argument not supported»); it is only
    # echoed in the answer as xAI's default (checked live 2026-07-05).


class XaiXSearchTool(_XaiTool):
    """Search over X/Twitter: keyword/semantic/user/thread (``type="x_search"``).
    In the answer's `output[]` the call surfaces as a `custom_tool_call` block (not
    `x_search_call`); the counter is `usage.server_side_tool_usage_details.x_search_calls`."""

    type: str = "x_search"
    allowed_x_handles: list[str] | None = None  # ≤20
    excluded_x_handles: list[str] | None = None  # ≤20
    from_date: str | None = None  # ISO8601 YYYY-MM-DD
    to_date: str | None = None  # ISO8601 YYYY-MM-DD
    enable_image_understanding: bool | None = None
    enable_video_understanding: bool | None = None


class XaiCodeExecutionTool(_XaiTool):
    """Running Python on the server side (``type="code_execution"``)."""

    type: str = "code_execution"


class XaiCollectionsSearchTool(_XaiTool):
    """RAG search over uploaded collections (``type="collections_search"``).
    The exact fields are not checked live — other keys pass through (``extra="allow"``)."""

    type: str = "collections_search"
    collection_ids: list[str] | None = None


class XaiResponsesParams(_XaiParams):
    model: str
    input: str | list[dict[str, Any]]  # a prompt string OR a list of message objects
    tools: list[SerializeAsAny[_XaiTool]] | None = None  # server-side tools/functions
    tool_choice: str | dict[str, Any] | None = None  # auto | none | required | a particular one
    instructions: str | None = None  # the system instruction
    max_output_tokens: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    reasoning: dict[str, Any] | None = None  # e.g. {"effort": "high"}
    text: dict[str, Any] | None = None  # the output format; strict JSON → json_schema_text(...)
    agent_count: int | None = None  # the multi-agent model only: 4 | 16 (checked live)
    previous_response_id: str | None = None  # a stateful chain instead of resending the history
    store: bool | None = None  # keep the answer for a later GET (xAI keeps it 30 days by default)
    background: bool | None = None  # async processing (answer at once, status through get_response)
    include: list[str] | None = None  # e.g. ["reasoning.encrypted_content"]


class XaiTokenizeParams(_XaiParams):
    text: str
    model: str


def json_schema_text(name: str, schema: dict[str, Any], *, strict: bool = True) -> dict[str, Any]:
    """Build the ``text`` value for the Responses API's strict structured output →
    ``{"format": {"type": "json_schema", "name", "strict", "schema"}}``. It goes into
    ``XaiResponsesParams.text``. xAI's requirements for the schema (strict): the root is an
    ``object``, all properties are listed in ``required``, ``additionalProperties: false``.
    Supported together with tools (`web_search` and others) on the Grok-4 family."""
    return {"format": {"type": "json_schema", "name": name, "strict": strict, "schema": schema}}


__all__ = [
    "XaiWebSearchFilters",
    "XaiWebSearchTool",
    "XaiXSearchTool",
    "XaiCodeExecutionTool",
    "XaiCollectionsSearchTool",
    "XaiResponsesParams",
    "XaiTokenizeParams",
    "json_schema_text",
]
