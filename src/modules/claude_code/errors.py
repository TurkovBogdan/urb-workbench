"""Refusal codes of ``claude_code``: ``claude_code.<entity>.<reason>``.

The frontend translates them from the feature's dictionaries; the English message stays for logs
and for a client that has no dictionary.
"""

from __future__ import annotations

SESSION_NOT_FOUND = "claude_code.session.not_found"
# A turn is running: the next message, a settings change or a deletion waits for it.
SESSION_BUSY = "claude_code.session.busy"
CWD_INVALID = "claude_code.cwd.invalid"
PERMISSION_MODE_UNKNOWN = "claude_code.permission.mode_unknown"
PERMISSION_NOT_PENDING = "claude_code.permission.not_pending"
SERVER_UNKNOWN = "claude_code.server.unknown"
TURN_EMPTY = "claude_code.turn.empty"
TURN_NOT_RUNNING = "claude_code.turn.not_running"
LIVE_LIMIT = "claude_code.runtime.limit"

__all__ = [
    "CWD_INVALID",
    "LIVE_LIMIT",
    "PERMISSION_MODE_UNKNOWN",
    "PERMISSION_NOT_PENDING",
    "SERVER_UNKNOWN",
    "SESSION_BUSY",
    "SESSION_NOT_FOUND",
    "TURN_EMPTY",
    "TURN_NOT_RUNNING",
]
