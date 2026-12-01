"""handbook: handbook_file table

Creates ``handbook_file`` — a file of ``core_storage`` bound to a handbook page: one row per file
in a page (``(page_code, file_code)`` is the PK — a file is in a page once), its title and
description there, and its position among the page's files. The holder is a page, never a
handbook: the FK points at ``handbook_page``. Both FKs cascade; the cascade cannot release the
storage owner — the module's hard deletions do that. The columns, types and defaults are those of
``cxm_005``, the page's key named ``page_code``.

The FK on ``core_storage_file`` needs no ``depends_on``: ``cxm_005``, earlier in this chain,
already waits for ``csm_001_files``.

Revision ID: hbm_004_handbook_file
Revises: hbm_003_handbook_mount
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "hbm_004_handbook_file"
down_revision: Union[str, None] = "hbm_003_handbook_mount"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()


def upgrade() -> None:
    op.create_table(
        "handbook_file",
        sa.Column("page_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("file_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False, server_default=sa.text("''")),
        sa.Column(
            "description", sa.String(length=256), nullable=False, server_default=sa.text("''")
        ),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text("500")),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["page_code"],
            ["handbook_page.code"],
            name="fk_handbook_file_page_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["file_code"],
            ["core_storage_file.code"],
            name="fk_handbook_file_file_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_handbook_file_file_code", "handbook_file", ["file_code"])


def downgrade() -> None:
    op.drop_index("ix_handbook_file_file_code", table_name="handbook_file")
    op.drop_table("handbook_file")
