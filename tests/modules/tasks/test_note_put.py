"""``task_note_put``: a note written under the code it already has, in the import's transaction."""

from __future__ import annotations

from datetime import datetime

import pytest

from src.core.database import write_scope
from src.modules.tasks.constants import NOTE_BODY_MAX, TYPE_SIMPLE
from src.modules.tasks.crud import task as task_crud
from src.modules.tasks.crud.note import task_note_add, task_note_delete, task_note_get, task_note_put

pytestmark = pytest.mark.db


@pytest.fixture
async def task(workspace):
    return await task_crud.task_create(workspace_code=workspace.code, title="Тарифы", type=TYPE_SIMPLE)


async def test_a_new_note_takes_the_given_code_task_place_and_date(task):
    async with write_scope() as s:
        await task_note_put("ABCDEF0123", task_code=task.code, sort=700, title="Схема", description="когда",
                            body="текст", created_at=datetime(2026, 1, 2, 3, 4, 5), session=s)

    row = await task_note_get("ABCDEF0123")
    assert (row.task_code, row.sort, row.title, row.description, row.body) == (
        task.code, 700, "Схема", "когда", "текст"
    )
    assert row.created_at == datetime(2026, 1, 2, 3, 4, 5)


async def test_an_existing_note_is_overwritten_and_revived(task):
    note = await task_note_add(task_code=task.code, title="Было", body="старое")
    await task_note_delete(note.code)

    async with write_scope() as s:
        await task_note_put(note.code, task_code=task.code, sort=300, title="Стало", body="новое", session=s)

    row = await task_note_get(note.code)
    assert row is not None and row.deleted_at is None
    assert (row.title, row.body, row.sort) == ("Стало", "новое", 300)


async def test_over_a_limit_nothing_is_written(task):
    with pytest.raises(ValueError):
        async with write_scope() as s:
            await task_note_put("ABCDEF0124", task_code=task.code, sort=500, title="x",
                                body="я" * (NOTE_BODY_MAX + 1), session=s)

    assert await task_note_get("ABCDEF0124", include_deleted=True) is None
