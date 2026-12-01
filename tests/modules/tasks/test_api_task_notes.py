"""HTTP API of task notes: what the task page does with them — add, open, edit, delete, reorder,
and take back out of the bin.

Every refusal is checked by the state after it: the page shows what the database holds, and a
refusal that half-wrote would show a change the person was told did not happen.
"""

from __future__ import annotations

import pytest

from src.modules.tasks.crud import note as note_crud
from src.modules.tasks.crud import task as task_crud
from src.modules.tasks.files import FilePlace
from src.modules.workspace.crud import workspace as workspace_crud
from tests.modules.tasks.file_support import task_file_attach_bytes

pytestmark = pytest.mark.db

TASKS = "/internal/workbench/tasks"


@pytest.fixture
async def task():
    workspace = await workspace_crud.workspace_create(title="Работа")
    return await task_crud.task_create(workspace_code=workspace.code, title="Тарифы")


async def _order(task_code: str) -> list[str]:
    return [note.code for note in await note_crud.task_note_list(task_code)]


async def test_a_note_is_added_at_the_end_and_listed_by_the_task(client, task):
    first = await note_crud.task_note_add(task_code=task.code, title="Схема")

    response = await client.post(f"{TASKS}/{task.code}/notes", json={"title": "Новая заметка"})

    assert response.status_code == 201, response.text
    created = response.json()
    assert created["code"].startswith("TASK_NOTE@") and created["task_code"] == f"TASK@{task.code}"
    assert created["body"] == ""
    listed = (await client.get(f"{TASKS}/{task.code}")).json()["notes"]
    assert [n["code"] for n in listed] == [f"TASK_NOTE@{first.code}", created["code"]]


async def test_a_blank_title_is_refused_and_nothing_is_created(client, task):
    response = await client.post(f"{TASKS}/{task.code}/notes", json={"title": "   "})

    assert response.status_code == 422
    assert await _order(task.code) == []


