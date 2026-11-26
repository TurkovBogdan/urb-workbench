"""content_search: content_search_page table

Creates ``content_search_page`` — a page and its state: the status and the fingerprint of its
material; the text lies in ``content_search_page_body`` (``ctm_003``). Column order mirrors
``src/modules/content_search/models/page.py::ContentSearchPage``. Dedup is the unique
``url_hash``, deleted rows included: a repeated url brings its row back.

Revision ID: ctm_002_page
Revises: ctm_001_query
Create Date: 2026-11-22
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "ctm_002_page"
down_revision: Union[str, None] = "ctm_001_query"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "content_search_page"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("type", sa.String(length=16), nullable=False, server_default=sa.text("'web'")),
        sa.Column("url_hash", sa.String(length=22), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("host", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("status_at", _TS, nullable=False),
        sa.Column("title", sa.String(length=512), nullable=True),
        sa.Column("body_hash", sa.String(length=22), nullable=True),
        sa.Column("body_size", sa.Integer(), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("fetched_at", _TS, nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'done', 'error')",
            name="ck_content_search_page_status",
        ),
        sa.CheckConstraint("type IN ('web')", name="ck_content_search_page_type"),
        sa.CheckConstraint(
            "status <> 'done' OR body_hash IS NOT NULL", name="ck_content_search_page_done_body"
        ),
    )
    op.create_index("ux_content_search_page_url_hash", _TABLE, ["url_hash"], unique=True)
    op.create_index("ix_content_search_page_host", _TABLE, ["host"])
    op.create_index("ix_content_search_page_status", _TABLE, ["status"])
    op.create_index("ix_content_search_page_deleted_created", _TABLE, ["deleted_at", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_content_search_page_deleted_created", table_name=_TABLE)
    op.drop_index("ix_content_search_page_status", table_name=_TABLE)
    op.drop_index("ix_content_search_page_host", table_name=_TABLE)
    op.drop_index("ux_content_search_page_url_hash", table_name=_TABLE)
    op.drop_table(_TABLE)
