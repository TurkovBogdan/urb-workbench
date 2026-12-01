"""Every code argument of the ``workbench`` server, under a retired word: nothing read, nothing written.

The switch to the new code words is whole. A code under an old word — a task's group, stage,
journal entry or note as they were once written, a web search run or page, a handbook page under
the codex's word, a research's group, area, note, search or source before their words took
``RESEARCH_`` — names nothing: every argument that takes a code answers it as a code that does not
exist, with no hint of the word that took its place, even when the hash is a live entity's. The
arguments are swept from the server's own schemas, so a new tool or argument that takes a code joins
the table below or fails the sweep.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from fastmcp.exceptions import ToolError
from sqlalchemy import func, select

from src.core.database import session_scope
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import mount as mount_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.handbook.models import HandbookPage
from src.modules.tasks.crud import group as group_crud
from src.modules.tasks.crud import journal as journal_crud
from src.modules.tasks.crud import note as note_crud
from src.modules.tasks.crud import stage as stage_crud
from src.modules.tasks.crud import task as task_crud
from src.modules.tasks.files import FilePlace
from tests.modules.tasks.file_support import task_file_attach_bytes

pytestmark = pytest.mark.db

RETIRED = (
    "TASKGROUP",
    "GROUP",
    "STAGE",
    "JOURNAL",
    "NOTE",
    "SEARCH",
    "PAGE",
    "CODEX",
    "RESEARCHGROUP",
    "AREA",
    "RESEARCHNOTE",
    "QUERY",
    "SOURCE",
)
# The words that took the retired ones' places: a refusal naming one would be a hint.
CURRENT_WORD = re.compile(
    r"TASK_(GROUP|STAGE|JOURNAL|NOTE)@|WEB_(SEARCH|PAGE)@|HANDBOOK@"
    r"|RESEARCH_(GROUP|AREA|NOTE|QUERY|SOURCE)@"
)

# The names an argument that takes a code goes by on this server.
_CODE_ARGUMENTS = {
    "workspace_code", "group_code", "task_code", "task_codes", "parent_code", "stage_code",
    "journal_code", "note_code", "place_after", "place_before", "targets", "target", "within",
    "parent", "after", "code", "holder", "file", "file_code",
}

# Every argument that takes a code, and what else its tool needs, built from the world; the
# argument under test gets the old code.
_CASES = {
    ("workspace_use", "workspace_code"): lambda w: {},
    ("group_create", "place_after"): lambda w: {"title": "Новая", "description": "—"},
    ("group_create", "place_before"): lambda w: {"title": "Новая", "description": "—"},
    ("group_update", "group_code"): lambda w: {"title": "Иначе"},
    ("group_update", "place_after"): lambda w: {"group_code": w.group},
    ("group_update", "place_before"): lambda w: {"group_code": w.group},
    ("tasks_regroup", "group_code"): lambda w: {"task_codes": [w.task]},
    ("tasks_regroup", "task_codes"): lambda w: {"group_code": w.group},
    ("tasks_list", "group_code"): lambda w: {},
    ("task_get", "task_code"): lambda w: {},
    ("task_create", "group_code"): lambda w: {"title": "Новая", "description": "—"},
    ("task_create", "parent_code"): lambda w: {"title": "Новая", "description": "—"},
    ("task_update", "task_code"): lambda w: {"title": "Иначе"},
    ("task_update", "group_code"): lambda w: {"task_code": w.task},
    ("task_update", "parent_code"): lambda w: {"task_code": w.task},
    ("task_status", "task_code"): lambda w: {"status": "planned"},
    ("stage_add", "task_code"): lambda w: {"title": "Ещё"},
    ("stage_update", "stage_code"): lambda w: {"title": "Иначе"},
    ("stage_close", "stage_code"): lambda w: {"evidence": "pytest: 1 passed"},
    ("journal_add", "task_code"): lambda w: {"type": "fact", "title": "Факт"},
    ("journal_add", "stage_code"): lambda w: {"task_code": w.task, "type": "fact", "title": "Факт"},
    ("journal_resolve", "journal_code"): lambda w: {"resolution": "Решено"},
    ("journal_list", "task_code"): lambda w: {},
    ("task_note_add", "task_code"): lambda w: {"title": "Разбор"},
    ("task_note_get", "note_code"): lambda w: {},
    ("task_note_update", "note_code"): lambda w: {"title": "Иначе"},
    ("handbook_get", "targets"): lambda w: {},
    ("handbook_tree", "target"): lambda w: {},
    ("handbook_search", "within"): lambda w: {"query": ["тесты"]},
    ("handbook_add", "parent"): lambda w: {"segment": "fresh", "title": "Новая"},
    ("handbook_update", "target"): lambda w: {"title": "Иначе"},
    ("handbook_update", "parent"): lambda w: {"target": w.page},
    ("handbook_update", "after"): lambda w: {"target": w.page},
    ("attach_file", "code"): lambda w: {},
    ("attach_file", "file"): lambda w: {"code": w.task},
    ("file_get", "file_code"): lambda w: {},
    ("content_set", "code"): lambda w: {"field": "body", "text": "х"},
    ("content_replace", "code"): lambda w: {"field": "body", "find": "а", "text": "б"},
    ("content_set_section", "code"): lambda w: {"field": "body", "heading": "# А", "text": "х"},
    ("content_add", "code"): lambda w: {"field": "body", "text": "х", "position": "end"},
    ("delete", "code"): lambda w: {},
    ("delete", "holder"): lambda w: {"code": w.file},
    ("interface_open", "code"): lambda w: {},
}
_LIST_ARGUMENTS = {"task_codes", "targets"}


@pytest.fixture
async def world(call, workspace, storage, monkeypatch):
    """A bound session over a group, a task with a stage, an entry, a note and a file, and a
    writable handbook with a page — every kind a retired word once named, alive."""
    monkeypatch.setattr("src.modules.workbench.tools.interface.webbrowser.open", lambda url: True)
    await call("workspace_use", workspace_code=workspace.code)
    group = await group_crud.group_create(workspace_code=workspace.code, title="Биллинг")
    task = await task_crud.task_create(
        workspace_code=workspace.code, title="Тарифы", type="extended", group_code=group.code
    )
    stage = await stage_crud.stage_create(task_code=task.code, title="Модели")
    entry = await journal_crud.journal_create(task_code=task.code, type="decision", title="Почему")
    note = await note_crud.task_note_add(task_code=task.code, title="Схема", body="# А\n")
    bound = await task_file_attach_bytes(
        task.code, b"spec", filename="spec.md", place=FilePlace(note_code=note.code)
    )
    handbook = await handbook_crud.handbook_create(segment="python", title="Python")
    await mount_crud.mount_add(handbook.code, workspace.code)
    page = await page_crud.page_create(parent_code=handbook.code, segment="tests", title="Тесты")
    return SimpleNamespace(
        group=f"TASK_GROUP@{group.code}",
        task=f"TASK@{task.code}",
        file=f"FILE@{bound.file_code}",
        page=f"HANDBOOK@{page.code}",
        hashes={
            "TASKGROUP": group.code,
            "GROUP": group.code,
            "STAGE": stage.code,
            "JOURNAL": entry.code,
            "NOTE": note.code,
            "SEARCH": task.code,
            "PAGE": bound.file_code,
            "CODEX": page.code,
            "RESEARCHGROUP": group.code,
            "AREA": task.code,
            "RESEARCHNOTE": note.code,
            "QUERY": stage.code,
            "SOURCE": entry.code,
        },
    )


async def _state(world) -> tuple:
    """What a refused call must leave as it was."""
    group = await group_crud.group_get(world.hashes["GROUP"])
    task = await task_crud.task_get(world.task.split("@")[1])
    stage = await stage_crud.stage_get(world.hashes["STAGE"])
    entry = await journal_crud.journal_get(world.hashes["JOURNAL"])
    note = await note_crud.task_note_get(world.hashes["NOTE"])
    groups = await group_crud.group_list_by_workspace(group.workspace_code)
    notes = await note_crud.task_note_list(task.code)
    stages = await stage_crud.stage_list_by_task(task.code)
    page = await page_crud.page_get(world.hashes["CODEX"])
    async with session_scope() as s:
        pages = (await s.execute(select(func.count()).select_from(HandbookPage))).scalar_one()
    return (
        [(row.code, row.title, row.sort) for row in groups],
        (task.title, task.status, task.group_code, task.updated_at),
        (stage.title, stage.status, len(stages)),
        (entry.resolution, entry.body),
        (note.title, note.body, len(notes)),
        (page.title, page.segment, page.parent_code, page.updated_at, pages),
    )


async def test_every_code_argument_is_in_the_table(mcp):
    swept = {
        (tool.name, name)
        for tool in await mcp.list_tools()
        for name in tool.input_schema.get("properties", {})
        if name in _CODE_ARGUMENTS
    }

    assert swept == set(_CASES), "a tool or an argument that takes a code is missing from _CASES"


@pytest.mark.parametrize("retired", RETIRED)
async def test_a_retired_word_does_not_exist_for_any_code_argument(call, world, retired):
    old = f"{retired}@{world.hashes[retired]}"
    before = await _state(world)

    for (tool, argument), rest in sorted(_CASES.items()):
        value = [old] if argument in _LIST_ARGUMENTS else old
        with pytest.raises(ToolError) as refused:
            await call(tool, **{**rest(world), argument: value})
        message = str(refused.value)
        assert f" {old} does not exist." in message, (tool, argument, message)
        assert not CURRENT_WORD.search(message), (tool, argument, message)

    assert await _state(world) == before
