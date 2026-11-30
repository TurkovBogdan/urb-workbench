"""handbook: handbook_mount table

Creates ``handbook_mount`` — a handbook's entry in a workspace: PK (``handbook_code``,
``workspace_code``), both FKs ``ON DELETE CASCADE``; ``sort`` orders the workspace's canvas,
``enabled`` (default true) says whether the handbook is switched on there — switching off keeps
the row and its place — and ``agent_can_edit`` (default true) whether the agent may write in it
there. The columns, types and defaults are those of ``cxm_003`` with ``cxm_004``, in the model's
order.

The FK on ``workspaces`` needs no ``depends_on``: ``cxm_003``, earlier in this chain, already waits
for ``wkm_001_workspaces``.

Revision ID: hbm_003_handbook_mount
Revises: hbm_002_handbook_page
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from src.core.database.types import timestamp

revision: str = "hbm_003_handbook_mount"
down_revision: Union[str, None] = "hbm_002_handbook_page"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TS = timestamp()


def upgrade() -> None:
    op.create_table(
        "handbook_mount",
        sa.Column("handbook_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("workspace_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default=sa.text("500")),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("agent_can_edit", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", _TS, nullable=False),
        sa.ForeignKeyConstraint(
            ["handbook_code"],
            ["handbook.code"],
            name="fk_handbook_mount_handbook_code",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_code"],
            ["workspaces.code"],
            name="fk_handbook_mount_workspace_code",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_handbook_mount_workspace_sort", "handbook_mount", ["workspace_code", "sort"]
    )


def downgrade() -> None:
    op.drop_index("ix_handbook_mount_workspace_sort", table_name="handbook_mount")
    op.drop_table("handbook_mount")
