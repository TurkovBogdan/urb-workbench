"""String literals of the ``llm_providers`` module and the column widths of its tables.

The provider list holds xAI alone for now: the source's other providers (Anthropic, OpenAI,
OpenRouter, LM Studio) will come later, each together with its connector.
"""

from __future__ import annotations

MODULE_NAME = "llm_providers"

# ── Providers ───────────────────────────────────────────────────────────

PROVIDER_XAI = "xai"

PROVIDERS = (PROVIDER_XAI,)

# ── Session ─────────────────────────────────────────────────────────────

SESSION_TYPE_CHAT = "chat"

SESSION_TYPES = (SESSION_TYPE_CHAT,)

SESSION_STATUS_ACTIVE = "active"
SESSION_STATUS_COMPLETED = "completed"
SESSION_STATUS_FAILED = "failed"

SESSION_STATUSES = (
    SESSION_STATUS_ACTIVE,
    SESSION_STATUS_COMPLETED,
    SESSION_STATUS_FAILED,
)

# The order of the chat list. The last activity is the time of the journal's last block: a session
# row does not change during a turn, and its ``updated_at`` says nothing about activity.
SESSION_SORT_LAST_ACTIVITY = "last_activity_at"
SESSION_SORT_CREATED = "created_at"
SESSION_SORT_TITLE = "title"

SESSION_SORTS = (SESSION_SORT_LAST_ACTIVITY, SESSION_SORT_CREATED, SESSION_SORT_TITLE)

SESSION_SORT_ASC = "asc"
SESSION_SORT_DESC = "desc"

SESSION_SORT_DIRECTIONS = (SESSION_SORT_ASC, SESSION_SORT_DESC)

SESSION_PAGE_SIZE_DEFAULT = 50
SESSION_PAGE_SIZE_MAX = 200

# ── Chat settings ───────────────────────────────────────────────────────
# The bounds of the model settings: the same for the module's setting (the default) and for the
# setting of a single chat.

TEMPERATURE_MIN = 0.0
TEMPERATURE_MAX = 2.0
MAX_TOKENS_MIN = 1
MAX_TOKENS_MAX = 200_000

# ── Completion ──────────────────────────────────────────────────────────

COMPLETION_STATUS_OK = "ok"
COMPLETION_STATUS_ERROR = "error"

COMPLETION_STATUSES = (COMPLETION_STATUS_OK, COMPLETION_STATUS_ERROR)

FINISH_STOP = "stop"
FINISH_LENGTH = "length"
FINISH_TOOL_USE = "tool_use"
FINISH_CONTENT_FILTER = "content_filter"

FINISH_REASONS = (FINISH_STOP, FINISH_LENGTH, FINISH_TOOL_USE, FINISH_CONTENT_FILTER)

ERROR_TYPE_RATE_LIMIT = "rate_limit"
ERROR_TYPE_AUTH = "auth"
ERROR_TYPE_CONTEXT_LENGTH = "context_length"
ERROR_TYPE_SERVER = "server"
ERROR_TYPE_TIMEOUT = "timeout"
ERROR_TYPE_NOT_CONFIGURED = "not_configured"
ERROR_TYPE_OTHER = "other"

ERROR_TYPES = (
    ERROR_TYPE_RATE_LIMIT,
    ERROR_TYPE_AUTH,
    ERROR_TYPE_CONTEXT_LENGTH,
    ERROR_TYPE_SERVER,
    ERROR_TYPE_TIMEOUT,
    ERROR_TYPE_NOT_CONFIGURED,
    ERROR_TYPE_OTHER,
)

# ── Block ───────────────────────────────────────────────────────────────

ROLE_SYSTEM = "system"
ROLE_USER = "user"
ROLE_ASSISTANT = "assistant"

ROLES = (ROLE_SYSTEM, ROLE_USER, ROLE_ASSISTANT)

KIND_TEXT = "text"
KIND_REASONING = "reasoning"
KIND_TOOL_USE = "tool_use"
# The person's picture: the block holds a link to a storage file, the bytes never enter the journal.
KIND_IMAGE = "image"

KINDS = (KIND_TEXT, KIND_REASONING, KIND_TOOL_USE, KIND_IMAGE)

# ── Storage ─────────────────────────────────────────────────────────────
# Chat pictures lie in the public store of core_storage, and the chat holds the file: the owner is
# this type, ``owner_id`` the session id.
IMAGE_STORE = "public"
IMAGE_OWNER_TYPE = f"{MODULE_NAME}_session"

# ── Tools ───────────────────────────────────────────────────────────────
# A chat switches on the installation's MCP servers whole, by code: the model is offered every tool
# of the switched-on servers. A tool is called ``<server code>__<tool>``: providers let no dot into
# function names, a double underscore they do.
TOOL_NAME_SEPARATOR = "__"
MCP_SERVER_CODE_MAX = 64
CHAT_MCP_SERVERS_MAX = 32

