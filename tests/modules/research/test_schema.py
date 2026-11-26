"""The ``rsm_*`` chain builds the same six tables the models describe.

The models build the test schema (``create_all``), the migrations build every installation's: a
difference between the two is a schema the tests never see. Compared on file SQLite table by
table — column order, types, nullability and defaults, keys, foreign keys with their actions,
indexes and checks — and then what the checks and the cascades hold is tried on the migrated
schema.
"""

from __future__ import annotations

import re

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from src.core.config import Config
from src.core.database.migrations import AlembicRunner
from src.core.database.runtime import Base
from src.core.database.sqlite import WRITE_EXECUTION_OPTIONS, configure_sqlite

TABLES = (
    "research_group",
    "research_index",
    "research_area",
    "research_note",
    "research_source_query",
    "research_source_document",
)


def _sql(value: str | None) -> str | None:
    return None if value is None else re.sub(r"\s+", " ", value).strip()


def _shape(connection, table: str) -> dict:
    inspector = inspect(connection)
    return {
        "columns": [
            (c["name"], str(c["type"]), c["nullable"], _sql(c.get("default")))
            for c in inspector.get_columns(table)
        ],
        "pk": inspector.get_pk_constraint(table)["constrained_columns"],
        "fks": sorted(
            (
                fk["name"],
                tuple(fk["constrained_columns"]),
                fk["referred_table"],
                tuple(fk["referred_columns"]),
                fk["options"].get("ondelete"),
            )
            for fk in inspector.get_foreign_keys(table)
        ),
        "indexes": sorted(
            (ix["name"], tuple(ix["column_names"]), bool(ix["unique"]))
            for ix in inspector.get_indexes(table)
        ),
        "checks": sorted((ck["name"], _sql(ck["sqltext"])) for ck in inspector.get_check_constraints(table)),
    }


def _engine(path):
    config = Config(db_provider="sqlite", db_path=str(path))
    engine = create_async_engine(config.database_url, **config.engine_kwargs)
    configure_sqlite(engine, config)
    return engine


async def _migrated(path) -> dict:
    from src.apps.app.modules import build_modules

    engine = _engine(path)
    try:
        await AlembicRunner(modules=build_modules()).upgrade_head(engine)
        async with engine.connect() as connection:
            return {t: await connection.run_sync(_shape, t) for t in TABLES}
    finally:
        await engine.dispose()


async def _modelled(path) -> dict:
    import src.modules.research.models  # noqa: F401 — registers the tables

    engine = _engine(path)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=[Base.metadata.tables[t] for t in TABLES])
            )
        async with engine.connect() as connection:
            return {t: await connection.run_sync(_shape, t) for t in TABLES}
    finally:
        await engine.dispose()


@pytest.mark.db
async def test_the_migrations_build_the_tables_the_models_describe(tmp_path):
    migrated = await _migrated(tmp_path / "migrated.sqlite3")
    modelled = await _modelled(tmp_path / "modelled.sqlite3")

    for table in TABLES:
        assert migrated[table] == modelled[table], table


async def _execute(engine, sql: str) -> None:
    async with engine.connect() as connection:
        await connection.execution_options(**WRITE_EXECUTION_OPTIONS)
        async with connection.begin():
            await connection.execute(text(sql))


async def _count(engine, table: str) -> int:
    async with engine.connect() as connection:
        return (await connection.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()


_NOW = "CURRENT_TIMESTAMP"


def _tree_rows() -> list[str]:
    return [
        f"INSERT INTO research_group (code, title, created_at, updated_at) VALUES ('GGGGGGGGGG', 'G', {_NOW}, {_NOW})",
        "INSERT INTO research_index (code, group_code, title, created_at, updated_at) "
        f"VALUES ('RRRRRRRRRR', 'GGGGGGGGGG', 'R', {_NOW}, {_NOW})",
        "INSERT INTO research_area (code, research_code, title, created_at, updated_at) "
        f"VALUES ('AAAAAAAAAA', 'RRRRRRRRRR', 'A', {_NOW}, {_NOW})",
        "INSERT INTO research_note (code, research_code, kind, title, created_at, updated_at) "
        f"VALUES ('NNNNNNNNNN', 'RRRRRRRRRR', 'idea', 'N', {_NOW}, {_NOW})",
        "INSERT INTO research_source_query (code, research_code, area_code, search_code, query, created_at) "
        f"VALUES ('QQQQQQQQQQ', 'RRRRRRRRRR', 'AAAAAAAAAA', 'SSSSSSSSSS', 'q', {_NOW})",
        "INSERT INTO research_source_document (code, research_code, area_code, query_code, page_code, "
        f"created_at, updated_at) VALUES ('DDDDDDDDDD', 'RRRRRRRRRR', 'AAAAAAAAAA', 'QQQQQQQQQQ', "
        f"'PPPPPPPPPP', {_NOW}, {_NOW})",
    ]


@pytest.mark.db
async def test_the_migrated_checks_hold_the_kinds_states_and_scale(tmp_path):
    from src.apps.app.modules import build_modules

    engine = _engine(tmp_path / "app.sqlite3")
    try:
        await AlembicRunner(modules=build_modules()).upgrade_head(engine)
        for statement in _tree_rows():
            await _execute(engine, statement)

        with pytest.raises(IntegrityError):
            await _execute(
                engine,
                "INSERT INTO research_note (code, research_code, kind, title, created_at, updated_at) "
                f"VALUES ('MMMMMMMMMM', 'RRRRRRRRRR', 'gossip', 'N', {_NOW}, {_NOW})",
            )
        with pytest.raises(IntegrityError):
            await _execute(engine, "UPDATE research_source_document SET status = 'lost'")
        with pytest.raises(IntegrityError):
            await _execute(engine, "UPDATE research_source_document SET relevance = 11")
        await _execute(engine, "UPDATE research_source_document SET status = 'kept', relevance = 10")
        # One run lands in an area once, one page in a run once.
        with pytest.raises(IntegrityError):
            await _execute(
                engine,
                "INSERT INTO research_source_query (code, research_code, area_code, search_code, query, "
                f"created_at) VALUES ('Q2Q2Q2Q2Q2', 'RRRRRRRRRR', 'AAAAAAAAAA', 'SSSSSSSSSS', 'q', {_NOW})",
            )
    finally:
        await engine.dispose()


@pytest.mark.db
async def test_a_purged_research_takes_its_tree_and_a_purged_group_lets_it_go(tmp_path):
    """The foreign keys carry a purge: the migrated schema, with the checks on, cascades a research
    down its tree and sets the group of a research to NULL."""
    from src.apps.app.modules import build_modules

    engine = _engine(tmp_path / "app.sqlite3")
    try:
        await AlembicRunner(modules=build_modules()).upgrade_head(engine)
        for statement in _tree_rows():
            await _execute(engine, statement)

        await _execute(engine, "DELETE FROM research_group WHERE code = 'GGGGGGGGGG'")
        async with engine.connect() as connection:
            group = (
                await connection.execute(text("SELECT group_code FROM research_index WHERE code = 'RRRRRRRRRR'"))
            ).scalar_one()
        assert group is None

        await _execute(engine, "DELETE FROM research_index WHERE code = 'RRRRRRRRRR'")
        for table in TABLES[2:]:
            assert await _count(engine, table) == 0, table
    finally:
        await engine.dispose()
