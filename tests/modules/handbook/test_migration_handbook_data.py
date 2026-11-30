"""Migrations ``hbm_005``–``hbm_008``: the rows of the module's former tables move into the
handbook tables, the storage owners and the interface keys follow them, and the former tables go.

What can go quietly wrong is the data: a row left behind, a deleted page coming back alive, a page
under the wrong parent, a mount losing its switch or its place, a file losing its page, an owner
left under the former type (the reconciliation would release it as unheld), a person's setting lost
under a key the registry no longer knows. So the former schema is seeded the way live bases look —
a handbook in the bin, a branch three levels deep with a deleted leaf, mounts switched on and off, a
text at full width, files with live and released owners, settings changed by the person — and
every row is compared after the move, after the move back and after the move again. Rows of other
owner types and other settings are left alone. Both providers: PostgreSQL enforces ``VARCHAR(n)``
and checks every foreign key, SQLite runs the chain with the check off and verifies it after.
"""

from __future__ import annotations

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from src.core.config import Config
from src.core.database.migrations import AlembicRunner
from src.core.database.sqlite import WRITE_EXECUTION_OPTIONS, configure_sqlite, foreign_keys_disabled

_FORMER_SCHEMA = "cxm_005_file"
_LAST = "hbm_008_drop_old_tables"
_FULL_BODY = "ж" * 65536
_TABLES = {"handbook", "handbook_page", "handbook_mount", "handbook_file"}
_FORMER_TABLES = {"codex", "codex_note", "codex_mount", "codex_file"}

_WORKSPACE = "AAAAAAAAAA"
_OTHER_WORKSPACE = "BBBBBBBBBB"
_TASK = "TTTTTTTTTT"
_LIVE = "C000000001"
_BINNED = "C000000002"

# code, segment, title, description, body, color, icon, sort, created_at, updated_at, deleted_at
_HANDBOOKS = [
    (_LIVE, "python", "Python", "когда читать", _FULL_BODY, "blue", "code", 500,
     "2026-10-09 10:00:00", "2026-11-01 12:00:00", None),
    (_BINNED, "jquery", "jQuery", "", "Не использовать.", "", "", 700,
     "2026-10-10 10:00:00", "2026-10-11 10:00:00", "2026-10-12 10:00:00"),
]
# code, handbook, parent, segment, title, description, body, sort, created_at, updated_at, deleted_at
_PAGES = [
    ("N000000001", _LIVE, None, "test", "Тесты", "фабрики и фикстуры", "раздел", 600,
     "2026-10-09 11:00:00", "2026-10-09 11:00:00", None),
    ("N000000002", _LIVE, "N000000001", "factories", "Фабрики", "", "текст", 500,
     "2026-10-09 12:00:00", "2026-10-20 12:00:00", None),
    ("N000000003", _LIVE, "N000000002", "naming", "Имена", "", "лист", 500,
     "2026-10-09 13:00:00", "2026-10-21 13:00:00", "2026-10-22 13:00:00"),
    ("N000000004", _LIVE, None, "old", "Старое", "", "", 495,
     "2026-10-09 14:00:00", "2026-10-09 14:00:00", "2026-10-23 14:00:00"),
    ("N000000005", _BINNED, None, "plugins", "Плагины", "", "Список", 500,
     "2026-10-10 11:00:00", "2026-10-10 11:00:00", None),
]
# handbook, workspace, sort, enabled, agent_can_edit, created_at
_MOUNTS = [
    (_LIVE, _WORKSPACE, 600, 1, 0, "2026-10-09 15:00:00"),
    (_LIVE, _OTHER_WORKSPACE, 500, 0, 0, "2026-10-09 16:00:00"),
    (_BINNED, _WORKSPACE, 400, 1, 1, "2026-10-10 15:00:00"),
]
# page, file, title, description, sort, created_at, updated_at
_FILES = [
    ("N000000001", "F000000001", "Схема", "слои модулей", 600, "2026-10-11 10:00:00", "2026-10-12 10:00:00"),
    ("N000000002", "F000000002", "", "", 500, "2026-10-11 11:00:00", "2026-10-11 11:00:00"),
]
# file, owner type, owner id, deleted_at — a released owner keeps its history, a task's owner stays a task's.
_OWNERS = [
    ("F000000001", "CODEX", "N000000001", None),
    ("F000000002", "CODEX", "N000000002", "2026-10-13 10:00:00"),
    ("F000000001", "TASK", _TASK, None),
]
# key, value as stored — a row stands only for a value the person changed.
_SETTINGS = [
    ("interface_codex_nav_width", "355"),
    ("interface_codex_show_deleted", "true"),
    ("interface_theme", '"dark"'),
]
_RENAMED_KEYS = {
    "interface_codex_nav_width": "interface_handbook_nav_width",
    "interface_codex_show_deleted": "interface_handbook_show_deleted",
}


