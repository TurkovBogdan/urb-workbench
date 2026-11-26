"""content_search: content_search_query_result table

Creates ``content_search_query_result`` — a line of a run's results, the link between a run and
a page. Column order mirrors
``src/modules/content_search/models/query_result.py::ContentSearchQueryResult``. Both foreign
keys cascade; the unique pair skips a repeated page silently and serves reading by run.

Revision ID: ctm_004_query_result
Revises: ctm_003_page_body
Create Date: 2026-11-22
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import json_value, timestamp

revision: str = "ctm_004_query_result"
down_revision: Union[str, None] = "ctm_003_page_body"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "content_search_query_result"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("query_code", sa.String(length=10), nullable=False),
        sa.Column("page_code", sa.String(length=10), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("meta", json_value(none_as_null=True), nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["query_code"],
            ["content_search_query.code"],
            name="fk_content_search_query_result_query_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["page_code"],
            ["content_search_page.code"],
            name="fk_content_search_query_result_page_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ux_content_search_query_result_query_page", _TABLE, ["query_code", "page_code"], unique=True
    )
    op.create_index("ix_content_search_query_result_page_code", _TABLE, ["page_code"])


def downgrade() -> None:
    op.drop_index("ix_content_search_query_result_page_code", table_name=_TABLE)
    op.drop_index("ux_content_search_query_result_query_page", table_name=_TABLE)
    op.drop_table(_TABLE)
