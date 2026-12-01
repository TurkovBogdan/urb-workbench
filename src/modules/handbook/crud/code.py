"""A fresh ``HANDBOOK@`` code — free in both tables that share the prefix.

A handbook and its page are found by one code, so a page drawing the code of a handbook would make
one of them unreachable, and neither table's primary key would notice. The draw is checked
against both inside the writer's transaction; a collision at 40 bits is rare enough that a retry
loop costs nothing, and it is bounded so a broken generator fails loudly instead of spinning.
"""

from __future__ import annotations

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.handbook.codes import new_code
from src.modules.handbook.models import Handbook, HandbookPage

_ATTEMPTS = 8


async def handbook_new_code(session: AsyncSession) -> str:
    """A code taken by no handbook and no page, deleted rows included."""
    for _ in range(_ATTEMPTS):
        code = new_code()
        taken = await session.scalar(
            select(
                or_(
                    exists().where(Handbook.code == code),
                    exists().where(HandbookPage.code == code),
                )
            )
        )
        if not taken:
            return code
    raise RuntimeError(
        f"No free HANDBOOK@ code after {_ATTEMPTS} draws — the generator is broken."
    )


__all__ = ["handbook_new_code"]
