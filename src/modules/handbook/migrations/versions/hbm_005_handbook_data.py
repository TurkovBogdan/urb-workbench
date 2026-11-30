"""handbook: the rows of the former tables move into the handbook tables

Copies every row — deleted ones too, with their marks — from the module's former tables into the
four built by ``hbm_001``–``hbm_004``, column for column, in the order of the foreign keys:
``codex`` → ``handbook``, ``codex_note`` → ``handbook_page`` (``codex_code`` → ``handbook_code``),
``codex_mount`` → ``handbook_mount``, ``codex_file`` → ``handbook_file`` (``note_code`` →
``page_code``). Codes, texts, times and order stay as they were: a reference by code keeps finding
its row. The former tables stay until ``hbm_008``, so a failure here leaves nothing lost.

The pages go in one statement, a child possibly before its parent: SQLite checks the references
after the whole upgrade (``AlembicRunner`` turns the check off around it), and PostgreSQL checks a
non-deferrable foreign key at the end of the statement.

The downgrade has nothing to undo: the revisions before it drop the tables filled here, and the
former tables still hold every row.

Revision ID: hbm_005_handbook_data
Revises: hbm_004_handbook_file
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "hbm_005_handbook_data"
down_revision: Union[str, None] = "hbm_004_handbook_file"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_HANDBOOK_COLUMNS = (
    "code, segment, title, description, body, color, icon, sort, deleted_at, created_at, updated_at"
)
_PAGE_TAIL = "parent_code, segment, title, description, body, sort, deleted_at, created_at, updated_at"
_MOUNT_TAIL = "workspace_code, sort, enabled, agent_can_edit, created_at"
_FILE_TAIL = "file_code, title, description, sort, created_at, updated_at"


def upgrade() -> None:
    op.execute(f"INSERT INTO handbook ({_HANDBOOK_COLUMNS}) SELECT {_HANDBOOK_COLUMNS} FROM codex")
    op.execute(
        f"INSERT INTO handbook_page (code, handbook_code, {_PAGE_TAIL}) "
        f"SELECT code, codex_code, {_PAGE_TAIL} FROM codex_note"
    )
    op.execute(
        f"INSERT INTO handbook_mount (handbook_code, {_MOUNT_TAIL}) "
        f"SELECT codex_code, {_MOUNT_TAIL} FROM codex_mount"
    )
    op.execute(
        f"INSERT INTO handbook_file (page_code, {_FILE_TAIL}) "
        f"SELECT note_code, {_FILE_TAIL} FROM codex_file"
    )


def downgrade() -> None:
    pass
