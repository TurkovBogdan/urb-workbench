"""The change feed over task notes: ``tasks.note`` names the note and the task it belongs to.

Declared exactly as in production (``tasks.module.CHANGE_ENTITIES``). A note is one row — its text,
its place and its deletion mark — so every write to it is ``tasks.note``: soft delete and restore
arrive as ``updated``, only a final deletion is ``deleted``.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from src.core.config import Config
from src.core.database import close_database, init_database
from src.modules.core_changes.bus import bus
from src.modules.core_changes.capture import install
from src.modules.core_changes.entities import clear_entities, register_entity
from src.modules.tasks.crud import note as note_crud
from src.modules.tasks.crud.task import task_create
from src.modules.tasks.module import CHANGE_ENTITIES
from src.modules.workspace.crud.workspace import workspace_create

pytestmark = pytest.mark.db


@pytest.fixture
async def feed(config: Config, storage):
    engine = await init_database(config)
    from src.core.database.runtime import Base
    import src.modules.tasks.models  # noqa: F401 — the tasks tables, the storage's with them
    import src.modules.workspace.models  # noqa: F401 — target of the ``workspace_code`` FK

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    clear_entities()
    for entity in CHANGE_ENTITIES:
        register_entity(entity)
    install()
    try:
        async with bus.subscribe() as queue:

            async def drain() -> list[tuple[str, list[str], list[str]]]:
                await asyncio.sleep(0)
                out: list[dict] = []
                while not queue.empty():
                    out.extend(json.loads(queue.get_nowait().data)["changes"])
                return [
                    (change["event"], change["ids"], change["refs"])
                    for change in out
                    if change["entity"] == "tasks.note"
                ]

            yield drain
    finally:
        clear_entities()
        await close_database()


async def test_every_write_reaches_the_feed_under_the_note_and_its_task(feed):
    workspace = await workspace_create(title="Работа")
    task = await task_create(workspace_code=workspace.code, title="Выпуск")
    await feed()

    note = await note_crud.task_note_add(task_code=task.code, title="Схема")
    code, owner = f"TASK_NOTE@{note.code}", [f"TASK@{task.code}"]
    assert await feed() == [("created", [code], owner)]

    await note_crud.task_note_update(note.code, body="текст")
    await note_crud.task_note_delete(note.code)
    await note_crud.task_note_restore(note.code)
    assert await feed() == [("updated", [code], owner)] * 3

    await note_crud.task_note_purge(note.code)
    assert await feed() == [("deleted", [code], owner)]
