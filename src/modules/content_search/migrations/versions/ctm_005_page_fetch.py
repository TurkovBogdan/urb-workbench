"""content_search: content_search_page_fetch table

Creates ``content_search_page_fetch`` — the fetch log, a row per attempt to get a page. Column
order mirrors ``src/modules/content_search/models/page_fetch.py::ContentSearchPageFetch``. The
error list is the vocabulary as of this date; a new code comes with a revision of its own.
``fetch_access_id`` has no foreign key on purpose: the connection belongs to ``core_connectors``.

Revision ID: ctm_005_page_fetch
Revises: ctm_004_query_result
Create Date: 2026-11-22
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "ctm_005_page_fetch"
down_revision: Union[str, None] = "ctm_004_query_result"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "content_search_page_fetch"
_ERRORS = (
    "'route_unavailable', 'engine_unreachable', 'engine_timeout', 'engine_rate_limited', "
    "'engine_rejected', 'engine_error', 'not_found', 'access_denied', 'blocked', "
    "'rate_limited', 'upstream_error', 'upstream_down', 'timeout', 'empty', 'unsupported', "
    "'fetch_failed', 'too_large', 'abandoned'"
)


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("page_code", sa.String(length=10), nullable=False),
        sa.Column("fetch_engine", sa.String(length=64), nullable=False),
        sa.Column("fetch_access_id", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(length=32), nullable=True),
        sa.Column("error_status", sa.Integer(), nullable=True),
        sa.Column("error_text", sa.String(length=1024), nullable=True),
        sa.Column("finished_at", _TS, nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["page_code"],
            ["content_search_page.code"],
            name="fk_content_search_page_fetch_page_code",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(f"error IN ({_ERRORS})", name="ck_content_search_page_fetch_error"),
        sa.CheckConstraint(
            "error IS NULL OR finished_at IS NOT NULL",
            name="ck_content_search_page_fetch_error_finished",
        ),
    )
    op.create_index("ix_content_search_page_fetch_page", _TABLE, ["page_code", "id"])


def downgrade() -> None:
    op.drop_index("ix_content_search_page_fetch_page", table_name=_TABLE)
    op.drop_table(_TABLE)
