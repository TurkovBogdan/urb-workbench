"""content_search: content_search_page_fetch.retry — the round an attempt belongs to

A page that failed for a temporary reason goes back to ``pending`` and is fetched again by the
``retry`` task after a pause, as many times as the ``fetch_retries`` setting allows. ``retry`` is
the number of the round: 0 — a search run or a manual refetch, k — the k-th automatic retry. A
round holds up to two attempts (the primary and the fallback route), so the number cannot be
derived from the codes or the times of the log. Every existing attempt was a round 0.

Revision ID: ctm_006_page_fetch_retry
Revises: ctm_005_page_fetch
Create Date: 2026-11-22
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ctm_006_page_fetch_retry"
down_revision: Union[str, None] = "ctm_005_page_fetch"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "content_search_page_fetch"


def upgrade() -> None:
    op.add_column(
        _TABLE, sa.Column("retry", sa.Integer(), nullable=False, server_default=sa.text("0"))
    )


def downgrade() -> None:
    with op.batch_alter_table(_TABLE) as batch_op:
        batch_op.drop_column("retry")
