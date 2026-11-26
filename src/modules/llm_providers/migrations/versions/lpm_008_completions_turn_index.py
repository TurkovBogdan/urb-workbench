"""llm_providers: turn_index of a completion

Adds nullable ``llm_providers_completions.turn_index`` — the call's turn, by which the timeline
places every call of the tool loop, a refusal too. Rows older than this revision stay ``NULL``. In
an applied database the column stands after ``created_at``, in the model after ``session_id``.

Revision ID: lpm_008_completions_turn_index
Revises: lpm_007_blocks_tool_results
Create Date: 2026-11-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "lpm_008_completions_turn_index"
down_revision: Union[str, None] = "lpm_007_blocks_tool_results"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("llm_providers_completions", sa.Column("turn_index", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("llm_providers_completions") as batch_op:
        batch_op.drop_column("turn_index")
