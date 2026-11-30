"""handbook: the materials' navigation keeps the person's settings under handbook keys

Two keys of ``core_interface_settings`` named the module's former name: the width of the
materials' navigation and the switch that shows deleted pages in their places. They become
``interface_handbook_nav_width`` and ``interface_handbook_show_deleted``, the value as it was. A
row exists only for a value the person changed — a default is never stored — so a missing row
stays missing.

The rename must come before the first start on the new code: on startup ``core_interface`` deletes
the rows whose keys its registry no longer knows, and the person's choice would be lost.

``core_interface_settings`` comes from ``cim_001_settings``, the head (and the root) of its chain,
and a ``depends_on`` may not point at a head. On a database being built from nothing that table
may come after this revision — then there is nothing to rename, and the revision does nothing.

Revision ID: hbm_007_interface_keys
Revises: hbm_006_file_owner_type
Create Date: 2026-11-30
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "hbm_007_interface_keys"
down_revision: Union[str, None] = "hbm_006_file_owner_type"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "core_interface_settings"
_RENAMED = (
    ("interface_codex_nav_width", "interface_handbook_nav_width"),
    ("interface_codex_show_deleted", "interface_handbook_show_deleted"),
)


def _rename(pairs: Sequence[tuple[str, str]]) -> None:
    if not sa.inspect(op.get_bind()).has_table(_TABLE):
        return
    for old, new in pairs:
        op.execute(
            sa.text(f'UPDATE {_TABLE} SET "key" = :new WHERE "key" = :old').bindparams(
                old=old, new=new
            )
        )


def upgrade() -> None:
    _rename(_RENAMED)


def downgrade() -> None:
    _rename([(new, old) for old, new in _RENAMED])
