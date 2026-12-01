"""tasks: tasks_note owns the task notes — its key is code, and the notes table is gone

The last of three revisions — the old goes. In ``tasks_note`` the key ``note_code`` becomes
``code``, as the key of every other entity of the module is named; its FK on ``notes`` goes, and
``updated_at``, filled by the revision before, becomes required. ``tasks_file.note_code`` — the
note a file was attached at — now points at ``tasks_note.code``, with the same ``ON DELETE
CASCADE``. Then ``notes`` and its index are dropped: no table of the old module stays.

On SQLite batch mode rebuilds both tables: a constraint cannot change in place there. The runner
turns the reference check off around the whole upgrade (``AlembicRunner``), so the rebuild's
``DROP TABLE`` fires no cascade, and the check after it finds every ``tasks_file.note_code`` among
the moved notes. PostgreSQL alters both in place.

The downgrade puts ``notes`` back from ``tasks_note`` — the document of every task note with its own
fields — and points both keys at it again. The FK of ``tasks_note`` comes back in a batch of its own: batch mode
keys a renamed column by its old name, and a constraint naming the new one would be dropped
silently.

Revision ID: tsm_015_drop_notes
Revises: tsm_014_note_document_data
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "tsm_015_drop_notes"
down_revision: Union[str, None] = "tsm_014_note_document_data"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_CODE = sa.String(length=10)
_NOTE_DOCUMENT_FK = "fk_tasks_note_note_code"
_FILE_NOTE_FK = "fk_tasks_file_note_code"
_DOCUMENT_COLUMNS = "title, description, body, deleted_at, created_at, updated_at"


def _point_file_notes_at(table: str, column: str) -> None:
    with op.batch_alter_table("tasks_file") as batch_op:
        batch_op.drop_constraint(_FILE_NOTE_FK, type_="foreignkey")
        batch_op.create_foreign_key(_FILE_NOTE_FK, table, ["note_code"], [column], ondelete="CASCADE")


def upgrade() -> None:
    with op.batch_alter_table("tasks_note") as batch_op:
        batch_op.drop_constraint(_NOTE_DOCUMENT_FK, type_="foreignkey")
        batch_op.alter_column("note_code", new_column_name="code", existing_type=_CODE)
        batch_op.alter_column("updated_at", existing_type=_TS, nullable=False)
    _point_file_notes_at("tasks_note", "code")
    op.drop_index("ix_notes_deleted_updated", table_name="notes")
    op.drop_table("notes")


def downgrade() -> None:
    op.create_table(
        "notes",
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("body", sa.String(length=65536), nullable=False, server_default=sa.text("''")),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
    )
    op.create_index("ix_notes_deleted_updated", "notes", ["deleted_at", "updated_at"])
    op.execute(
        f"INSERT INTO notes (code, {_DOCUMENT_COLUMNS}) SELECT code, {_DOCUMENT_COLUMNS} FROM tasks_note"
    )
    _point_file_notes_at("notes", "code")
    with op.batch_alter_table("tasks_note") as batch_op:
        batch_op.alter_column("code", new_column_name="note_code", existing_type=_CODE)
        batch_op.alter_column("updated_at", existing_type=_TS, nullable=True)
    with op.batch_alter_table("tasks_note") as batch_op:
        batch_op.create_foreign_key(_NOTE_DOCUMENT_FK, "notes", ["note_code"], ["code"], ondelete="CASCADE")
