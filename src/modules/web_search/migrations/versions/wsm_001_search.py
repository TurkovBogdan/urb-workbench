"""web_search: web_search table

Creates ``web_search`` — one search run. Column order mirrors
``src/modules/web_search/models/search.py::WebSearch``. String PK ``code`` (a bare hex of
length 10); deletion is logical (``deleted_at``). ``status_at`` is when the current status was
set — the reaper's clock.

Widths and the status list are written out rather than taken from ``constants.py``: a revision
is a snapshot of the schema as of its date.

Revision ID: wsm_001_search
Revises:
Create Date: 2026-11-29
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import json_value, timestamp

revision: str = "wsm_001_search"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "web_search"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("search_engine", sa.String(length=64), nullable=False),
        sa.Column("fetch_route", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("status_at", _TS, nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("params", json_value(none_as_null=True), nullable=True),
        sa.Column("error_status", sa.Integer(), nullable=True),
        sa.Column("error_text", sa.String(length=1024), nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'done', 'error')",
            name="ck_web_search_status",
        ),
    )
    op.create_index("ix_web_search_status_engine", _TABLE, ["status", "search_engine"])
    op.create_index("ix_web_search_deleted_created", _TABLE, ["deleted_at", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_web_search_deleted_created", table_name=_TABLE)
    op.drop_index("ix_web_search_status_engine", table_name=_TABLE)
    op.drop_table(_TABLE)
