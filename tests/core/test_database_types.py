"""Portable column types: what ``json_value`` stores for Python ``None``."""

from __future__ import annotations

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, insert, select
from sqlalchemy.ext.asyncio import create_async_engine

from src.core.database.types import json_value

_METADATA = MetaData()
_ROWS = Table(
    "json_rows",
    _METADATA,
    Column("id", Integer, primary_key=True),
    Column("plain", json_value(), nullable=True),
    Column("nullable", json_value(none_as_null=True), nullable=True),
)


@pytest.fixture
async def engine():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(_METADATA.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.mark.db
async def test_none_is_sql_null_only_where_the_column_asks_for_it(engine):
    async with engine.begin() as conn:
        await conn.execute(insert(_ROWS).values(id=1, plain=None, nullable=None))
        plain_is_null = await conn.scalar(select(_ROWS.c.plain.is_(None)))
        nullable_is_null = await conn.scalar(select(_ROWS.c.nullable.is_(None)))

    # The default keeps the JSON ``null`` literal: ``IS NULL`` does not see it
    assert plain_is_null is False
    assert nullable_is_null is True


@pytest.mark.db
async def test_a_value_round_trips_with_either_setting(engine):
    async with engine.begin() as conn:
        await conn.execute(
            insert(_ROWS).values(id=1, plain={"max_results": 10}, nullable={"reason": "ok"})
        )
        row = (await conn.execute(select(_ROWS.c.plain, _ROWS.c.nullable))).one()

    assert row.plain == {"max_results": 10}
    assert row.nullable == {"reason": "ok"}
