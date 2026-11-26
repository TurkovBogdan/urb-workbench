"""llm_providers: llm_providers_completions table

Creates ``llm_providers_completions`` — one provider call, successful or not.
Column order mirrors ``src/modules/llm_providers/models/completion.py``.

Revision ID: lpm_002_completions
Revises: lpm_001_sessions
Create Date: 2026-09-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import json_value, timestamp
from src.modules.llm_providers.constants import (
    ERROR_TYPE_MAX,
    FINISH_REASON_MAX,
    MODEL_MAX,
    PROVIDER_MAX,
    RESPONSE_ID_MAX,
    STATUS_MAX,
)

revision: str = "lpm_002_completions"
down_revision: Union[str, None] = "lpm_001_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "llm_providers_completions",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("session_id", _ID, nullable=False),
        sa.Column("provider", sa.String(length=PROVIDER_MAX), nullable=False),
        sa.Column("model", sa.String(length=MODEL_MAX), nullable=False),
        sa.Column("status", sa.String(length=STATUS_MAX), nullable=False),
        sa.Column("finish_reason", sa.String(length=FINISH_REASON_MAX), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("error_type", sa.String(length=ERROR_TYPE_MAX), nullable=True),
        sa.Column("provider_response_id", sa.String(length=RESPONSE_ID_MAX), nullable=True),
        sa.Column("usage", json_value(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["llm_providers_sessions.id"],
            name="fk_llm_providers_completions_session_id",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_llm_providers_completions_session_created",
        "llm_providers_completions",
        ["session_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_llm_providers_completions_session_created", table_name="llm_providers_completions"
    )
    op.drop_table("llm_providers_completions")
