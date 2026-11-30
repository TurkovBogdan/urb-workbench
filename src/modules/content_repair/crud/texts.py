"""A kind's texts, walked piece by piece in the order of the primary key.

The cursor is the key of the last row a piece took: the next piece starts after it, so a row
added meanwhile is still met if its key comes later, and none is met twice. Deleted rows are
walked like the others — the trash is material too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import func, inspect, select, tuple_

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
    statement = select(*key_columns, *kind.columns).select_from(kind.model)
    for joined, onclause in kind.joins:
        statement = statement.outerjoin(joined, onclause)
    if after is not None:
        statement = statement.where(tuple_(*key_columns) > tuple_(*after))
    statement = statement.order_by(*key_columns).limit(limit)
    names = [column.key for column in kind.columns]
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [
        TextRow(
            key=tuple(row[: len(key_columns)]),
            texts=dict(zip(names, row[len(key_columns) :], strict=True)),
        )
        for row in rows
    ]


__all__ = ["TextRow", "text_count", "text_piece"]
