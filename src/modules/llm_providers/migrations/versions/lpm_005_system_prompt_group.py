"""llm_providers: llm_providers_system_prompt_group table

Creates ``llm_providers_system_prompt_group`` — the groups of system prompts. Column order mirrors
``src/modules/llm_providers/models/system_prompt_group.py``.

Revision ID: lpm_005_system_prompt_group
Revises: lpm_004_models
Create Date: 2026-09-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp
from src.modules.llm_providers.constants import (
    GROUP_COLOR_MAX,
    GROUP_ICON_MAX,
    PROMPT_DESCRIPTION_MAX,
    PROMPT_TITLE_MAX,
    SORT_DEFAULT,
)

revision: str = "lpm_005_system_prompt_group"
down_revision: Union[str, None] = "lpm_004_models"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
_EMPTY = sa.text("''")


def upgrade() -> None:
    op.create_table(
        "llm_providers_system_prompt_group",
        sa.Column("id", _ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=PROMPT_TITLE_MAX), nullable=False),
        sa.Column(
            "description", sa.String(length=PROMPT_DESCRIPTION_MAX), nullable=False, server_default=_EMPTY
        ),
        sa.Column("icon", sa.String(length=GROUP_ICON_MAX), nullable=False, server_default=_EMPTY),
        sa.Column("color", sa.String(length=GROUP_COLOR_MAX), nullable=False, server_default=_EMPTY),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text(str(SORT_DEFAULT))),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
    )
    op.create_index(
        "ix_llm_providers_system_prompt_group_sort", "llm_providers_system_prompt_group", ["sort"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_llm_providers_system_prompt_group_sort", table_name="llm_providers_system_prompt_group"
    )
    op.drop_table("llm_providers_system_prompt_group")
