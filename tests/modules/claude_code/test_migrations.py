"""The ``clm_*`` chain builds exactly the module's models: tables, columns, indexes and constraints,
on a file SQLite with foreign keys on. PostgreSQL runs the same chain in the heavy full-tree test."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext

from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.migrations import AlembicRunner
from src.core.database.runtime import Base
from src.modules.claude_code.module import ClaudeCodeModule

pytestmark = pytest.mark.db

_PREFIX = "claude_code_"


def _table_of(item) -> str:
    obj = item[1] if isinstance(item, tuple) and len(item) > 1 else None
    if hasattr(obj, "table") and obj.table is not None:
        return obj.table.name
    if hasattr(obj, "name") and isinstance(item, tuple) and item[0].endswith("table"):
        return obj.name
    return item[2] if isinstance(item, tuple) and len(item) > 2 and isinstance(item[2], str) else ""


def _module_diffs(sync_conn) -> list:
    context = MigrationContext.configure(sync_conn, opts={"compare_type": False})
    out = []
    for diff in compare_metadata(context, Base.metadata):
        for item in diff if isinstance(diff, list) else [diff]:
            if _table_of(item).startswith(_PREFIX):
                out.append(item)
    return out


async def test_the_chain_builds_the_models(tmp_path: Path):
    config = Config(db_provider="sqlite", db_path=str(tmp_path / "app.sqlite3"))
    engine = await init_database(config)
    try:
        await AlembicRunner(modules=[ClaudeCodeModule()]).upgrade_head(engine)
        async with engine.connect() as conn:
            diffs = await conn.run_sync(_module_diffs)
    finally:
        await close_database()

    assert diffs == []
