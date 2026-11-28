"""claude_code: session, turn and event tables

Creates the module's three tables at once: a session, its turns and the events of its stream. The
columns mirror ``src/modules/claude_code/models.py``; the widths are literals, so a later change of
a constant does not rewrite an applied revision.

Revision ID: clm_001_tables
Revises:
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import json_value, timestamp

revision: str = "clm_001_tables"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
_EMPTY = sa.text("''")


def upgrade() -> None:
    op.create_table(
        "claude_code_session",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False, server_default=_EMPTY),
        sa.Column("cwd", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("permission_mode", sa.String(length=32), nullable=False),
        sa.Column("system_prompt_append", sa.Text(), nullable=False, server_default=_EMPTY),
        sa.Column("mcp_servers", json_value(), nullable=False),
        sa.Column("workspace", sa.String(length=64), nullable=True),
        sa.Column("mcp_key", sa.String(length=64), nullable=False),
        sa.Column("cli_session_id", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("last_activity_at", _TS, nullable=False),
        sa.UniqueConstraint("mcp_key", name="uq_claude_code_session_mcp_key"),
    )
    op.create_index("ix_claude_code_session_activity", "claude_code_session", ["last_activity_at"])

    op.create_table(
        "claude_code_turn",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column(
            "session_id",
            _ID,
            sa.ForeignKey("claude_code_session.id", name="fk_claude_code_turn_session_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("result_subtype", sa.String(length=64), nullable=True),
        sa.Column("stop_reason", sa.String(length=64), nullable=True),
        sa.Column("is_error", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("num_turns", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("duration_api_ms", sa.Integer(), nullable=True),
        sa.Column("total_cost_usd", sa.Float(), nullable=True),
        sa.Column("usage", json_value(none_as_null=True), nullable=True),
        sa.Column("started_at", _TS, nullable=False),
        sa.Column("finished_at", _TS, nullable=True),
    )
    op.create_index(
        "ix_claude_code_turn_session_number", "claude_code_turn", ["session_id", "number"], unique=True
    )

    op.create_table(
        "claude_code_event",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column(
            "session_id",
            _ID,
            sa.ForeignKey("claude_code_session.id", name="fk_claude_code_event_session_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "turn_id",
            _ID,
            sa.ForeignKey("claude_code_turn.id", name="fk_claude_code_event_turn_id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("subtype", sa.String(length=64), nullable=True),
        sa.Column("parent_tool_use_id", sa.String(length=128), nullable=True),
        sa.Column("payload", json_value(), nullable=False),
        sa.Column("created_at", _TS, nullable=False),
    )
    op.create_index("ix_claude_code_event_session_id", "claude_code_event", ["session_id", "id"])


def downgrade() -> None:
    op.drop_index("ix_claude_code_event_session_id", table_name="claude_code_event")
    op.drop_table("claude_code_event")
    op.drop_index("ix_claude_code_turn_session_number", table_name="claude_code_turn")
    op.drop_table("claude_code_turn")
    op.drop_index("ix_claude_code_session_activity", table_name="claude_code_session")
    op.drop_table("claude_code_session")
