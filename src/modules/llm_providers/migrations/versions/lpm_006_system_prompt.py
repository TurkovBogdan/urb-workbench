"""llm_providers: llm_providers_system_prompt table

Creates ``llm_providers_system_prompt`` — the system prompts; a group is required, a non-empty
group cannot be deleted (``RESTRICT``), a code is unique across the table. Column order mirrors
``src/modules/llm_providers/models/system_prompt.py``.

Revision ID: lpm_006_system_prompt
Revises: lpm_005_system_prompt_group
Create Date: 2026-09-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp
from src.modules.llm_providers.constants import (
    PROMPT_CODE_MAX,
    PROMPT_DESCRIPTION_MAX,
    PROMPT_TITLE_MAX,
    SORT_DEFAULT,
)

revision: str = "lpm_006_system_prompt"
down_revision: Union[str, None] = "lpm_005_system_prompt_group"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
_EMPTY = sa.text("''")


def upgrade() -> None:
    op.create_table(
        "llm_providers_system_prompt",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("group_id", _ID, nullable=False),
        sa.Column("code", sa.String(length=PROMPT_CODE_MAX), nullable=False),
        sa.Column("title", sa.String(length=PROMPT_TITLE_MAX), nullable=False),
        sa.Column(
            "description", sa.String(length=PROMPT_DESCRIPTION_MAX), nullable=False, server_default=_EMPTY
        ),
        sa.Column("text", sa.Text(), nullable=False, server_default=_EMPTY),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text(str(SORT_DEFAULT))),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["llm_providers_system_prompt_group.id"],
            name="fk_llm_providers_system_prompt_group_id",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("code", name="uq_llm_providers_system_prompt_code"),
    )
    op.create_index(
        "ix_llm_providers_system_prompt_by_group",
        "llm_providers_system_prompt",
        ["group_id", "sort"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_llm_providers_system_prompt_by_group", table_name="llm_providers_system_prompt"
    )
    op.drop_table("llm_providers_system_prompt")
