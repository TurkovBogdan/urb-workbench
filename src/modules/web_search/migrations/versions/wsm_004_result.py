"""web_search: web_search_result table

Creates ``web_search_result`` — a line of a run's results, the link between a run and a page.
Column order mirrors ``src/modules/web_search/models/result.py::WebSearchResult``. Both foreign
keys cascade; the unique pair skips a repeated page silently and serves reading by run.

Revision ID: wsm_004_result
Revises: wsm_003_page_body
Create Date: 2026-11-29
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import json_value, timestamp

revision: str = "wsm_004_result"
down_revision: Union[str, None] = "wsm_003_page_body"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "web_search_result"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("search_code", sa.String(length=10), nullable=False),
        sa.Column("page_code", sa.String(length=10), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("meta", json_value(none_as_null=True), nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["search_code"],
            ["web_search.code"],
            name="fk_web_search_result_search_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["page_code"],
            ["web_search_page.code"],
            name="fk_web_search_result_page_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ux_web_search_result_search_page", _TABLE, ["search_code", "page_code"], unique=True
    )
    op.create_index("ix_web_search_result_page_code", _TABLE, ["page_code"])


def downgrade() -> None:
    op.drop_index("ix_web_search_result_page_code", table_name=_TABLE)
    op.drop_index("ux_web_search_result_search_page", table_name=_TABLE)
    op.drop_table(_TABLE)
