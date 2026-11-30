"""A kind's texts, walked piece by piece in the order of the primary key.

The cursor is the key of the last row a piece took: the next piece starts after it, so a row
added meanwhile is still met if its key comes later, and none is met twice. Deleted rows are
walked like the others — the trash is material too. A row about to be written is read once more
on its own (``text_row``): the piece was read before its rows are written one by one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import Select, func, inspect, select, tuple_

from src.core.database import session_scope

if TYPE_CHECKING:
    from src.modules.content_repair.kinds import Key, TextKind


@dataclass(frozen=True)
class TextRow:
    """A row's key and its texts by column; a text the row does not have is ``None``."""

    key: Key
    texts: dict[str, str | None]


async def text_count(kind: TextKind) -> int:
    """How many rows the kind holds — deleted ones too."""
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(kind.model))).scalar_one()


async def text_piece(kind: TextKind, *, after: Key | None, limit: int) -> list[TextRow]:
    """Up to ``limit`` rows of the kind whose key comes after ``after`` — from the first with
    ``None``."""
    key_columns = inspect(kind.model).primary_key
    statement = _texts(kind)
    if after is not None:
        statement = statement.where(tuple_(*key_columns) > tuple_(*after))
    return await _rows(kind, statement.order_by(*key_columns).limit(limit))


async def text_row(kind: TextKind, key: Key) -> TextRow | None:
    """One row of the kind as it is now; ``None`` — it is gone."""
    key_columns = inspect(kind.model).primary_key
    rows = await _rows(kind, _texts(kind).where(tuple_(*key_columns) == tuple_(*key)))
    return rows[0] if rows else None


def _texts(kind: TextKind) -> Select:
    """The keys and the texts of the kind's rows, joined tables included."""
    key_columns = inspect(kind.model).primary_key
    statement = select(*key_columns, *kind.columns).select_from(kind.model)
    for joined, onclause in kind.joins:
        statement = statement.outerjoin(joined, onclause)
    return statement


async def _rows(kind: TextKind, statement: Select) -> list[TextRow]:
    key_count = len(inspect(kind.model).primary_key)
    names = [column.key for column in kind.columns]
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [
        TextRow(key=tuple(row[:key_count]), texts=dict(zip(names, row[key_count:], strict=True)))
        for row in rows
    ]


__all__ = ["TextRow", "text_count", "text_piece", "text_row"]
