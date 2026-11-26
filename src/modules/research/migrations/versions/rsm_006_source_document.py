"""research: research_source_document table

Creates ``research_source_document`` — a source: a page a search found, and its review. Column
order mirrors ``src/modules/research/models/source_document.py::ResearchSourceDocument``.
``page_code`` is a soft reference to ``content_search_page`` without a foreign key; the three
references up the tree cascade. The status list and the relevance scale are written out: a
revision is a snapshot of the schema as of its date.

Revision ID: rsm_006_source_document
Revises: rsm_005_source_query
Create Date: 2026-11-23
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "rsm_006_source_document"
down_revision: Union[str, None] = "rsm_005_source_query"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "research_source_document"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("research_code", sa.String(length=10), nullable=False),
        sa.Column("area_code", sa.String(length=10), nullable=False),
        sa.Column("query_code", sa.String(length=10), nullable=False),
        sa.Column("page_code", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("relevance", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("note", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.ForeignKeyConstraint(
            ["research_code"],
            ["research_index.code"],
            name="fk_research_source_document_research_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["area_code"],
            ["research_area.code"],
            name="fk_research_source_document_area_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["query_code"],
            ["research_source_query.code"],
            name="fk_research_source_document_query_code",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('error', 'pending', 'kept', 'filtered')",
            name="ck_research_source_document_status",
        ),
        sa.CheckConstraint(
            "relevance BETWEEN 1 AND 10", name="ck_research_source_document_relevance"
        ),
    )
    op.create_index(
        "ux_research_source_document_query_page", _TABLE, ["query_code", "page_code"], unique=True
    )
    op.create_index("ix_research_source_document_research_code", _TABLE, ["research_code"])
    op.create_index("ix_research_source_document_area_code", _TABLE, ["area_code"])
    op.create_index("ix_research_source_document_page_code", _TABLE, ["page_code"])


def downgrade() -> None:
    op.drop_index("ix_research_source_document_page_code", table_name=_TABLE)
    op.drop_index("ix_research_source_document_area_code", table_name=_TABLE)
    op.drop_index("ix_research_source_document_research_code", table_name=_TABLE)
    op.drop_index("ux_research_source_document_query_page", table_name=_TABLE)
    op.drop_table(_TABLE)
