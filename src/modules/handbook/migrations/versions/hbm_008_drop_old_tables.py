"""handbook: the module's former tables are dropped

The last revision of the move: ``hbm_005`` copied every row into the handbook tables, and the
former ones — ``codex_file``, ``codex_mount``, ``codex_note``, ``codex`` — go, children first,
their indexes and constraints with them. No table of the former name stays.

The downgrade builds the former tables back as ``cxm_001``–``cxm_005`` left them, with their own
names of keys, indexes and constraints, and copies the rows back from the handbook tables, which
the revisions before it then drop.

Revision ID: hbm_008_drop_old_tables
Revises: hbm_007_interface_keys
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "hbm_008_drop_old_tables"
down_revision: Union[str, None] = "hbm_007_interface_keys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_LIVE = sa.text("deleted_at IS NULL")
_LIVE_CHILD = sa.text("parent_code IS NOT NULL AND deleted_at IS NULL")
_LIVE_TOP = sa.text("parent_code IS NULL AND deleted_at IS NULL")
_FORMER_TABLES = ("codex_file", "codex_mount", "codex_note", "codex")

_HANDBOOK_COLUMNS = (
    "code, segment, title, description, body, color, icon, sort, deleted_at, created_at, updated_at"
)
_PAGE_TAIL = "parent_code, segment, title, description, body, sort, deleted_at, created_at, updated_at"
_MOUNT_TAIL = "workspace_code, sort, enabled, agent_can_edit, created_at"
_FILE_TAIL = "file_code, title, description, sort, created_at, updated_at"


def upgrade() -> None:
    for table in _FORMER_TABLES:
        op.drop_table(table)


def _create_former_tables() -> None:
    op.create_table(
        "codex",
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
        "ux_codex_segment", "codex", ["segment"], unique=True, sqlite_where=_LIVE, postgresql_where=_LIVE
    )
    op.create_table(
        "codex_note",
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("codex_code", sa.String(length=10), nullable=False),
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
            ["codex_code"], ["codex.code"], name="fk_codex_note_codex_code", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["parent_code"], ["codex_note.code"], name="fk_codex_note_parent_code", ondelete="CASCADE"
        ),
        sa.CheckConstraint("code <> parent_code", name="ck_codex_note_not_own_parent"),
    )
    op.create_index(
        "ux_codex_note_parent_segment",
        "codex_note",
        ["parent_code", "segment"],
        unique=True,
        sqlite_where=_LIVE_CHILD,
        postgresql_where=_LIVE_CHILD,
    )
    op.create_index(
        "ux_codex_note_top_segment",
        "codex_note",
        ["codex_code", "segment"],
        unique=True,
        sqlite_where=_LIVE_TOP,
        postgresql_where=_LIVE_TOP,
    )
    op.create_index("ix_codex_note_parent_sort", "codex_note", ["parent_code", "sort"])
    op.create_index("ix_codex_note_codex_sort", "codex_note", ["codex_code", "parent_code", "sort"])
    op.create_table(
        "codex_mount",
        sa.Column("codex_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("workspace_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text("500")),
        sa.Column("agent_can_edit", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(
            ["codex_code"], ["codex.code"], name="fk_codex_mount_codex_code", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["workspace_code"],
            ["workspaces.code"],
            name="fk_codex_mount_workspace_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_codex_mount_workspace_sort", "codex_mount", ["workspace_code", "sort"])
    op.create_table(
        "codex_file",
        sa.Column("note_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("file_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=256), nullable=False, server_default=sa.text("''")),
        sa.Column("description", sa.String(length=256), nullable=False, server_default=sa.text("''")),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text("500")),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["note_code"], ["codex_note.code"], name="fk_codex_file_note_code", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["file_code"],
            ["core_storage_file.code"],
            name="fk_codex_file_file_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_codex_file_file_code", "codex_file", ["file_code"])


def downgrade() -> None:
    _create_former_tables()
    op.execute(f"INSERT INTO codex ({_HANDBOOK_COLUMNS}) SELECT {_HANDBOOK_COLUMNS} FROM handbook")
    op.execute(
        f"INSERT INTO codex_note (code, codex_code, {_PAGE_TAIL}) "
        f"SELECT code, handbook_code, {_PAGE_TAIL} FROM handbook_page"
    )
    op.execute(
        f"INSERT INTO codex_mount (codex_code, {_MOUNT_TAIL}) "
        f"SELECT handbook_code, {_MOUNT_TAIL} FROM handbook_mount"
    )
    op.execute(
        f"INSERT INTO codex_file (note_code, {_FILE_TAIL}) "
        f"SELECT page_code, {_FILE_TAIL} FROM handbook_file"
    )
