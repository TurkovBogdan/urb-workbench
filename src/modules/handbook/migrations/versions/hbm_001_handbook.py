"""handbook: handbook table

Creates ``handbook`` — a handbook: development rules on one theme, the root of its tree of pages.
The first of four revisions that build the module's tables anew, by explicit definitions and
under their own names: renaming the former tables in place would rebuild them on SQLite anyway
(a constraint or an index cannot be renamed there) and would keep the former primary key names on
PostgreSQL. ``hbm_005`` moves the rows over, ``hbm_008`` drops the former tables.

The columns, types and defaults are those of ``cxm_001``: string PK ``code`` (a bare hex of
length 10), deletion by ``deleted_at``; ``ux_handbook_segment`` is a partial unique index over
live rows — a deleted handbook frees its segment. Widths are written out rather than taken from
``constants.py``: a revision is a snapshot of the schema as of its date.

Revision ID: hbm_001_handbook
Revises: cxm_005_file
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "hbm_001_handbook"
down_revision: Union[str, None] = "cxm_005_file"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_LIVE = sa.text("deleted_at IS NULL")


def upgrade() -> None:
    op.create_table(
        "handbook",
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("segment", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("body", sa.String(length=65536), nullable=False, server_default=sa.text("''")),
        sa.Column("color", sa.String(length=32), nullable=False, server_default=sa.text("''")),
        sa.Column("icon", sa.String(length=64), nullable=False, server_default=sa.text("''")),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text("500")),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
    )
    op.create_index(
        "ux_handbook_segment",
        "handbook",
        ["segment"],
        unique=True,
        sqlite_where=_LIVE,
        postgresql_where=_LIVE,
    )


def downgrade() -> None:
    op.drop_index("ux_handbook_segment", table_name="handbook")
    op.drop_table("handbook")
