"""web_search: web_search_page_body table

Creates ``web_search_page_body`` — the text of a page, a row per page with material. Kept apart
from the page so that a status change and a rebuild of the page table never copy texts. The PK
is the page code and the child side of the foreign key at once.

Revision ID: wsm_003_page_body
Revises: wsm_002_page
Create Date: 2026-11-29
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "wsm_003_page_body"
down_revision: Union[str, None] = "wsm_002_page"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "web_search_page_body"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("page_code", sa.String(length=10), primary_key=True, nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["page_code"],
            ["web_search_page.code"],
            name="fk_web_search_page_body_page_code",
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table(_TABLE)
