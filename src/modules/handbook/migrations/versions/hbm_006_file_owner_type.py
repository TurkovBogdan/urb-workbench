"""handbook: the pages' files are held by owners of type HANDBOOK

A page holds its files in ``core_storage`` as the owner ``("HANDBOOK", <page code>, "")``; under
the module's former name the type was ``CODEX``. Every owner row of that type is retyped, released
ones too, so the storage's history keeps telling who held a file. The page codes do not change.

``core_storage_file_owner`` comes from ``csm_002_file_owners``, the head of the storage's chain,
and a ``depends_on`` may not point at a head. On a database being built from nothing that table
may come after this revision — then there is no owner to retype, and the revision does nothing.

Revision ID: hbm_006_file_owner_type
Revises: hbm_005_handbook_data
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "hbm_006_file_owner_type"
down_revision: Union[str, None] = "hbm_005_handbook_data"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "core_storage_file_owner"
_FORMER_TYPE = "CODEX"
_TYPE = "HANDBOOK"


def _retype(old: str, new: str) -> None:
    if not sa.inspect(op.get_bind()).has_table(_TABLE):
        return
    op.execute(
        sa.text(f"UPDATE {_TABLE} SET owner_type = :new WHERE owner_type = :old").bindparams(
            old=old, new=new
        )
    )


def upgrade() -> None:
    _retype(_FORMER_TYPE, _TYPE)


def downgrade() -> None:
    _retype(_TYPE, _FORMER_TYPE)