async def _migrate(engine, runner: AlembicRunner, target: str, *, down: bool = False) -> None:
    def run(connection):
        connection.execution_options(**WRITE_EXECUTION_OPTIONS)
        with foreign_keys_disabled(connection):
            cfg = runner._build_config(connection)
            (command.downgrade if down else command.upgrade)(cfg, target)

    async with engine.connect() as connection:
        await connection.run_sync(run)


async def _rows(engine, sql: str, **params) -> list:
    async with engine.connect() as connection:
        await connection.execution_options(**WRITE_EXECUTION_OPTIONS)
        async with connection.begin():
            result = await connection.execute(text(sql), params)
            if not result.returns_rows:
                return []
            # SQLite answers a boolean with 1/0, PostgreSQL with True/False: compare them as ints.
            return [
                tuple(int(value) if isinstance(value, bool) else value for value in row)
                for row in result.fetchall()
            ]


async def _tables(engine) -> set[str]:
    async with engine.connect() as connection:
        return set(await connection.run_sync(lambda c: inspect(c).get_table_names()))


async def _heads(engine) -> set[str]:
    return {row[0] for row in await _rows(engine, "SELECT version_num FROM alembic_version")}


def _moment(value: str | None) -> str:
    # A literal, not a parameter: asyncpg wants a datetime for a timestamp, SQLite keeps the text.
    return "NULL" if value is None else f"'{value}'"


