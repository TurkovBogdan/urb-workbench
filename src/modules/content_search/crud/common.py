"""What every CRUD file of the module shares: the dialect's upsert, cutting text to a column,
drawing a free code."""

from __future__ import annotations

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.content_search.codes import new_code
from src.modules.content_search.constants import CODE_ATTEMPTS


def insert_for(session: AsyncSession):
    """The dialect's ``INSERT … ON CONFLICT``: one construct, a different module per dialect."""
    return sqlite_insert if session.bind.dialect.name == "sqlite" else pg_insert


def cut(value: str | None, limit: int) -> str | None:
    """A text cut to its column: SQLite would keep the tail, PostgreSQL would refuse the row."""
    return value if value is None or len(value) <= limit else value[:limit]


async def free_code(session: AsyncSession, model) -> str:
    """A code no row of ``model`` holds, deleted rows included."""
    for _ in range(CODE_ATTEMPTS):
        code = new_code()
        if not await session.scalar(select(exists().where(model.code == code))):
            return code
    raise RuntimeError(
        f"No free {model.__tablename__} code after {CODE_ATTEMPTS} draws — the generator is broken."
    )


__all__ = ["cut", "free_code", "insert_for"]
