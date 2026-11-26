"""research: research_group table

Creates ``research_group`` — a group of researches, the person's layout of the registry. Column
order mirrors ``src/modules/research/models/group.py::ResearchGroup``. String PK ``code`` (a bare
hex of length 10, upper case); deletion is logical (``deleted_at``).

Widths are written out rather than taken from ``constants.py``: a revision is a snapshot of the
schema as of its date.

Revision ID: rsm_001_group
Revises:
Create Date: 2026-11-23
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "rsm_001_group"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "research_group"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=96), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("icon", sa.String(length=64), nullable=False, server_default=sa.text("''")),
        sa.Column("color", sa.String(length=32), nullable=False, server_default=sa.text("''")),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text("500")),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
    )


def downgrade() -> None:
    op.drop_table(_TABLE)
