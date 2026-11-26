"""Refusals of ``llm_providers`` and the codes the interface words them by.

A refusal a person fixes — a missing model, a code already taken, a picture the model does not
take — answers 409 or 422 rather than 500. Each carries a code ``llm_providers.<entity>.<reason>``
with ``params``; the interface's dictionary (``web/src/features/llm_providers/locales``, branch
``error``) words it, while ``curl`` and the logs read the English text.

A refusal of the access record itself comes from ``core_connectors`` and keeps that module's
code: its dictionary already words it.
"""

from __future__ import annotations

from src.core.api.errors import ErrorParams

PROVIDER_UNKNOWN = "llm_providers.provider.unknown"
"""No provider of this name is registered; params: provider."""
PROVIDER_HTTP_ERROR = "llm_providers.provider.http_error"
"""The provider answered with an HTTP error; the call is already in the journal; params: status,
body."""
PROVIDER_UNREACHABLE = "llm_providers.provider.unreachable"
"""The provider was not reached; params: error — the class of the transport failure."""

MODEL_NOT_FOUND = "llm_providers.model.not_found"
"""No model under this code in the registry; params: code."""
MODEL_UNAVAILABLE = "llm_providers.model.unavailable"
"""The model is not among the enabled ones in the registry; params: code."""
MODEL_ENABLED_REQUIRED = "llm_providers.model.enabled_required"
"""``enabled: null`` — being switched on is never unknown."""

SESSION_NOT_FOUND = "llm_providers.session.not_found"
"""No chat under this id; params: session_id."""
SESSION_NOT_A_CHAT = "llm_providers.session.not_a_chat"
"""The session is of another type — written by a module this installation does not have; params:
session_id, type."""
SESSION_TYPE_UNKNOWN = "llm_providers.session.type_unknown"
"""An unknown session type in the list filter; params: type."""
SESSION_SORT_UNKNOWN = "llm_providers.session.sort_unknown"
"""An unknown order of the chat list; params: sort."""
SESSION_DIRECTION_UNKNOWN = "llm_providers.session.direction_unknown"
"""An unknown direction of the chat list's order; params: direction."""
SESSION_MODEL_REQUIRED = "llm_providers.session.model_required"
"""A chat that had a model cannot be left without one, and a model change must name one."""
SESSION_SERVERS_REQUIRED = "llm_providers.session.servers_required"
"""``mcp_servers: null`` — switching every server off takes an empty list."""

TURN_EMPTY = "llm_providers.turn.empty"
"""A message with neither text nor pictures."""
TURN_MODEL_NOT_CHOSEN = "llm_providers.turn.model_not_chosen"
"""The chat was opened without a model, and the turn named none."""
TURN_UNSUPPORTED = "llm_providers.turn.unsupported"
"""The provider cannot take what the request carries; params: detail — the English reason."""

IMAGE_TOO_MANY = "llm_providers.image.too_many"
"""More pictures than one message takes; params: max."""
IMAGE_TOO_LARGE = "llm_providers.image.too_large"
"""A picture heavier than the upload ceiling; params: name, max_mb."""
IMAGE_MODEL_REFUSES = "llm_providers.image.model_refuses"
"""The chat's model takes no pictures; params: model."""
IMAGE_UNREADABLE = "llm_providers.image.unreadable"
"""The bytes do not decode as a picture; params: name."""
IMAGE_UNFITTABLE = "llm_providers.image.unfittable"
"""The picture does not fit the weight limit even at the smallest side; params: name, max_mb,
min_side."""
IMAGE_NOT_STORED = "llm_providers.image.not_stored"
"""The storage did not take the picture; params: name."""

SYSTEM_PROMPT_MISSING = "llm_providers.system_prompt.missing"
"""The code a chat keeps names no prompt any more; params: code."""
SYSTEM_PROMPT_NOT_FOUND = "llm_providers.system_prompt.not_found"
"""No prompt under this id; params: prompt_id."""
SYSTEM_PROMPT_CODE_TAKEN = "llm_providers.system_prompt.code_taken"
"""Another prompt holds the code; params: code."""
SYSTEM_PROMPT_AFTER_ITSELF = "llm_providers.system_prompt.after_itself"
"""A prompt cannot be put under itself."""
SYSTEM_PROMPT_NEIGHBOUR_MISSING = "llm_providers.system_prompt.neighbour_missing"
"""The prompt named as the neighbour is not in the target group — the list is stale; params:
after_id, group_id."""

GROUP_NOT_FOUND = "llm_providers.group.not_found"
"""No prompt group under this id; params: group_id."""
GROUP_NOT_EMPTY = "llm_providers.group.not_empty"
"""The group still holds prompts; params: title, count."""
GROUP_ALREADY_FIRST = "llm_providers.group.already_first"
"""The group is already at the top; params: title."""
GROUP_ALREADY_LAST = "llm_providers.group.already_last"
"""The group is already at the bottom; params: title."""

FIELD_NOT_NULLABLE = "llm_providers.field.not_nullable"
"""Fields that know no «unknown» were sent as ``null``; params: fields."""


class SystemPromptRefusal(Exception):
    """An operation on system prompts is impossible in the current state: a code taken, a group
    not empty, a group missing or a neighbour from another row. The API answers it with 409."""

    def __init__(self, message: str, *, code: str, params: ErrorParams | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.params = params


class SystemPromptMissing(LookupError):
    """The system prompt code a chat keeps names nothing any more: the prompt was deleted."""

    code = SYSTEM_PROMPT_MISSING

    def __init__(self, prompt_code: str) -> None:
        super().__init__(
            f"System prompt {prompt_code!r} is no longer in the library — choose another or clear it"
        )
        self.prompt_code = prompt_code
        self.params: ErrorParams = {"code": prompt_code}


__all__ = [
    "FIELD_NOT_NULLABLE",
    "GROUP_ALREADY_FIRST",
    "GROUP_ALREADY_LAST",
    "GROUP_NOT_EMPTY",
    "GROUP_NOT_FOUND",
    "IMAGE_MODEL_REFUSES",
    "IMAGE_NOT_STORED",
    "IMAGE_TOO_LARGE",
    "IMAGE_TOO_MANY",
    "IMAGE_UNFITTABLE",
    "IMAGE_UNREADABLE",
    "MODEL_ENABLED_REQUIRED",
    "MODEL_NOT_FOUND",
    "MODEL_UNAVAILABLE",
    "PROVIDER_HTTP_ERROR",
    "PROVIDER_UNKNOWN",
    "PROVIDER_UNREACHABLE",
    "SESSION_DIRECTION_UNKNOWN",
    "SESSION_MODEL_REQUIRED",
    "SESSION_NOT_A_CHAT",
    "SESSION_NOT_FOUND",
    "SESSION_SERVERS_REQUIRED",
    "SESSION_SORT_UNKNOWN",
    "SESSION_TYPE_UNKNOWN",
    "SYSTEM_PROMPT_AFTER_ITSELF",
    "SYSTEM_PROMPT_CODE_TAKEN",
    "SYSTEM_PROMPT_MISSING",
    "SYSTEM_PROMPT_NEIGHBOUR_MISSING",
    "SYSTEM_PROMPT_NOT_FOUND",
    "TURN_EMPTY",
    "TURN_MODEL_NOT_CHOSEN",
    "TURN_UNSUPPORTED",
    "SystemPromptMissing",
    "SystemPromptRefusal",
]
