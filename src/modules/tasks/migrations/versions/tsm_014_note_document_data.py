"""tasks: the documents of notes move into tasks_note

The second of three revisions — the data. Every row of ``tasks_note`` takes its document's title,
description, text, times and deletion mark from ``notes``. A document no task holds does not move:
it leaves with ``notes`` in the next revision. The creation time is the document's: when the note
was written, not when its row was linked — the two match for all notes but one in the live base.

Correlated subqueries rather than ``UPDATE … FROM``: one statement for SQLite and PostgreSQL.

The downgrade has nothing to undo: ``notes`` still holds the documents, and the revision before
drops the columns filled here.

Revision ID: tsm_014_note_document_data
Revises: tsm_013_note_document_columns
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "tsm_014_note_document_data"
down_revision: Union[str, None] = "tsm_013_note_document_columns"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DOCUMENT_COLUMNS = ("title", "description", "body", "created_at", "updated_at", "deleted_at")


def upgrade() -> None:
    taken_from_the_document = ", ".join(
        f"{column} = (SELECT notes.{column} FROM notes WHERE notes.code = tasks_note.note_code)"
        for column in _DOCUMENT_COLUMNS
    )
    op.execute(
        f"UPDATE tasks_note SET {taken_from_the_document} "
        "WHERE EXISTS (SELECT 1 FROM notes WHERE notes.code = tasks_note.note_code)"
    )


def downgrade() -> None:
    pass
