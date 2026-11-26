"""llm_providers: llm_providers_blocks table

Creates ``llm_providers_blocks`` — the content blocks of a session's timeline.
Column order mirrors ``src/modules/llm_providers/models/block.py``.

Revision ID: lpm_003_blocks
Revises: lpm_002_completions
Create Date: 2026-09-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import json_value, timestamp
from src.modules.llm_providers.constants import (
    KIND_MAX,
    ROLE_MAX,
    TOOL_CALL_ID_MAX,
    TOOL_NAME_MAX,
)

revision: str = "lpm_003_blocks"
down_revision: Union[str, None] = "lpm_002_completions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "llm_providers_blocks",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("session_id", _ID, nullable=False),
        sa.Column("completion_id", _ID, nullable=True),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=ROLE_MAX), nullable=False),
        sa.Column("kind", sa.String(length=KIND_MAX), nullable=False),
        sa.Column("content", json_value(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("tool_call_id", sa.String(length=TOOL_CALL_ID_MAX), nullable=True),
        sa.Column("tool_name", sa.String(length=TOOL_NAME_MAX), nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["llm_providers_sessions.id"],
            name="fk_llm_providers_blocks_session_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["completion_id"],
            ["llm_providers_completions.id"],
            name="fk_llm_providers_blocks_completion_id",
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_llm_providers_blocks_session_turn_position",
        "llm_providers_blocks",
        ["session_id", "turn_index", "position"],
    )
    op.create_index(
        "ix_llm_providers_blocks_completion", "llm_providers_blocks", ["completion_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_llm_providers_blocks_completion", table_name="llm_providers_blocks")
    op.drop_index(
        "ix_llm_providers_blocks_session_turn_position", table_name="llm_providers_blocks"
    )
    op.drop_table("llm_providers_blocks")
