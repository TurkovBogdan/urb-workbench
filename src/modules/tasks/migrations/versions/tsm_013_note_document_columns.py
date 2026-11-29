"""tasks: tasks_note takes the document's columns

The first of three revisions moving the documents of ``notes`` into ``tasks_note`` — the structure.
``tasks_note`` gets ``title``, ``description`` and ``body`` (``''`` by default), ``updated_at`` and
``deleted_at``. ``updated_at`` stays nullable until the next revision fills it from the documents;
the one after makes it required.

The columns stand where the model has them — the document right after ``task_code``, the times at
the end — on SQLite, where batch mode places a column only when it rebuilds the table, so the
revision has it rebuild. PostgreSQL alters in place and appends them at the end; nothing reads by
position.

Widths are written out rather than taken from ``constants.py``: a revision is a snapshot of the
schema as of its date.

Revision ID: tsm_013_note_document_columns
Revises: tsm_012_absorb_notes
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "tsm_013_note_document_columns"
down_revision: Union[str, None] = "tsm_012_absorb_notes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()


def _rebuild() -> str:
    """Batch mode's ``recreate`` here: SQLite rebuilds the table so that ``_placed`` can work."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "auto"


def _placed(anchor: str | None) -> dict[str, str]:
    """Where a new column goes — on SQLite only; without an anchor it goes to the end.

    Placement exists only when batch mode rebuilds the table; PostgreSQL alters in place, and
    alembic refuses ``insert_after`` there outright instead of ignoring it. The times get no anchor:
    alembic cannot place a column after one that is itself new at the end of the table, and the end
    in the order added is where they go anyway.
    """
    if anchor is None or op.get_bind().dialect.name != "sqlite":
        return {}
    return {"insert_after": anchor}


def _document_columns() -> list[tuple[sa.Column, str | None]]:
    """Each new column with the one it follows; built afresh per call — a column joins one table."""
    return [
        (sa.Column("title", sa.String(length=128), nullable=False, server_default=sa.text("''")), "task_code"),
        (sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")), "title"),
        (sa.Column("body", sa.String(length=65536), nullable=False, server_default=sa.text("''")), "description"),
        (sa.Column("updated_at", _TS, nullable=True), None),
        (sa.Column("deleted_at", _TS, nullable=True), None),
    ]


def upgrade() -> None:
    with op.batch_alter_table("tasks_note", recreate=_rebuild()) as batch_op:
        for column, anchor in _document_columns():
            batch_op.add_column(column, **_placed(anchor))


def downgrade() -> None:
    with op.batch_alter_table("tasks_note") as batch_op:
        for column, _anchor in reversed(_document_columns()):
            batch_op.drop_column(column.name)
