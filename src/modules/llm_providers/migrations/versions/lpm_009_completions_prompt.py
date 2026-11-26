"""llm_providers: system prompt of a completion

Adds nullable ``llm_providers_completions.system_prompt`` — the code of the system prompt the call
ran under: ``''`` — no prompt, ``NULL`` — not recorded (rows older than this revision, and a turn
with its own ``system``). The chat's timeline marks by it where the prompt changed. In an applied
database the column stands last, in the model after ``model``.

Revision ID: lpm_009_completions_prompt
Revises: lpm_008_completions_turn_index
Create Date: 2026-11-24
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "lpm_009_completions_prompt"
down_revision: Union[str, None] = "lpm_008_completions_turn_index"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "llm_providers_completions", sa.Column("system_prompt", sa.String(length=64), nullable=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("llm_providers_completions") as batch_op:
        batch_op.drop_column("system_prompt")