async def test_a_note_opens_whole_by_codes_in_any_case(client, task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", body="# Текст")

    response = await client.get(
        f"{TASKS}/task@{task.code.lower()}/notes/task_note@{note.code.lower()}"
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["code"], body["title"], body["body"]) == (f"TASK_NOTE@{note.code}", "Схема", "# Текст")


async def test_a_note_of_another_task_is_not_found_here(client, task):
    other = await task_crud.task_create(workspace_code=task.workspace_code, title="Другая")
    foreign = await note_crud.task_note_add(task_code=other.code, title="Чужая")

    for response in (
        await client.get(f"{TASKS}/{task.code}/notes/{foreign.code}"),
        await client.patch(f"{TASKS}/{task.code}/notes/{foreign.code}", json={"title": "Моя"}),
        await client.delete(f"{TASKS}/{task.code}/notes/{foreign.code}"),
    ):
        assert (response.status_code, response.json()["code"]) == (404, "tasks.note.not_found")

    stored = await note_crud.task_note_get(foreign.code)
    assert (stored.title, stored.deleted_at) == ("Чужая", None)


async def test_a_patch_changes_only_what_it_names(client, task):
    note = await note_crud.task_note_add(
        task_code=task.code, title="Схема", description="Когда", body="агент написал"
    )

    response = await client.patch(f"{TASKS}/{task.code}/notes/{note.code}", json={"title": "Схема v2"})

    assert response.status_code == 200, response.text
    stored = await note_crud.task_note_get(note.code)
    assert (stored.title, stored.description, stored.body) == ("Схема v2", "Когда", "агент написал")


async def test_a_deleted_task_s_notes_open_but_take_no_change(client, task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", body="текст")
    await task_crud.task_delete(task.code)
    path = f"{TASKS}/{task.code}/notes"

    assert (await client.get(f"{path}/{note.code}")).json()["body"] == "текст"
    for response in (
        await client.patch(f"{path}/{note.code}", json={"body": "переписал"}),
        await client.delete(f"{path}/{note.code}"),
        await client.post(path, json={"title": "Ещё"}),
        await client.put(f"{path}/order", json={"codes": [note.code]}),
    ):
        assert (response.status_code, response.json()["code"]) == (409, "tasks.task.deleted")

    stored = await note_crud.task_note_get(note.code)
    assert (stored.body, stored.deleted_at) == ("текст", None)
    assert await _order(task.code) == [note.code]


async def test_delete_takes_the_note_out_of_the_task_softly(client, task):
    kept = await note_crud.task_note_add(task_code=task.code, title="Остаётся")
    gone = await note_crud.task_note_add(task_code=task.code, title="Уходит")

    response = await client.delete(f"{TASKS}/{task.code}/notes/TASK_NOTE@{gone.code}")

    assert response.status_code == 204
    assert await _order(task.code) == [kept.code]
    assert (await note_crud.task_note_get(gone.code, include_deleted=True)).deleted_at is not None
    assert (await client.get(f"{TASKS}/{task.code}/notes/{gone.code}")).status_code == 404


async def test_the_order_is_saved_as_sent_and_survives_a_reread(client, task):
    a, b, c = [await note_crud.task_note_add(task_code=task.code, title=t) for t in "АБВ"]

    response = await client.put(
        f"{TASKS}/{task.code}/notes/order",
        json={"codes": [f"TASK_NOTE@{c.code}", f"TASK_NOTE@{a.code}", f"TASK_NOTE@{b.code}"]},
    )

    assert response.status_code == 200, response.text
    assert [n["title"] for n in response.json()] == ["В", "А", "Б"]
    assert await _order(task.code) == [c.code, a.code, b.code]


async def test_an_order_naming_a_foreign_note_moves_nothing(client, task):
    a, b = [await note_crud.task_note_add(task_code=task.code, title=t) for t in "АБ"]
    other = await task_crud.task_create(workspace_code=task.workspace_code, title="Другая")
    foreign = await note_crud.task_note_add(task_code=other.code, title="Чужая")

    response = await client.put(
        f"{TASKS}/{task.code}/notes/order", json={"codes": [b.code, foreign.code, a.code]}
    )

    assert response.status_code == 400
    assert f"TASK_NOTE@{foreign.code}" in response.json()["error"]
    assert await _order(task.code) == [a.code, b.code]


async def test_a_deleted_note_keeps_its_place_below_a_reorder(client, task):
    a, b, gone = [await note_crud.task_note_add(task_code=task.code, title=t) for t in "АБВ"]
    await note_crud.task_note_delete(gone.code)

    await client.put(f"{TASKS}/{task.code}/notes/order", json={"codes": [b.code, a.code]})
    await note_crud.task_note_restore(gone.code)

    assert await _order(task.code) == [b.code, a.code, gone.code]


# ── the bin and restore ───────────────────────────────────────────────────────


def _codes(*notes) -> list[str]:
    return [f"TASK_NOTE@{note.code}" for note in notes]


async def test_a_restored_note_comes_back_whole_at_its_place_with_its_files(client, storage, task):
    first = await note_crud.task_note_add(task_code=task.code, title="Первая")
    note = await note_crud.task_note_add(
        task_code=task.code, title="Схема", description="Когда открывать", body="# Схема\n\nтекст"
    )
    last = await note_crud.task_note_add(task_code=task.code, title="Последняя")
    attached = await task_file_attach_bytes(
        task.code, b"schema", filename="schema.txt", place=FilePlace(note_code=note.code)
    )
    await client.delete(f"{TASKS}/{task.code}/notes/{note.code}")

    response = await client.post(
        f"{TASKS}/task@{task.code.lower()}/notes/task_note@{note.code.lower()}/restore"
    )

    assert response.status_code == 200, response.text
    restored = response.json()
    assert (restored["code"], restored["title"], restored["description"], restored["body"]) == (
        f"TASK_NOTE@{note.code}", "Схема", "Когда открывать", "# Схема\n\nтекст",
    )
    assert restored["deleted_at"] is None
    detail = (await client.get(f"{TASKS}/{task.code}")).json()
    assert [row["code"] for row in detail["notes"]] == _codes(first, note, last)
    assert detail["deleted_notes"] == []
    files = (await client.get(f"{TASKS}/{task.code}/files")).json()
    assert [(row["code"], row["note_code"]) for row in files] == [
        (f"FILE@{attached.file_code}", f"TASK_NOTE@{note.code}")
    ]


async def test_the_task_carries_its_bin_in_the_list_s_order(client, task):
    a, b, c, d = [await note_crud.task_note_add(task_code=task.code, title=t) for t in "АБВГ"]
    for gone in (d, b):
        await client.delete(f"{TASKS}/{task.code}/notes/{gone.code}")
    purged = await note_crud.task_note_add(task_code=task.code, title="Навсегда")
    await note_crud.task_note_delete(purged.code)
    await note_crud.task_note_purge(purged.code)

    detail = (await client.get(f"{TASKS}/{task.code}")).json()

    assert [row["code"] for row in detail["notes"]] == _codes(a, c)
    assert [row["deleted_at"] for row in detail["notes"]] == [None, None]
    in_bin = detail["deleted_notes"]
    assert [row["code"] for row in in_bin] == _codes(b, d)
    assert [row["sort"] for row in in_bin] == [b.sort, d.sort]
    assert all(row["deleted_at"] for row in in_bin)
    assert "body" not in in_bin[0]


async def test_a_deleted_task_s_note_waits_for_its_task(client, task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", body="текст")
    await client.delete(f"{TASKS}/{task.code}/notes/{note.code}")
    await client.delete(f"{TASKS}/{task.code}")

    refused = await client.post(f"{TASKS}/{task.code}/notes/{note.code}/restore")

    assert (refused.status_code, refused.json()["code"]) == (409, "tasks.task.deleted")
    assert (await note_crud.task_note_get(note.code, include_deleted=True)).deleted_at is not None
    shown = (await client.get(f"{TASKS}/{task.code}")).json()["deleted_notes"]
    assert [row["code"] for row in shown] == _codes(note)
    # The task's restore brings back what left with the task; the note left before it, on its own.
    assert (await client.post(f"{TASKS}/{task.code}/restore")).status_code == 200
    assert await _order(task.code) == []
    restored = await client.post(f"{TASKS}/{task.code}/notes/{note.code}/restore")
    assert restored.status_code == 200, restored.text
    assert await _order(task.code) == [note.code]


async def test_a_task_deleted_under_a_restore_stops_it(client, task, monkeypatch):
    """The route checks the task first; a task deleted after that check is caught by the write."""
    note = await note_crud.task_note_add(task_code=task.code, title="Схема")
    await note_crud.task_note_delete(note.code)
    read_note = note_crud.task_note_get

    async def read_then_lose_the_task(code, **options):
        found = await read_note(code, **options)
        await task_crud.task_delete(task.code)
        return found

    monkeypatch.setattr(note_crud, "task_note_get", read_then_lose_the_task)

    response = await client.post(f"{TASKS}/{task.code}/notes/{note.code}/restore")

    assert (response.status_code, response.json()["code"]) == (409, "tasks.task.deleted")
    assert (await read_note(note.code, include_deleted=True)).deleted_at is not None


async def test_a_live_note_is_not_restored(client, task):
    note = await note_crud.task_note_add(task_code=task.code, title="Схема")

    response = await client.post(f"{TASKS}/{task.code}/notes/{note.code}/restore")

    assert (response.status_code, response.json()["code"]) == (409, "tasks.note.not_deleted")
    stored = await note_crud.task_note_get(note.code)
    assert (stored.deleted_at, stored.updated_at) == (None, note.updated_at)


async def test_restore_finds_only_a_deleted_note_of_this_task(client, task):
    other = await task_crud.task_create(workspace_code=task.workspace_code, title="Другая")
    foreign = await note_crud.task_note_add(task_code=other.code, title="Чужая")
    await note_crud.task_note_delete(foreign.code)
    path = f"{TASKS}/{task.code}/notes"

    for response in (
        await client.post(f"{path}/{foreign.code}/restore"),
        await client.post(f"{path}/0000000000/restore"),
    ):
        assert (response.status_code, response.json()["code"]) == (404, "tasks.note.not_found")
    missing_task = await client.post(f"{TASKS}/0000000000/notes/{foreign.code}/restore")
    assert (missing_task.status_code, missing_task.json()["code"]) == (404, "tasks.task.not_found")
    mixed_up = await client.post(f"{path}/TASK@{foreign.code}/restore")
    assert mixed_up.status_code == 400
    assert (await note_crud.task_note_get(foreign.code, include_deleted=True)).deleted_at is not None


async def test_a_note_deleted_mid_list_comes_back_below_a_reorder_made_meanwhile(client, task):
    """Its place is its ``sort``: a reorder of the live notes puts the bin below them, and the bin
    shows it there — where the restore brings it back."""
    a, gone, c = [await note_crud.task_note_add(task_code=task.code, title=t) for t in "АБВ"]
    await client.delete(f"{TASKS}/{task.code}/notes/{gone.code}")
    await client.put(f"{TASKS}/{task.code}/notes/order", json={"codes": [c.code, a.code]})

    detail = (await client.get(f"{TASKS}/{task.code}")).json()
    [shown] = detail["deleted_notes"]
    assert shown["sort"] < min(row["sort"] for row in detail["notes"])
    await client.post(f"{TASKS}/{task.code}/notes/{gone.code}/restore")

    assert await _order(task.code) == [c.code, a.code, gone.code]
