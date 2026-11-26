"""research: research_source_query table

Creates ``research_source_query`` — a search of an area, the link to a run of content_search.
Column order mirrors ``src/modules/research/models/source_query.py::ResearchSourceQuery``.
``search_code`` is a soft reference to ``content_search_query`` without a foreign key, so the
chain needs no ``depends_on`` on the ``ctm_*`` branch.

Revision ID: rsm_005_source_query
Revises: rsm_004_note
Create Date: 2026-11-23
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "rsm_005_source_query"
down_revision: Union[str, None] = "rsm_004_note"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "research_source_query"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("research_code", sa.String(length=10), nullable=False),
        sa.Column("area_code", sa.String(length=10), nullable=False),
        sa.Column("search_code", sa.String(length=10), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.ForeignKeyConstraint(
            ["research_code"],
            ["research_index.code"],
            name="fk_research_source_query_research_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["area_code"],
            ["research_area.code"],
            name="fk_research_source_query_area_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ux_research_source_query_area_search", _TABLE, ["area_code", "search_code"], unique=True
    )
    op.create_index("ix_research_source_query_research_code", _TABLE, ["research_code"])


def downgrade() -> None:
    op.drop_index("ix_research_source_query_research_code", table_name=_TABLE)
    op.drop_index("ux_research_source_query_area_search", table_name=_TABLE)
    op.drop_table(_TABLE)
