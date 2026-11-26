"""research: research_area table

Creates ``research_area`` — an area of a research with its brief (``objective`` / ``scope`` /
``expectations``) and its synthesis (``body``). Column order mirrors
``src/modules/research/models/area.py::ResearchArea``. A purged research takes its areas with it.

Revision ID: rsm_003_area
Revises: rsm_002_research
Create Date: 2026-11-23
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "rsm_003_area"
down_revision: Union[str, None] = "rsm_002_research"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "research_area"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("research_code", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(length=96), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("objective", sa.String(length=1024), nullable=False, server_default=sa.text("''")),
        sa.Column("scope", sa.String(length=1024), nullable=False, server_default=sa.text("''")),
        sa.Column("expectations", sa.String(length=1024), nullable=False, server_default=sa.text("''")),
        sa.Column("body", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.ForeignKeyConstraint(
            ["research_code"],
            ["research_index.code"],
            name="fk_research_area_research_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_research_area_research_code", _TABLE, ["research_code"])


def downgrade() -> None:
    op.drop_index("ix_research_area_research_code", table_name=_TABLE)
    op.drop_table(_TABLE)
