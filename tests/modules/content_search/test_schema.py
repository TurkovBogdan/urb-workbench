"""The ``ctm_*`` chain builds the same five tables the models describe.

The models build the test schema (``create_all``), the migrations build every installation's: a
difference between the two is a schema the tests never see. Compared on file SQLite table by
table — column order, types, nullability and defaults, keys, foreign keys with their actions,
indexes and checks — and then what the checks hold is tried on the migrated schema.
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
    "content_search_query",
    "content_search_page",
    "content_search_page_body",
    "content_search_query_result",
    "content_search_page_fetch",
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
    import src.modules.content_search.models  # noqa: F401 — registers the tables

    engine = _engine(path)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=[Base.metadata.tables[t] for t in TABLES]
                )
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


def _page(code: str, status: str, body_hash: str | None = None) -> str:
    hash_value = "NULL" if body_hash is None else f"'{body_hash}'"
    return (
        "INSERT INTO content_search_page (code, url_hash, url, host, status, status_at, body_hash, "
        f"created_at, updated_at) VALUES ('{code}', '{code}', 'https://{code}.example/', "
        f"'{code}.example', '{status}', CURRENT_TIMESTAMP, {hash_value}, CURRENT_TIMESTAMP, "
        "CURRENT_TIMESTAMP)"
    )


@pytest.mark.db
async def test_the_migrated_checks_hold_the_states(tmp_path):
    from src.apps.app.modules import build_modules

    engine = _engine(tmp_path / "app.sqlite3")
    try:
        await AlembicRunner(modules=build_modules()).upgrade_head(engine)
        await _execute(engine, _page("AAAAAAAAAA", "pending"))
        await _execute(engine, _page("BBBBBBBBBB", "done", body_hash="abc"))

        # ``done`` without material and an unknown status are refused
        with pytest.raises(IntegrityError):
            await _execute(engine, _page("CCCCCCCCCC", "done"))
        with pytest.raises(IntegrityError):
            await _execute(engine, _page("DDDDDDDDDD", "lost"))

        attempt = (
            "INSERT INTO content_search_page_fetch (page_code, fetch_engine, error, finished_at, "
            "created_at) VALUES ('AAAAAAAAAA', 'tavily', {error}, {finished}, CURRENT_TIMESTAMP)"
        )
        await _execute(engine, attempt.format(error="NULL", finished="NULL"))
        await _execute(engine, attempt.format(error="'blocked'", finished="CURRENT_TIMESTAMP"))
        # A code outside the vocabulary, and an error on an attempt still under way
        with pytest.raises(IntegrityError):
            await _execute(engine, attempt.format(error="'ConnectError'", finished="CURRENT_TIMESTAMP"))
        with pytest.raises(IntegrityError):
            await _execute(engine, attempt.format(error="'timeout'", finished="NULL"))
    finally:
        await engine.dispose()
