"""llm_providers: llm_providers_sessions table

Creates ``llm_providers_sessions`` — the root of a dialogue; calls and blocks point here, so the
revision comes first. Column order mirrors ``src/modules/llm_providers/models/session.py``.

Revision ID: lpm_001_sessions
Revises:
Create Date: 2026-09-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import json_value, timestamp
from src.modules.llm_providers.constants import STATUS_MAX, TITLE_MAX

revision: str = "lpm_001_sessions"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "llm_providers_sessions",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("type", sa.String(length=STATUS_MAX), nullable=False),
        sa.Column("title", sa.String(length=TITLE_MAX), nullable=True),
        sa.Column("status", sa.String(length=STATUS_MAX), nullable=False),
        sa.Column("meta", json_value(), nullable=False),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
    )
    op.create_index("ix_llm_providers_sessions_created", "llm_providers_sessions", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_llm_providers_sessions_created", table_name="llm_providers_sessions")
    op.drop_table("llm_providers_sessions")
