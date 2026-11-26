"""core_connectors: core_connectors_access.title

The connection's title came back together with the list of connections: a connector may have
several records (two instances of the scraper — direct and through a VPN), and the list must tell
them apart. ``null`` — a connection without a title.

Revision ID: ccm_002_access_title
Revises: ccm_001_access
Create Date: 2026-11-20
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ccm_002_access_title"
down_revision: Union[str, None] = "ccm_001_access"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "core_connectors_access"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("title", sa.String(length=96), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table(_TABLE) as batch_op:
        batch_op.drop_column("title")
