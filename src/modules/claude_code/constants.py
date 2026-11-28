"""Literals and column widths of ``claude_code``.

The migration writes the widths as literals of its own: a revision must not change when a constant
here does.
"""

from __future__ import annotations

MODULE_NAME = "claude_code"

# ── Session ─────────────────────────────────────────────────────────────

SESSION_STATUS_IDLE = "idle"
SESSION_STATUS_RUNNING = "running"
# A tool call waits for the person's answer to a permission question.
SESSION_STATUS_WAITING = "waiting"
SESSION_STATUS_ERROR = "error"

SESSION_STATUSES = (
    SESSION_STATUS_IDLE,
    SESSION_STATUS_RUNNING,
    SESSION_STATUS_WAITING,
    SESSION_STATUS_ERROR,
)

PERMISSION_MODE_DEFAULT = "default"
PERMISSION_MODES = ("default", "acceptEdits", "plan", "dontAsk", "bypassPermissions", "auto")

TITLE_MAX = 256
MODEL_MAX = 128
STATUS_MAX = 16
PERMISSION_MODE_MAX = 32
CLI_SESSION_ID_MAX = 64
MCP_KEY_MAX = 64
WORKSPACE_MAX = 64
CWD_MAX = 4096
SYSTEM_PROMPT_APPEND_MAX = 20_000
ERROR_MAX = 4000
# An untitled session takes the start of its first message.
AUTO_TITLE_MAX = 80

# ── Turn ────────────────────────────────────────────────────────────────

TURN_STATUS_RUNNING = "running"
TURN_STATUS_DONE = "done"
TURN_STATUS_ERROR = "error"
TURN_STATUS_INTERRUPTED = "interrupted"

PROMPT_MAX = 100_000
RESULT_SUBTYPE_MAX = 64

# ── Event ───────────────────────────────────────────────────────────────

# The person's message: written when the turn starts, so the feed is one ordered list.
EVENT_PROMPT = "prompt"
EVENT_SYSTEM = "system"
EVENT_ASSISTANT = "assistant"
EVENT_USER = "user"
EVENT_RESULT = "result"
EVENT_RATE_LIMIT = "rate_limit"
EVENT_PERMISSION = "permission"
# A failure of the module's side: the process did not start, the stream broke.
EVENT_ERROR = "error"

PERMISSION_REQUEST = "request"
PERMISSION_ALLOW = "allow"
PERMISSION_DENY = "deny"

EVENT_TYPE_MAX = 32
EVENT_SUBTYPE_MAX = 64
TOOL_USE_ID_MAX = 128

# The longest page of events one read returns: the feed reads the rest by the cursor.
EVENTS_PAGE_MAX = 2000

__all__ = [name for name in dir() if name.isupper()]
