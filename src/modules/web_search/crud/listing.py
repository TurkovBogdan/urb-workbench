"""What the lists of runs and pages share: the text filter, compared in Python.

``lower()`` and ``LIKE`` of SQLite fold the case of ASCII only, so a Cyrillic filter would match
case-sensitively there and case-insensitively on PostgreSQL. The text is compared here instead,
over the codes and texts of the rows the other filters left, read in the list's order. SQL then
gets back only the codes of the page shown: a ``code IN (…)`` over every match binds a parameter per
row, and a filter that matches most of the pages — tens of thousands — would pass the limit of one
statement (32 767 parameters in asyncpg, 32 766 in a default build of SQLite).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import Select


async def codes_holding_text(session: AsyncSession, statement: Select, text: str) -> list[str]:
    """The codes of the rows of ``statement`` — it selects a code and a text, in this order — whose
    text holds ``text``, the case folded; in the statement's order."""
    needle = text.casefold()
    rows = await session.execute(statement)
    return [code for code, value in rows.all() if needle in value.casefold()]


async def rows_by_codes_in_order(session: AsyncSession, model: Any, codes: Sequence[str]) -> list[Any]:
    """The rows of ``model`` for ``codes`` — one page of a list — in the order of the codes."""
    if not codes:
        return []
    found = await session.execute(select(model).where(model.code.in_(codes)))
    by_code = {row.code: row for row in found.scalars()}
    return [by_code[code] for code in codes if code in by_code]


__all__ = ["codes_holding_text", "rows_by_codes_in_order"]
