"""handbook: handbook_page table

Creates ``handbook_page`` — a page of a handbook's tree, an adjacency list: ``handbook_code`` →
handbook.code and ``parent_code`` → handbook_page.code, both ``ON DELETE CASCADE`` (a hard delete
takes the branch below). ``parent_code`` is ``NULL`` on the handbook's top level. The path is not
stored.

A segment is unique among live siblings, and that takes two partial unique indexes: a plain
``UNIQUE (parent_code, segment)`` does not compare ``NULL`` with ``NULL`` on SQLite or
PostgreSQL, so the top level is indexed by ``handbook_code`` instead.
``ck_handbook_page_not_own_parent`` is the one cycle the schema can see; longer cycles, the depth
limit and "the parent is in the same handbook" are the service's. The columns, types and defaults
are those of ``cxm_002``.

Revision ID: hbm_002_handbook_page
Revises: hbm_001_handbook
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "hbm_002_handbook_page"
down_revision: Union[str, None] = "hbm_001_handbook"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_LIVE_CHILD = sa.text("parent_code IS NOT NULL AND deleted_at IS NULL")
_LIVE_TOP = sa.text("parent_code IS NULL AND deleted_at IS NULL")


def upgrade() -> None:
    op.create_table(
        "handbook_page",
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("handbook_code", sa.String(length=10), nullable=False),
        sa.Column("parent_code", sa.String(length=10), nullable=True),
        sa.Column("segment", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("body", sa.String(length=65536), nullable=False, server_default=sa.text("''")),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text("500")),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["handbook_code"],
            ["handbook.code"],
            name="fk_handbook_page_handbook_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_code"],
            ["handbook_page.code"],
            name="fk_handbook_page_parent_code",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("code <> parent_code", name="ck_handbook_page_not_own_parent"),
    )
    op.create_index(
        "ux_handbook_page_parent_segment",
        "handbook_page",
        ["parent_code", "segment"],
        unique=True,
        sqlite_where=_LIVE_CHILD,
        postgresql_where=_LIVE_CHILD,
    )
    op.create_index(
        "ux_handbook_page_top_segment",
        "handbook_page",
        ["handbook_code", "segment"],
        unique=True,
        sqlite_where=_LIVE_TOP,
        postgresql_where=_LIVE_TOP,
    )
    op.create_index("ix_handbook_page_parent_sort", "handbook_page", ["parent_code", "sort"])
    op.create_index(
        "ix_handbook_page_handbook_sort",
        "handbook_page",
        ["handbook_code", "parent_code", "sort"],
    )


def downgrade() -> None:
    op.drop_index("ix_handbook_page_handbook_sort", table_name="handbook_page")
    op.drop_index("ix_handbook_page_parent_sort", table_name="handbook_page")
    op.drop_index("ux_handbook_page_top_segment", table_name="handbook_page")
    op.drop_index("ux_handbook_page_parent_segment", table_name="handbook_page")
    op.drop_table("handbook_page")
