"""workbench MCP: ``delete(FILE@…)`` takes a file out of its place — and only where it is meant.

A file has one code in every place it is bound to. Without ``holder`` the call acts only when one
place is visible in the active workspace; with several it refuses, lists them and changes
nothing, and the repeat names the place. Bindings of other workspaces and of handbooks not mounted
here are neither listed nor touched. Every refusal is checked by the state it leaves: the bindings
of both tables, the storage owners, the file's deletion mark.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.core_storage.dto import Owner
from src.modules.core_storage.services.files import file_get
from src.modules.core_storage.services.ownership import file_owners
from src.modules.handbook import files as handbook_files
from src.modules.handbook.crud import file as handbook_file_crud
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import mount as mount_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.tasks import files as task_files
from src.modules.tasks.constants import TYPE_EXTENDED
from src.modules.tasks.crud import file as task_file_crud
from src.modules.tasks.crud import note as task_note_crud
from src.modules.tasks.crud import stage as stage_crud
from src.modules.tasks.crud import task as task_crud
from src.modules.tasks.files import FilePlace
from src.modules.workspace.crud.workspace import workspace_create
from tests.modules.handbook.file_support import handbook_file_attach_bytes
from tests.modules.tasks.file_support import task_file_attach_bytes

pytestmark = pytest.mark.db

CONTENT = b"# schema\n"


@pytest.fixture
async def here(call, workspace, storage):
    await call("workspace_use", workspace_code=workspace.code)
    return workspace


@pytest.fixture
async def task(here):
    return await task_crud.task_create(workspace_code=here.code, title="Выпуск", type=TYPE_EXTENDED)


@pytest.fixture
async def other_task(here):
    return await task_crud.task_create(workspace_code=here.code, title="Отчёт")


@pytest.fixture
async def elsewhere():
    return await workspace_create(title="Личное")


async def _handbook_page(workspace_code: str | None, *, writable: bool = True):
    handbook = await handbook_crud.handbook_create(segment="python", title="Python")
    if workspace_code is not None:
        await mount_crud.mount_add(handbook.code, workspace_code, agent_can_edit=writable)
    return await page_crud.page_create(parent_code=handbook.code, segment="test", title="Тесты")


async def _owners(code: str) -> set[Owner]:
    return {place.owner for place in await file_owners(code)}


async def _task_holders(code: str) -> set[str]:
    return {row.task_code for row in await task_file_crud.task_file_list_by_file(code)}


async def _page_holders(code: str) -> set[str]:
    return {row.page_code for row in await handbook_file_crud.handbook_file_list_by_file(code)}


async def _state(code: str) -> tuple:
    """Everything a deletion could have touched."""
    stored = await file_get(code, include_deleted=True)
    return (
        await _task_holders(code),
        await _page_holders(code),
        await _owners(code),
        stored.deleted_at is not None,
    )


async def _on_task(task_code: str, *, place: FilePlace = FilePlace()) -> str:
    bound = await task_file_attach_bytes(
        task_code, CONTENT, filename="schema.md", place=place
    )
    return bound.file_code


async def _also_on_task(task_code: str, file_code: str) -> None:
    await task_files.task_file_attach_existing(task_code, file_code)


async def _also_on_page(page_code: str, file_code: str) -> None:
    await handbook_files.handbook_file_attach_existing(page_code, file_code)


# ── one place ─────────────────────────────────────────────────────────────────


async def test_a_file_held_in_one_task_is_taken_out_of_it(call, task):
    code = await _on_task(task.code)

    assert (await call("delete", code=f"FILE@{code}"))["result"] is True

    assert await _state(code) == (set(), set(), set(), True)


async def test_a_file_held_in_one_handbook_page_is_taken_out_of_it(call, here):
    page = await _handbook_page(here.code)
    bound = await handbook_file_attach_bytes(page.code, CONTENT, filename="schema.md")

    assert (await call("delete", code=f"FILE@{bound.file_code}"))["result"] is True

    assert await _state(bound.file_code) == (set(), set(), set(), True)


async def test_the_image_word_names_the_same_file(call, task, other_task):
    """``insert`` hands out ``IMAGE@`` for a picture; the agent passes back what it was given."""
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)

    assert (
        await call("delete", code=f"IMAGE@{code}", holder=f"TASK@{other_task.code}")
    )["result"] is True
    assert (await call("delete", code=f"image@{code.lower()}"))["result"] is True

    assert await _state(code) == (set(), set(), set(), True)


async def test_one_place_taken_out_leaves_the_task_s_other_files(call, task):
    code = await _on_task(task.code)
    kept = await task_file_attach_bytes(task.code, b"other", filename="other.txt")

    await call("delete", code=f"FILE@{code}")

    assert [row.file_code for row in await task_file_crud.task_file_list(task.code)] == [
        kept.file_code
    ]


# ── several places: the refusal ───────────────────────────────────────────────


async def test_a_file_in_a_task_and_a_handbook_page_is_refused_with_both_and_nothing_changes(
    call, task, here
):
    code = await _on_task(task.code)
    page = await _handbook_page(here.code)
    await _also_on_page(page.code, code)
    before = await _state(code)

    with pytest.raises(ToolError) as refused:
        await call("delete", code=f"FILE@{code}")

    text = str(refused.value)
    assert "held in 2 places" in text
    assert f"TASK@{task.code} ('Выпуск')" in text
    assert f"HANDBOOK@{page.code} ('Тесты')" in text
    assert "Nothing was taken out" in text
    assert "holder=" in text
    assert await _state(code) == before == (
        {task.code},
        {page.code},
        {Owner("TASK", task.code), Owner("HANDBOOK", page.code)},
        False,
    )


async def test_a_file_in_two_tasks_is_refused_with_both_and_nothing_changes(
    call, task, other_task
):
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)
    before = await _state(code)

    with pytest.raises(ToolError, match="held in 2 places") as refused:
        await call("delete", code=f"FILE@{code}")

    assert f"TASK@{task.code}" in str(refused.value)
    assert f"TASK@{other_task.code}" in str(refused.value)
    assert await _state(code) == before
    assert before[0] == {task.code, other_task.code}


# ── the repeat with a holder ──────────────────────────────────────────────────


async def test_the_repeat_with_a_task_takes_it_out_of_that_task_only(call, task, other_task):
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)

    assert (await call("delete", code=f"FILE@{code}", holder=f"TASK@{task.code}"))["result"]

    assert await _state(code) == ({other_task.code}, set(), {Owner("TASK", other_task.code)}, False)


async def test_the_repeat_with_a_handbook_page_takes_it_out_of_the_page_only(call, task, here):
    code = await _on_task(task.code)
    page = await _handbook_page(here.code)
    await _also_on_page(page.code, code)

    assert (await call("delete", code=f"FILE@{code}", holder=f"HANDBOOK@{page.code}"))["result"]

    assert await _state(code) == ({task.code}, set(), {Owner("TASK", task.code)}, False)


async def test_the_repeat_with_the_note_it_was_attached_at_takes_it_out_of_the_task(
    call, task, here
):
    note = await task_note_crud.task_note_add(task_code=task.code, title="Схема")
    code = await _on_task(task.code, place=FilePlace(note_code=note.code))
    page = await _handbook_page(here.code)
    await _also_on_page(page.code, code)

    assert (await call("delete", code=f"FILE@{code}", holder=f"TASK_NOTE@{note.code}"))["result"]

    kept = Owner("HANDBOOK", page.code)
    assert await _state(code) == (set(), {page.code}, {kept}, False)


async def test_the_repeat_with_the_stage_it_was_attached_at_takes_it_out_of_the_task(
    call, task, other_task
):
    stage = await stage_crud.stage_create(task_code=task.code, title="Сборка")
    code = await _on_task(task.code, place=FilePlace(stage_code=stage.code))
    await _also_on_task(other_task.code, code)

    assert (await call("delete", code=f"FILE@{code}", holder=f"TASK_STAGE@{stage.code}"))["result"]

    assert await _state(code) == ({other_task.code}, set(), {Owner("TASK", other_task.code)}, False)
    assert await stage_crud.stage_get(stage.code) is not None


async def test_any_note_of_the_task_names_the_task(call, task, other_task):
    """A file is in a task once: a note names its task, wherever in it the file was attached."""
    note = await task_note_crud.task_note_add(task_code=task.code, title="Схема")
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)

    assert (await call("delete", code=f"FILE@{code}", holder=f"TASK_NOTE@{note.code}"))["result"]

    assert await _task_holders(code) == {other_task.code}


async def test_a_holder_is_taken_in_any_case(call, task, other_task):
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)

    await call("delete", code=f"file@{code.lower()}", holder=f"task@{task.code.lower()}")

    assert await _task_holders(code) == {other_task.code}


async def test_a_holder_names_its_one_place_even_when_it_is_the_only_one(call, task):
    code = await _on_task(task.code)

    assert (await call("delete", code=f"FILE@{code}", holder=f"TASK@{task.code}"))["result"]

    assert await _state(code) == (set(), set(), set(), True)


# ── a holder that does not hold it ────────────────────────────────────────────


async def test_a_task_that_does_not_hold_the_file_is_refused_and_nothing_changes(
    call, task, other_task, here
):
    code = await _on_task(task.code)
    bystander = await task_crud.task_create(workspace_code=here.code, title="Сторонняя")
    await _also_on_task(other_task.code, code)
    before = await _state(code)

    not_held = f"TASK@{bystander.code} does not hold FILE@{code}"
    with pytest.raises(ToolError, match=not_held) as refused:
        await call("delete", code=f"FILE@{code}", holder=f"TASK@{bystander.code}")

    assert f"TASK@{task.code}" in str(refused.value)
    assert await _state(code) == before


async def test_a_handbook_page_that_does_not_hold_the_file_is_refused(call, task, here):
    code = await _on_task(task.code)
    page = await _handbook_page(here.code)
    before = await _state(code)

    with pytest.raises(ToolError, match=f"HANDBOOK@{page.code} does not hold"):
        await call("delete", code=f"FILE@{code}", holder=f"HANDBOOK@{page.code}")

    assert await _state(code) == before


async def test_a_handbook_itself_as_the_holder_is_refused(call, task, here):
    code = await _on_task(task.code)
    page = await _handbook_page(here.code)
    await _also_on_page(page.code, code)
    before = await _state(code)

    with pytest.raises(ToolError, match="is a handbook, not a page"):
        await call("delete", code=f"FILE@{code}", holder=f"HANDBOOK@{page.handbook_code}")

    assert await _state(code) == before


@pytest.mark.parametrize(
    ("holder", "refusal"),
    [
        ("TASK_JOURNAL@0000000000", "cannot hold a file"),
        ("WORKSPACE@0000000000", "cannot hold a file"),
        ("python/test", "looks like a handbook path"),
        ("TASK@", "is not a TASK@ code"),
        ("TASK@0000000000", "TASK@0000000000 does not exist"),
        ("TASK_STAGE@0000000000", "TASK_STAGE@0000000000 does not exist"),
        ("TASK_NOTE@0000000000", "TASK_NOTE@0000000000 does not exist"),
        ("HANDBOOK@0000000000", "HANDBOOK@0000000000 does not exist"),
    ],
)
async def test_a_holder_of_no_place_is_refused_and_nothing_changes(
    call, task, other_task, holder, refusal
):
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)
    before = await _state(code)

    with pytest.raises(ToolError, match=refusal):
        await call("delete", code=f"FILE@{code}", holder=holder)

    assert await _state(code) == before


@pytest.mark.parametrize("retired", ["NOTE", "STAGE"])
async def test_a_holder_under_a_retired_word_does_not_exist_and_nothing_changes(
    call, task, other_task, retired
):
    """The note or stage the file came through is live, but its old word names nothing."""
    note = await task_note_crud.task_note_add(task_code=task.code, title="Схема")
    stage = await stage_crud.stage_create(task_code=task.code, title="Сборка")
    place = FilePlace(note_code=note.code) if retired == "NOTE" else FilePlace(stage_code=stage.code)
    code = await _on_task(task.code, place=place)
    await _also_on_task(other_task.code, code)
    before = await _state(code)
    old = f"{retired}@{note.code if retired == 'NOTE' else stage.code}"

    with pytest.raises(ToolError, match=rf": {old} does not exist\.$"):
        await call("delete", code=f"FILE@{code}", holder=old)

    assert await _state(code) == before


async def test_a_page_under_the_codex_word_does_not_exist_and_nothing_changes(call, task, here):
    """The page holds the file, but ``CODEX@`` — the handbook's word before its rename — names
    nothing."""
    code = await _on_task(task.code)
    page = await _handbook_page(here.code)
    await _also_on_page(page.code, code)
    before = await _state(code)
    old = f"CODEX@{page.code}"

    with pytest.raises(ToolError, match=rf": {old} does not exist\.$"):
        await call("delete", code=f"FILE@{code}", holder=old)

    assert await _state(code) == before


# ── other workspaces and unmounted handbooks ──────────────────────────────────


async def test_a_binding_in_another_workspace_is_neither_counted_nor_touched(
    call, task, elsewhere
):
    code = await _on_task(task.code)
    foreign = await task_crud.task_create(workspace_code=elsewhere.code, title="Чужая")
    await _also_on_task(foreign.code, code)

    assert (await call("delete", code=f"FILE@{code}"))["result"] is True

    assert await _state(code) == ({foreign.code}, set(), {Owner("TASK", foreign.code)}, False)


async def test_a_page_of_an_unmounted_handbook_is_neither_counted_nor_touched(call, task):
    code = await _on_task(task.code)
    unmounted = await _handbook_page(None)
    await _also_on_page(unmounted.code, code)

    assert (await call("delete", code=f"FILE@{code}"))["result"] is True

    assert await _state(code) == (
        set(),
        {unmounted.code},
        {Owner("HANDBOOK", unmounted.code)},
        False,
    )


async def test_a_page_of_a_switched_off_mount_is_neither_counted_nor_touched(call, task, here):
    code = await _on_task(task.code)
    page = await _handbook_page(here.code)
    await _also_on_page(page.code, code)
    await mount_crud.mount_remove(page.handbook_code, here.code)

    assert (await call("delete", code=f"FILE@{code}"))["result"] is True

    assert await _page_holders(code) == {page.code}


async def test_the_refusal_lists_only_the_places_of_this_workspace(
    call, task, other_task, elsewhere
):
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)
    foreign = await task_crud.task_create(workspace_code=elsewhere.code, title="Чужая")
    await _also_on_task(foreign.code, code)

    with pytest.raises(ToolError, match="held in 2 places") as refused:
        await call("delete", code=f"FILE@{code}")

    assert foreign.code not in str(refused.value)
    assert "Чужая" not in str(refused.value)


async def test_a_file_held_only_in_another_workspace_is_refused_and_untouched(
    call, here, elsewhere
):
    foreign = await task_crud.task_create(workspace_code=elsewhere.code, title="Чужая")
    code = await _on_task(foreign.code)
    before = await _state(code)

    with pytest.raises(ToolError, match="is not attached to anything in 'Работа'"):
        await call("delete", code=f"FILE@{code}")

    assert await _state(code) == before


async def test_a_holder_of_another_workspace_is_refused_by_name(call, task, elsewhere):
    code = await _on_task(task.code)
    foreign = await task_crud.task_create(workspace_code=elsewhere.code, title="Чужая")
    await _also_on_task(foreign.code, code)
    before = await _state(code)

    with pytest.raises(ToolError, match="Личное"):
        await call("delete", code=f"FILE@{code}", holder=f"TASK@{foreign.code}")

    assert await _state(code) == before


# ── the holder's write rule ───────────────────────────────────────────────────


async def test_a_read_only_handbook_refuses_and_keeps_the_file(call, here):
    page = await _handbook_page(here.code, writable=False)
    bound = await handbook_file_attach_bytes(page.code, CONTENT, filename="schema.md")
    before = await _state(bound.file_code)

    with pytest.raises(ToolError, match="not editable for you"):
        await call("delete", code=f"FILE@{bound.file_code}")
    with pytest.raises(ToolError, match="not editable for you"):
        await call("delete", code=f"FILE@{bound.file_code}", holder=f"HANDBOOK@{page.code}")

    kept = Owner("HANDBOOK", page.code)
    assert await _state(bound.file_code) == before == (set(), {page.code}, {kept}, False)


async def test_a_read_only_handbook_does_not_block_the_task_s_place(call, task, here):
    code = await _on_task(task.code)
    page = await _handbook_page(here.code, writable=False)
    await _also_on_page(page.code, code)

    assert (await call("delete", code=f"FILE@{code}", holder=f"TASK@{task.code}"))["result"]

    assert await _state(code) == (set(), {page.code}, {Owner("HANDBOOK", page.code)}, False)


async def test_a_deleted_task_refuses_and_keeps_the_file(call, task):
    code = await _on_task(task.code)
    await task_crud.task_delete(task.code)
    before = await _state(code)

    with pytest.raises(ToolError, match="is deleted"):
        await call("delete", code=f"FILE@{code}")

    assert await _state(code) == before == ({task.code}, set(), {Owner("TASK", task.code)}, False)


async def test_a_deleted_task_is_listed_as_deleted(call, task, other_task):
    code = await _on_task(task.code)
    await _also_on_task(other_task.code, code)
    await task_crud.task_delete(task.code)

    with pytest.raises(ToolError, match=f"TASK@{task.code} \\('Выпуск', deleted\\)"):
        await call("delete", code=f"FILE@{code}")


# ── codes that name no file ───────────────────────────────────────────────────


@pytest.mark.parametrize("code", ["FILE@0000000000", "FILE@ZZZZ", "FILE@00000000000000"])
async def test_a_file_code_of_nothing_deletes_nothing(call, task, code):
    kept = await _on_task(task.code)

    assert (await call("delete", code=code))["result"] is False

    assert await _task_holders(kept) == {task.code}


async def test_a_truncated_file_code_is_refused(call, task):
    with pytest.raises(ToolError, match="is not a FILE@ code"):
        await call("delete", code="FILE@")


async def test_a_holder_on_anything_but_a_file_is_refused_and_deletes_nothing(call, task):
    with pytest.raises(ToolError, match="`holder` names the place to take a file out of"):
        await call("delete", code=f"TASK@{task.code}", holder=f"TASK@{task.code}")

    assert await task_crud.task_get(task.code) is not None


async def test_an_empty_holder_is_no_holder(call, task):
    code = await _on_task(task.code)

    assert (await call("delete", code=f"FILE@{code}", holder=""))["result"] is True

    assert await _task_holders(code) == set()
