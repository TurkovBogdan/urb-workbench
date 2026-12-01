"""Task notes in CRUD — what each operation gives, and what a refusal leaves behind.

A refusal is checked by the state after it, not by its text alone: a write that validated half of
its values and touched the row before the second failed would refuse and still have written.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from src.core.database import session_scope
from src.modules.tasks.constants import (
    CODE_LEN,
    NOTE_BODY_MAX,
    NOTE_DESCRIPTION_MAX,
    NOTE_TITLE_MAX,
    SORT_DEFAULT,
    SORT_STEP,
    TYPE_SIMPLE,
)
from src.modules.tasks.crud import note as note_crud
from src.modules.tasks.crud import task as task_crud
from src.modules.tasks.errors import TASK_DELETED, TaskRuleError
from src.modules.tasks.models.note import TasksNote

pytestmark = pytest.mark.db


async def _count() -> int:
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(TasksNote))).scalar_one()


@pytest.fixture
async def task(workspace):
    return await task_crud.task_create(workspace_code=workspace.code, title="Тарифы", type=TYPE_SIMPLE)


# ── add ───────────────────────────────────────────────────────────────────────


async def test_a_simple_task_keeps_notes_too(task):
    note = await note_crud.task_note_add(
        task_code=task.code, title="  Схема  ", description="Когда открывать", body="# Схема\n"
    )

    stored = await note_crud.task_note_get(note.code)
    assert len(note.code) == CODE_LEN and note.code == note.code.upper()
    assert stored.task_code == task.code
    assert (stored.title, stored.description, stored.body) == ("Схема", "Когда открывать", "# Схема\n")
    assert stored.deleted_at is None


async def test_add_takes_each_field_up_to_its_limit(task):
    note = await note_crud.task_note_add(
        task_code=task.code,
        title="т" * NOTE_TITLE_MAX,
        description="о" * NOTE_DESCRIPTION_MAX,
        body="ж" * NOTE_BODY_MAX,
    )

    stored = await note_crud.task_note_get(note.code)
    assert (len(stored.title), len(stored.description), len(stored.body)) == (
        NOTE_TITLE_MAX,
        NOTE_DESCRIPTION_MAX,
        NOTE_BODY_MAX,
    )


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"title": "т" * (NOTE_TITLE_MAX + 1)}, f"limit is {NOTE_TITLE_MAX}"),
        ({"title": "Т", "description": "о" * (NOTE_DESCRIPTION_MAX + 1)}, f"limit is {NOTE_DESCRIPTION_MAX}"),
        ({"title": "Т", "body": "ж" * (NOTE_BODY_MAX + 1)}, f"limit is {NOTE_BODY_MAX}"),
        ({"title": "   "}, "title is empty"),
    ],
    ids=["title", "description", "body", "blank-title"],
)
async def test_add_refuses_and_writes_nothing(task, fields, message):
    with pytest.raises(ValueError, match=message):
        await note_crud.task_note_add(task_code=task.code, **fields)

    assert await _count() == 0


async def test_a_deleted_task_takes_no_new_note(task):
    await task_crud.task_delete(task.code)

    with pytest.raises(ValueError, match="does not exist \\(or is deleted\\)"):
        await note_crud.task_note_add(task_code=task.code, title="Схема")

    assert await _count() == 0


async def test_a_refusal_while_placing_the_note_writes_nothing(task, monkeypatch):
    async def broken(s, task_code):
        raise RuntimeError("place refused")

    monkeypatch.setattr(note_crud, "_sort_at_end", broken)

    with pytest.raises(RuntimeError, match="place refused"):
        await note_crud.task_note_add(task_code=task.code, title="Схема")

    assert await _count() == 0


# ── list and get ──────────────────────────────────────────────────────────────


async def test_notes_list_top_to_bottom_in_the_order_they_were_added(task):
    first = await note_crud.task_note_add(task_code=task.code, title="Первый")
    second = await note_crud.task_note_add(task_code=task.code, title="Второй")

    listed = await note_crud.task_note_list(task.code)

    assert [note.code for note in listed] == [first.code, second.code]
    assert [note.sort for note in listed] == [SORT_DEFAULT, SORT_DEFAULT - SORT_STEP]


async def test_the_list_hides_a_deleted_note_and_carries_no_body(task):
    kept = await note_crud.task_note_add(task_code=task.code, title="Остаётся", body="текст")
    gone = await note_crud.task_note_add(task_code=task.code, title="Уходит")
    await note_crud.task_note_delete(gone.code)

    [listed] = await note_crud.task_note_list(task.code)

    assert listed.code == kept.code
    with pytest.raises(SQLAlchemyError, match="body"):
        listed.body


async def test_get_hides_a_deleted_note_unless_asked(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Удалённая")
    await note_crud.task_note_delete(note.code)

    assert await note_crud.task_note_get(note.code) is None
    assert (await note_crud.task_note_get(note.code, include_deleted=True)).code == note.code


async def test_the_bin_lists_the_deleted_notes_in_the_list_s_order_without_their_text(task):
    a, b, c = [await note_crud.task_note_add(task_code=task.code, title=t, body="текст") for t in "АБВ"]
    # Deleted bottom first: the bin follows the places, not the order of deletion.
    for gone in (c, a):
        await note_crud.task_note_delete(gone.code)

    deleted = await note_crud.task_note_list_deleted(task.code)

    assert [note.code for note in deleted] == [a.code, c.code]
    assert [note.code for note in await note_crud.task_note_list(task.code)] == [b.code]
    with pytest.raises(SQLAlchemyError, match="body"):
        deleted[0].body


# ── update ────────────────────────────────────────────────────────────────────


async def test_update_changes_only_what_is_passed(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", description="Когда", body="старый")

    await note_crud.task_note_update(note.code, body="новый")
    await note_crud.task_note_update(note.code, description="")

    stored = await note_crud.task_note_get(note.code)
    assert (stored.title, stored.description, stored.body) == ("Схема", "", "новый")
    assert stored.updated_at >= note.updated_at


async def test_update_refusing_one_field_changes_none(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", body="старый")

    with pytest.raises(ValueError, match=f"limit is {NOTE_BODY_MAX}"):
        await note_crud.task_note_update(note.code, title="Новое имя", body="ж" * (NOTE_BODY_MAX + 1))

    stored = await note_crud.task_note_get(note.code)
    assert (stored.title, stored.body) == ("Схема", "старый")


async def test_a_deleted_note_is_not_updated(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема")
    await note_crud.task_note_delete(note.code)

    assert await note_crud.task_note_update(note.code, title="Новое") is None
    assert (await note_crud.task_note_get(note.code, include_deleted=True)).title == "Схема"


async def test_update_of_a_missing_note_is_none(db):
    assert await note_crud.task_note_update("0000000000", title="Новое") is None


# ── delete and restore ────────────────────────────────────────────────────────


async def test_delete_keeps_the_row_and_its_first_mark(task, monkeypatch):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема")

    assert await note_crud.task_note_delete(note.code) is True
    marked = (await note_crud.task_note_get(note.code, include_deleted=True)).deleted_at
    # Timestamps are whole seconds: without a later clock the second mark would equal the first
    # and a re-marking delete would pass unseen.
    monkeypatch.setattr(note_crud, "utc_now", lambda: marked + timedelta(days=1))
    assert await note_crud.task_note_delete(note.code) is True

    assert marked is not None
    assert (await note_crud.task_note_get(note.code, include_deleted=True)).deleted_at == marked
    assert await _count() == 1


async def test_delete_of_a_missing_note_is_false(db):
    assert await note_crud.task_note_delete("0000000000") is False


async def test_restore_brings_a_deleted_note_back_whole(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", body="текст")
    await note_crud.task_note_delete(note.code)

    assert await note_crud.task_note_restore(note.code) is True

    stored = await note_crud.task_note_get(note.code)
    assert (stored.title, stored.body, stored.deleted_at, stored.task_code) == ("Схема", "текст", None, task.code)


async def test_restore_of_a_live_or_missing_note_is_false(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема")

    assert await note_crud.task_note_restore(note.code) is False
    assert await note_crud.task_note_restore("0000000000") is False


async def test_a_restored_note_is_back_at_the_place_it_held(task):
    a, b, c = [await note_crud.task_note_add(task_code=task.code, title=t) for t in "АБВ"]
    await note_crud.task_note_delete(b.code)

    await note_crud.task_note_restore(b.code)

    assert [note.code for note in await note_crud.task_note_list(task.code)] == [a.code, b.code, c.code]


async def test_restore_refuses_while_the_task_is_deleted_and_writes_nothing(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема")
    await note_crud.task_note_delete(note.code)
    await task_crud.task_delete(task.code)

    with pytest.raises(TaskRuleError, match=f"TASK@{task.code}") as refused:
        await note_crud.task_note_restore(note.code)

    assert refused.value.code == TASK_DELETED
    assert (await note_crud.task_note_get(note.code, include_deleted=True)).deleted_at is not None


# ── final deletion ────────────────────────────────────────────────────────────


async def test_a_hard_deleted_task_takes_its_notes_with_their_text(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", body="текст")
    gone = await note_crud.task_note_add(task_code=task.code, title="В корзине")
    await note_crud.task_note_delete(gone.code)

    await task_crud.task_delete(task.code, hard=True)

    assert await note_crud.task_note_get(note.code, include_deleted=True) is None
    assert await note_crud.task_note_get(gone.code, include_deleted=True) is None
    assert await _count() == 0


async def test_purge_removes_the_note_for_good(task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема")
    kept = await note_crud.task_note_add(task_code=task.code, title="Соседняя")

    assert await note_crud.task_note_purge(note.code) is True

    assert await note_crud.task_note_get(note.code, include_deleted=True) is None
    assert [row.code for row in await note_crud.task_note_list(task.code)] == [kept.code]
    assert await note_crud.task_note_purge(note.code) is False
