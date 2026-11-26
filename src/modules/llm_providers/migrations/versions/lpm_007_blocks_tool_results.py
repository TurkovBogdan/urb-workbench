"""llm_providers: llm_providers_blocks_tool_results table

Creates ``llm_providers_blocks_tool_results`` — the results of tool calls, one per block
``tool_use``. Column order mirrors ``src/modules/llm_providers/models/tool_result.py``.

Revision ID: lpm_007_blocks_tool_results
Revises: lpm_006_system_prompt
Create Date: 2026-11-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "lpm_007_blocks_tool_results"
down_revision: Union[str, None] = "lpm_006_system_prompt"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "llm_providers_blocks_tool_results",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("block_id", _ID, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("is_error", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["block_id"],
            ["llm_providers_blocks.id"],
            name="fk_llm_providers_blocks_tool_results_block_id",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("block_id", name="uq_llm_providers_blocks_tool_results_block_id"),
    )


def downgrade() -> None:
    op.drop_table("llm_providers_blocks_tool_results")
