"""research: research_index table

Creates ``research_index`` — a research, the root of the registry. Column order mirrors
``src/modules/research/models/research.py::Research``. ``group_code`` is nullable — NULL is «not
filed»; a purged group lets its researches go (``ON DELETE SET NULL``).

Revision ID: rsm_002_research
Revises: rsm_001_group
Create Date: 2026-11-23
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "rsm_002_research"
down_revision: Union[str, None] = "rsm_001_group"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "research_index"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("group_code", sa.String(length=10), nullable=True),
        sa.Column("title", sa.String(length=96), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("body", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.ForeignKeyConstraint(
            ["group_code"],
            ["research_group.code"],
            name="fk_research_index_group_code",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_research_index_group_code", _TABLE, ["group_code"])


def downgrade() -> None:
    op.drop_index("ix_research_index_group_code", table_name=_TABLE)
    op.drop_table(_TABLE)
