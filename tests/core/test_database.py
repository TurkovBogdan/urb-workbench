"""Database runtime: init/close, session_scope."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncEngine

from src.core.config import Config
from src.core.database import (
    close_database,
    get_engine,
    init_database,
    session_scope,
    write_scope,
)



@pytest.fixture
def config() -> Config:
    return Config()


@pytest.fixture
async def db(config: Config):
    await init_database(config)
    try:
        yield
    finally:
        await close_database()


@pytest.mark.db
async def test_init_database_sets_engine(db):
    assert isinstance(get_engine(), AsyncEngine)


@pytest.mark.db
async def test_close_database_clears_engine(config: Config):
    await init_database(config)
    await close_database()
    assert get_engine() is None


@pytest.mark.db
async def test_engine_real_connection(db):
    engine = get_engine()
    assert engine is not None
    async with engine.connect() as conn:
        result = await conn.execute(text("select 1"))
        assert result.scalar() == 1


@pytest.mark.db
async def test_session_scope_commits(db):
    async with session_scope() as session:
        result = await session.execute(text("select 42"))
        assert result.scalar() == 42


@pytest.mark.db
async def test_session_scope_rollback_on_error(db):
    with pytest.raises(RuntimeError):
        async with session_scope() as session:
            await session.execute(text("select 1"))
            raise RuntimeError("boom")


async def _claim(codes: list[str]) -> list[str]:
    statement = text("update page set status = 'processing' where code in :codes returning code")
    async with write_scope() as session:
        claimed = (
            await session.execute(
                statement.bindparams(bindparam("codes", expanding=True)), {"codes": codes}
            )
        ).scalars().all()
        await asyncio.sleep(0)
        return sorted(claimed)


@pytest.mark.db
async def test_concurrent_write_scopes_over_the_in_memory_connection_take_turns(db):
    """The in-memory database is one connection every session shares: two transactions on it
    are one, and with SQLAlchemy 2.1 the second commit fails on the first one's open cursor
    ("SQL statements in progress"). The runtime makes them take turns."""
    async with get_engine().begin() as conn:
        await conn.execute(text("create table page (code text primary key, status text)"))
    async with write_scope() as session:
        for code in ("a", "b", "c", "d"):
            await session.execute(text("insert into page values (:code, 'pending')"), {"code": code})

    claimed = await asyncio.gather(_claim(["a", "b"]), _claim(["c"]), _claim(["d"]))

    assert claimed == [["a", "b"], ["c"], ["d"]]
    async with session_scope() as session:
        statuses = (await session.execute(text("select distinct status from page"))).scalars().all()
    assert statuses == ["processing"]


@pytest.mark.db
async def test_a_scope_nested_in_the_same_task_joins_its_turn(db):
    """A read opened inside a write of the same task joins the turn instead of waiting for it."""

    async def nested() -> int:
        async with write_scope():
            async with session_scope() as session:
                return (await session.execute(text("select 7"))).scalar()

    assert await asyncio.wait_for(nested(), timeout=5) == 7
