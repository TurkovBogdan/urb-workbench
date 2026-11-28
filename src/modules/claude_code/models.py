"""Tables of ``claude_code``: sessions, their turns and the events of their streams.

The feed of a session is built from these rows, not from the CLI's transcript in ``~/.claude``:
the transcript is the CLI's own and serves only to resume the conversation (``cli_session_id``).
An event's ``id`` is the feed's cursor — the page asks for what came after the last one it holds.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import json_value, timestamp
from src.core.utils.date import utc_now
from src.modules.claude_code.constants import (
    CLI_SESSION_ID_MAX,
    EVENT_SUBTYPE_MAX,
    EVENT_TYPE_MAX,
    MCP_KEY_MAX,
    MODEL_MAX,
    PERMISSION_MODE_MAX,
    RESULT_SUBTYPE_MAX,
    STATUS_MAX,
    TITLE_MAX,
    TOOL_USE_ID_MAX,
    WORKSPACE_MAX,
)

_ID = BigInteger().with_variant(Integer, "sqlite")


class ClaudeCodeSession(Base):
    __tablename__ = "claude_code_session"
    __table_args__ = (
        UniqueConstraint("mcp_key", name="uq_claude_code_session_mcp_key"),
        Index("ix_claude_code_session_activity", "last_activity_at"),
    )

    id: Mapped[int] = mapped_column(_ID, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(TITLE_MAX), nullable=False, default="", server_default=text("''"))
    cwd: Mapped[str] = mapped_column(Text, nullable=False)
    # NULL — the CLI's own default model.
    model: Mapped[str | None] = mapped_column(String(MODEL_MAX), nullable=True)
    permission_mode: Mapped[str] = mapped_column(String(PERMISSION_MODE_MAX), nullable=False)
    system_prompt_append: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=text("''"))
    # Codes of the installation's MCP servers the session connects.
    mcp_servers: Mapped[list[str]] = mapped_column(json_value(), nullable=False, default=list)
    # Also the servers of the person's Claude Code settings; off — the session's set is exactly
    # what it chose, and the agent does not get the person's mail or trackers unasked.
    inherit_mcp: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    # The workspace the ``workbench`` server starts bound to; NULL — the agent picks one itself.
    workspace: Mapped[str | None] = mapped_column(String(WORKSPACE_MAX), nullable=True)
    # The session's key on the installation's MCP servers. Random, not the id: SQLite gives a
    # deleted newest row's id to the next one, and a new session would inherit the old binding.
    mcp_key: Mapped[str] = mapped_column(String(MCP_KEY_MAX), nullable=False)
    # The CLI's session id for ``resume``; NULL until the first turn reports it.
    cli_session_id: Mapped[str | None] = mapped_column(String(CLI_SESSION_ID_MAX), nullable=True)
    status: Mapped[str] = mapped_column(String(STATUS_MAX), nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now, onupdate=utc_now)
    last_activity_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)


class ClaudeCodeTurn(Base):
    __tablename__ = "claude_code_turn"
    __table_args__ = (Index("ix_claude_code_turn_session_number", "session_id", "number", unique=True),)

    id: Mapped[int] = mapped_column(_ID, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        _ID,
        ForeignKey("claude_code_session.id", name="fk_claude_code_turn_session_id", ondelete="CASCADE"),
        nullable=False,
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(STATUS_MAX), nullable=False)
    result_subtype: Mapped[str | None] = mapped_column(String(RESULT_SUBTYPE_MAX), nullable=True)
    stop_reason: Mapped[str | None] = mapped_column(String(RESULT_SUBTYPE_MAX), nullable=True)
    is_error: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    num_turns: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_api_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The CLI's estimate; on a subscription it is for reference only.
    total_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    usage: Mapped[dict[str, Any] | None] = mapped_column(json_value(none_as_null=True), nullable=True)
    started_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(timestamp(), nullable=True)


class ClaudeCodeEvent(Base):
    __tablename__ = "claude_code_event"
    __table_args__ = (Index("ix_claude_code_event_session_id", "session_id", "id"),)

    id: Mapped[int] = mapped_column(_ID, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        _ID,
        ForeignKey("claude_code_session.id", name="fk_claude_code_event_session_id", ondelete="CASCADE"),
        nullable=False,
    )
    # NULL — an event between turns: a background task's report.
    turn_id: Mapped[int | None] = mapped_column(
        _ID,
        ForeignKey("claude_code_turn.id", name="fk_claude_code_event_turn_id", ondelete="CASCADE"),
        nullable=True,
    )
    type: Mapped[str] = mapped_column(String(EVENT_TYPE_MAX), nullable=False)
    subtype: Mapped[str | None] = mapped_column(String(EVENT_SUBTYPE_MAX), nullable=True)
    # A subagent's step; NULL — the main conversation.
    parent_tool_use_id: Mapped[str | None] = mapped_column(String(TOOL_USE_ID_MAX), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(json_value(), nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)


__all__ = ["ClaudeCodeEvent", "ClaudeCodeSession", "ClaudeCodeTurn"]