async def _seed_former_schema(engine) -> None:
    for workspace in (_WORKSPACE, _OTHER_WORKSPACE):
        await _rows(
            engine,
            "INSERT INTO workspaces (code, title, description, icon, color, sort, created_at, updated_at) "
            f"VALUES ('{workspace}', 'W', '', '', '', 500, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
        )
    for code, segment, title, description, body, color, icon, sort, created, updated, deleted in _HANDBOOKS:
        await _rows(
            engine,
            "INSERT INTO codex (code, segment, title, description, body, color, icon, sort, "
            "created_at, updated_at, deleted_at) VALUES (:code, :segment, :title, :description, "
            f":body, :color, :icon, :sort, {_moment(created)}, {_moment(updated)}, {_moment(deleted)})",
            code=code, segment=segment, title=title, description=description, body=body,
            color=color, icon=icon, sort=sort,
        )
    for code, handbook, parent, segment, title, description, body, sort, created, updated, deleted in _PAGES:
        await _rows(
            engine,
            "INSERT INTO codex_note (code, codex_code, parent_code, segment, title, description, body, "
            "sort, created_at, updated_at, deleted_at) VALUES (:code, :handbook, :parent, :segment, "
            f":title, :description, :body, :sort, {_moment(created)}, {_moment(updated)}, "
            f"{_moment(deleted)})",
            code=code, handbook=handbook, parent=parent, segment=segment, title=title,
            description=description, body=body, sort=sort,
        )
    for handbook, workspace, sort, enabled, agent_can_edit, created in _MOUNTS:
        await _rows(
            engine,
            "INSERT INTO codex_mount (codex_code, workspace_code, sort, enabled, agent_can_edit, "
            f"created_at) VALUES (:handbook, :workspace, :sort, :enabled, :agent_can_edit, "
            f"{_moment(created)})",
            handbook=handbook, workspace=workspace, sort=sort, enabled=bool(enabled),
            agent_can_edit=bool(agent_can_edit),
        )
    for page, file_code, title, description, sort, created, updated in _FILES:
        await _rows(
            engine,
            "INSERT INTO core_storage_file (code, store, sha256, type, size, mime, extension, created_at) "
            f"VALUES ('{file_code}', 'public', '{file_code * 6}{file_code[:4]}', 'text', 1, "
            "'text/plain', '.txt', CURRENT_TIMESTAMP)",
        )
        await _rows(
            engine,
            "INSERT INTO codex_file (note_code, file_code, title, description, sort, created_at, "
            f"updated_at) VALUES (:page, :file, :title, :description, :sort, {_moment(created)}, "
            f"{_moment(updated)})",
            page=page, file=file_code, title=title, description=description, sort=sort,
        )
    for file_code, owner_type, owner_id, deleted in _OWNERS:
        await _rows(
            engine,
            "INSERT INTO core_storage_file_owner (file_code, owner_type, owner_id, owner_key, "
            "original_filename, original_extension, deleted_at, created_at) VALUES (:file, :type, :id, "
            f"'', 'scheme', '.txt', {_moment(deleted)}, CURRENT_TIMESTAMP)",
            file=file_code, type=owner_type, id=owner_id,
        )
    for key, value in _SETTINGS:
        await _rows(
            engine,
            "INSERT INTO core_interface_settings (key, value, created_at, updated_at) "
            f"VALUES (:key, '{value}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            key=key,
        )


def _expected_handbooks() -> list[tuple]:
    return [
        (code, segment, title, description, len(body), color, icon, sort, created, updated, deleted)
        for code, segment, title, description, body, color, icon, sort, created, updated, deleted in _HANDBOOKS
    ]


def _expected_pages() -> list[tuple]:
    return [
        (code, handbook, parent, segment, title, description, len(body), sort, created, updated, deleted)
        for code, handbook, parent, segment, title, description, body, sort, created, updated, deleted in _PAGES
    ]


def _expected_owners(*, moved: bool) -> list[tuple]:
    def owner_type(stored: str) -> str:
        return "HANDBOOK" if moved and stored == "CODEX" else stored

    return sorted(
        (file_code, owner_type(stored), owner_id, deleted)
        for file_code, stored, owner_id, deleted in _OWNERS
    )


def _expected_settings(*, moved: bool) -> list[tuple]:
    return sorted(
        (_RENAMED_KEYS.get(key, key) if moved else key, value) for key, value in _SETTINGS
    )


_TIMES = "CAST(created_at AS TEXT), CAST(updated_at AS TEXT)"


async def _handbooks(engine, table: str) -> list[tuple]:
    return await _rows(
        engine,
        "SELECT code, segment, title, description, length(body), color, icon, sort, "
        f"{_TIMES}, CAST(deleted_at AS TEXT) FROM {table} ORDER BY code",
    )


async def _pages(engine, table: str, handbook_column: str) -> list[tuple]:
    return await _rows(
        engine,
        f"SELECT code, {handbook_column}, parent_code, segment, title, description, length(body), "
        f"sort, {_TIMES}, CAST(deleted_at AS TEXT) FROM {table} ORDER BY code",
    )


async def _mounts(engine, table: str, handbook_column: str) -> list[tuple]:
    return await _rows(
        engine,
        f"SELECT {handbook_column}, workspace_code, sort, enabled, agent_can_edit, "
        f"CAST(created_at AS TEXT) FROM {table} ORDER BY {handbook_column}, workspace_code",
    )


async def _files(engine, table: str, page_column: str) -> list[tuple]:
    return await _rows(
        engine,
        f"SELECT {page_column}, file_code, title, description, sort, {_TIMES} FROM {table} "
        f"ORDER BY {page_column}",
    )


