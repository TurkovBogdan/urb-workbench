"""claude_code: inherit_mcp column on claude_code_session

A session connects only the installation's servers it chose (``--strict-mcp-config``); the flag lets
it also take the servers of the person's Claude Code settings (``~/.claude.json``, the project's
``.mcp.json``). Existing rows get ``false``.

Revision ID: clm_002_inherit_mcp
Revises: clm_001_tables
Create Date: 2026-11-26
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "clm_002_inherit_mcp"
down_revision: Union[str, None] = "clm_001_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "claude_code_session",
        sa.Column("inherit_mcp", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    with op.batch_alter_table("claude_code_session") as batch:
        batch.drop_column("inherit_mcp")
