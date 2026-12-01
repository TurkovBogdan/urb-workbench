"""research: research_note table

Creates ``research_note`` — a typed note of a research. Column order mirrors
``src/modules/research/models/note.py::ResearchNote``. The kind list is written out: a revision is
a snapshot of the schema as of its date.

Revision ID: rsm_004_note
Revises: rsm_003_area
Create Date: 2026-11-23
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "rsm_004_note"
down_revision: Union[str, None] = "rsm_003_area"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()
_TABLE = "research_note"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("research_code", sa.String(length=10), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=96), nullable=False),
        sa.Column("description", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("body", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("created_at", _TS, nullable=False),
        sa.Column("updated_at", _TS, nullable=False),
        sa.Column("deleted_at", _TS, nullable=True),
        sa.ForeignKeyConstraint(
            ["research_code"],
            ["research_index.code"],
            name="fk_research_note_research_code",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "kind IN ('result', 'idea', 'question', 'memory', 'decision', 'clarification')",
            name="ck_research_note_kind",
        ),
    )
    op.create_index("ix_research_note_research_code", _TABLE, ["research_code"])


def downgrade() -> None:
    op.drop_index("ix_research_note_research_code", table_name=_TABLE)
    op.drop_table(_TABLE)
