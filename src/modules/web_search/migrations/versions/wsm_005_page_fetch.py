"""web_search: web_search_page_fetch table

Creates ``web_search_page_fetch`` — the fetch log, a row per attempt to get a page. Column order
mirrors ``src/modules/web_search/models/page_fetch.py::WebSearchPageFetch``. The error list is
the vocabulary as of this date; a new code comes with a revision of its own. ``fetch_access_id``
has no foreign key on purpose: the connection belongs to ``core_connectors``. ``retry`` is the
round an attempt belongs to: 0 — a search run or a manual refetch, k — the k-th automatic retry;
a round holds up to two attempts (the primary and the fallback route), so the number cannot be
derived from the codes or the times of the log.

Revision ID: wsm_005_page_fetch
Revises: wsm_004_result
Create Date: 2026-11-29
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "wsm_005_page_fetch"
down_revision: Union[str, None] = "wsm_004_result"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "web_search_page_fetch"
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
        sa.Column("retry", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error", sa.String(length=32), nullable=True),
        sa.Column("error_status", sa.Integer(), nullable=True),
        sa.Column("error_text", sa.String(length=1024), nullable=True),
        sa.Column("finished_at", _TS, nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["page_code"],
            ["web_search_page.code"],
            name="fk_web_search_page_fetch_page_code",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(f"error IN ({_ERRORS})", name="ck_web_search_page_fetch_error"),
        sa.CheckConstraint(
            "error IS NULL OR finished_at IS NOT NULL",
            name="ck_web_search_page_fetch_error_finished",
        ),
    )
    op.create_index("ix_web_search_page_fetch_page", _TABLE, ["page_code", "id"])


def downgrade() -> None:
    op.drop_index("ix_web_search_page_fetch_page", table_name=_TABLE)
    op.drop_table(_TABLE)
