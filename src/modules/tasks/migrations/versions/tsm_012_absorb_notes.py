"""tasks: the notes chain joins the tasks chain — one head for the task notes and their documents

A merge revision without DDL. The documents of the task notes move into ``tasks_note`` in the
three revisions that follow, and the ``notes`` module leaves the build. Its revisions ``ntm_001``
and ``ntm_002`` moved into this folder as they were: their ids sit in ``alembic_version`` of every
installation, and a fresh one still needs their tables — ``tsm_010`` and ``tsm_011`` put their FKs
on ``notes.code``. After this revision ``alembic_version`` holds one head for both chains, and
``ntm_002`` leaves it.

Revision ID: tsm_012_absorb_notes
Revises: tsm_011_file, ntm_002_notes_list_index
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

revision: str = "tsm_012_absorb_notes"
down_revision: Union[str, Sequence[str], None] = ("tsm_011_file", "ntm_002_notes_list_index")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