async def _owners(engine) -> list[tuple]:
    return await _rows(
        engine,
        "SELECT file_code, owner_type, owner_id, CAST(deleted_at AS TEXT) FROM core_storage_file_owner "
        "ORDER BY file_code, owner_type, owner_id",
    )


async def _settings(engine) -> list[tuple]:
    return await _rows(
        engine, "SELECT key, CAST(value AS TEXT) FROM core_interface_settings ORDER BY key"
    )


async def _assert_moved(engine) -> None:
    tables = await _tables(engine)
    assert _TABLES <= tables
    assert not _FORMER_TABLES & tables
    assert await _handbooks(engine, "handbook") == _expected_handbooks()
    assert await _rows(engine, f"SELECT body FROM handbook WHERE code = '{_LIVE}'") == [(_FULL_BODY,)]
    assert await _pages(engine, "handbook_page", "handbook_code") == _expected_pages()
    assert await _mounts(engine, "handbook_mount", "handbook_code") == sorted(_MOUNTS)
    assert await _files(engine, "handbook_file", "page_code") == _FILES
    assert await _owners(engine) == _expected_owners(moved=True)
    assert await _settings(engine) == _expected_settings(moved=True)
    heads = await _heads(engine)
    assert _LAST in heads
    assert _FORMER_SCHEMA not in heads


async def _assert_former(engine) -> None:
    tables = await _tables(engine)
    assert _FORMER_TABLES <= tables
    assert not _TABLES & tables
    assert await _handbooks(engine, "codex") == _expected_handbooks()
    assert await _pages(engine, "codex_note", "codex_code") == _expected_pages()
    assert await _mounts(engine, "codex_mount", "codex_code") == sorted(_MOUNTS)
    assert await _files(engine, "codex_file", "note_code") == _FILES
    assert await _owners(engine) == _expected_owners(moved=False)
    assert await _settings(engine) == _expected_settings(moved=False)
    assert _FORMER_SCHEMA in await _heads(engine)


async def _cycle(engine) -> None:
    from src.apps.app.modules import build_modules

    runner = AlembicRunner(modules=build_modules())
    await _migrate(engine, runner, "heads")
    await _migrate(engine, runner, _FORMER_SCHEMA, down=True)
    await _seed_former_schema(engine)
    await _assert_former(engine)

    await _migrate(engine, runner, "heads")
    await _assert_moved(engine)

    # Back: the former tables take every row again, the owners and the keys their former names.
    await _migrate(engine, runner, _FORMER_SCHEMA, down=True)
    await _assert_former(engine)

    # And over again: nothing doubled, nothing lost.
    await _migrate(engine, runner, "heads")
    await _assert_moved(engine)

    # The cascades of the new tables: a handbook takes its pages, their files and its mounts.
    await _rows(engine, f"DELETE FROM handbook WHERE code = '{_LIVE}'")
    assert await _rows(engine, "SELECT code FROM handbook_page ORDER BY code") == [("N000000005",)]
    assert await _rows(engine, "SELECT count(*) FROM handbook_file") == [(0,)]
    assert await _rows(engine, "SELECT handbook_code FROM handbook_mount") == [(_BINNED,)]


@pytest.mark.db
async def test_sqlite_moves_the_former_rows_into_the_handbook_tables_and_back(tmp_path):
    config = Config(db_provider="sqlite", db_path=str(tmp_path / "app.sqlite3"))
    engine = create_async_engine(config.database_url, **config.engine_kwargs)
    configure_sqlite(engine, config)
    try:
        await _cycle(engine)
    finally:
        await engine.dispose()


@pytest.mark.heavy
async def test_postgres_moves_the_former_rows_into_the_handbook_tables_and_back(config: Config):
    engine = create_async_engine(config.database_url)
    try:
        await _cycle(engine)
    finally:
        await engine.dispose()
