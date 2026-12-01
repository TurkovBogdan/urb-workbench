"""What every write of the module shares: its transaction, the dialect's upsert, a text cut to
its column, a free code."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import write_scope
from src.modules.web_search.codes import new_code
from src.modules.web_search.constants import CODE_ATTEMPTS


@asynccontextmanager
async def writing(session: AsyncSession | None) -> AsyncIterator[AsyncSession]:
    """The caller's transaction when it passes one — writes that must land together — or a scope
    of the function's own."""
    if session is not None:
        yield session
        return
    async with write_scope() as own:
        yield own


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


__all__ = ["cut", "free_code", "insert_for", "writing"]