# Why a turn with tools stopped short of a text answer: the model used up its steps per message.
TURN_STOPPED_LIMIT = "iteration_limit"

TURN_STOPS = (TURN_STOPPED_LIMIT,)

# ── Column widths ───────────────────────────────────────────────────────

PROVIDER_MAX = 32
MODEL_MAX = 128
# A model's code in the registry is ``provider@model``.
MODEL_CODE_MAX = PROVIDER_MAX + 1 + MODEL_MAX
TITLE_MAX = 256
STATUS_MAX = 16
ROLE_MAX = 16
KIND_MAX = 16
FINISH_REASON_MAX = 32
ERROR_TYPE_MAX = 32
RESPONSE_ID_MAX = 128
TOOL_CALL_ID_MAX = 128
TOOL_NAME_MAX = 128

# ── System prompts ──────────────────────────────────────────────────────
# A group's look is stored by names: the name of a Tabler icon and the name of a palette colour.

PROMPT_TITLE_MAX = 128
PROMPT_DESCRIPTION_MAX = 512
PROMPT_CODE_MAX = 64
# A prompt's code is the key the project's code takes it by: lower-case Latin, digits, `_ . -`.
PROMPT_CODE_PATTERN = r"^[a-z0-9][a-z0-9_.-]*$"
PROMPT_TEXT_MAX = 65536
GROUP_ICON_MAX = 64
GROUP_COLOR_MAX = 32
# A bigger ``sort`` stands higher. A move renumbers the row from the top down by ``SORT_STEP``.
SORT_DEFAULT = 500
SORT_STEP = 5


__all__ = [
    "MODULE_NAME",
    "PROVIDER_XAI",
    "PROVIDERS",
    "SESSION_TYPE_CHAT",
    "SESSION_TYPES",
    "SESSION_STATUS_ACTIVE",
    "SESSION_STATUS_COMPLETED",
    "SESSION_STATUS_FAILED",
    "SESSION_STATUSES",
    "SESSION_SORT_LAST_ACTIVITY",
    "SESSION_SORT_CREATED",
    "SESSION_SORT_TITLE",
    "SESSION_SORTS",
    "SESSION_SORT_ASC",
    "SESSION_SORT_DESC",
    "SESSION_SORT_DIRECTIONS",
    "SESSION_PAGE_SIZE_DEFAULT",
    "SESSION_PAGE_SIZE_MAX",
    "TEMPERATURE_MIN",
    "TEMPERATURE_MAX",
    "MAX_TOKENS_MIN",
    "MAX_TOKENS_MAX",
    "COMPLETION_STATUS_OK",
    "COMPLETION_STATUS_ERROR",
    "COMPLETION_STATUSES",
    "FINISH_STOP",
    "FINISH_LENGTH",
    "FINISH_TOOL_USE",
    "FINISH_CONTENT_FILTER",
    "FINISH_REASONS",
    "ERROR_TYPE_RATE_LIMIT",
    "ERROR_TYPE_AUTH",
    "ERROR_TYPE_CONTEXT_LENGTH",
    "ERROR_TYPE_SERVER",
    "ERROR_TYPE_TIMEOUT",
    "ERROR_TYPE_NOT_CONFIGURED",
    "ERROR_TYPE_OTHER",
    "ERROR_TYPES",
    "ROLE_SYSTEM",
    "ROLE_USER",
    "ROLE_ASSISTANT",
    "ROLES",
    "KIND_TEXT",
    "KIND_REASONING",
    "KIND_TOOL_USE",
    "KIND_IMAGE",
    "KINDS",
    "IMAGE_STORE",
    "IMAGE_OWNER_TYPE",
    "TOOL_NAME_SEPARATOR",
    "MCP_SERVER_CODE_MAX",
    "CHAT_MCP_SERVERS_MAX",
    "TURN_STOPPED_LIMIT",
    "TURN_STOPS",
    "PROVIDER_MAX",
    "MODEL_MAX",
    "MODEL_CODE_MAX",
    "TITLE_MAX",
    "STATUS_MAX",
    "ROLE_MAX",
    "KIND_MAX",
    "FINISH_REASON_MAX",
    "ERROR_TYPE_MAX",
    "RESPONSE_ID_MAX",
    "TOOL_CALL_ID_MAX",
    "TOOL_NAME_MAX",
    "PROMPT_TITLE_MAX",
    "PROMPT_DESCRIPTION_MAX",
    "PROMPT_CODE_MAX",
    "PROMPT_CODE_PATTERN",
    "PROMPT_TEXT_MAX",
    "GROUP_ICON_MAX",
    "GROUP_COLOR_MAX",
    "SORT_DEFAULT",
    "SORT_STEP",
]
