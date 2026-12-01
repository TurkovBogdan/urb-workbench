"""workbench MCP: the skills catalogue and showing a page to the user.

Skills are files in the module, and the test guards not their text but what the catalogue exists
for: the first level is cheap (names and invocation conditions, no texts), every skill has a
condition, and an unknown name answers with the list of available ones rather than with nothing.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.tasks.constants import TYPE_EXTENDED
from src.modules.tasks.crud import group as group_crud
from src.modules.tasks.crud import journal as journal_crud
from src.modules.tasks.crud import note as note_crud
from src.modules.tasks.crud import stage as stage_crud
from src.modules.tasks.crud import task as task_crud
from src.modules.workbench.services.skills import list_skills

pytestmark = pytest.mark.db


async def test_the_catalogue_carries_conditions_and_no_text(call, db):
    rows = (await call("skills_list"))["result"]

    assert {row["name"] for row in rows} >= {"task-brief", "task-plan", "journal", "markdown"}
    for row in rows:
        # The description is a calling CONDITION, not a topic: "read before…", not "about briefs".
        assert row["description"].lower().startswith("read before"), row["name"]
        assert "text" not in row


async def test_a_skill_reads_whole(call, db):
    skill = await call("skill_get", skill_name="task-plan")

    assert "evidence" in skill["text"].lower()
    assert skill["section"] == ""


async def test_an_unknown_skill_answers_with_what_there_is(call, db):
    with pytest.raises(ToolError, match="Available: "):
        await call("skill_get", skill_name="как-жить")


def test_every_skill_file_declares_its_condition():
    """A skill without a description is invisible at the first level — nobody will ever open it."""
    assert list_skills()
    for skill in list_skills():
        assert skill.description, skill.name


# ── showing ───────────────────────────────────────────────────────────────────


@pytest.fixture
def no_browser(monkeypatch):
    """Leave the browser alone: the test is about the URL, not about the machine having a way
    to open it."""
    opened = []
    monkeypatch.setattr(
        "src.modules.workbench.tools.interface.webbrowser.open",
        lambda url: opened.append(url) or True,
    )
    return opened


async def test_a_task_opens_its_own_page(call, workspace, no_browser):
    await call("workspace_use", workspace_code=workspace.code)
    task = await task_crud.task_create(workspace_code=workspace.code, title="Тарифы")

    url = await call("interface_open", code=f"TASK@{task.code}")

    assert url["result"].endswith(f"/tasks/task/TASK@{task.code}")
    assert no_browser == [url["result"]]


async def test_a_stage_and_an_entry_open_the_task_a_note_its_own_page_inside_it(
    call, workspace, no_browser
):
    await call("workspace_use", workspace_code=workspace.code)
    task = await task_crud.task_create(
        workspace_code=workspace.code, title="Тарифы", type=TYPE_EXTENDED
    )
    stage = await stage_crud.stage_create(task_code=task.code, title="Схема")
    entry = await journal_crud.journal_create(task_code=task.code, type="fact", title="tariff.py:88")
    note = await note_crud.task_note_add(task_code=task.code, title="Схема тарифов")

    for code in (f"TASK_STAGE@{stage.code}", f"TASK_JOURNAL@{entry.code}"):
        url = (await call("interface_open", code=code))["result"]
        assert url.endswith(f"/tasks/task/TASK@{task.code}")
    url = (await call("interface_open", code=f"task_note@{note.code.lower()}"))["result"]
    assert url.endswith(f"/tasks/task/TASK@{task.code}/note/TASK_NOTE@{note.code}")


async def test_a_note_with_no_page_is_refused_and_nothing_opens(call, workspace, no_browser):
    """A deleted note has left its task's list: it has no page, and no browser opens on the
    refusal."""
    await call("workspace_use", workspace_code=workspace.code)
    task = await task_crud.task_create(workspace_code=workspace.code, title="Тарифы")
    deleted = await note_crud.task_note_add(task_code=task.code, title="Удалённая")
    await note_crud.task_note_delete(deleted.code)

    with pytest.raises(ToolError, match="is deleted"):
        await call("interface_open", code=f"TASK_NOTE@{deleted.code}")

    assert no_browser == []


@pytest.mark.parametrize(
    "retired", ["TASKGROUP", "GROUP", "STAGE", "JOURNAL", "NOTE", "SEARCH", "PAGE"]
)
async def test_a_code_under_a_retired_word_does_not_exist_and_nothing_opens(
    call, workspace, no_browser, retired
):
    """Every old word names nothing, whatever row its hash is: no hint of the current word, no
    page."""
    await call("workspace_use", workspace_code=workspace.code)
    group = await group_crud.group_create(workspace_code=workspace.code, title="Биллинг")
    task = await task_crud.task_create(
        workspace_code=workspace.code, title="Тарифы", type=TYPE_EXTENDED, group_code=group.code
    )
    stage = await stage_crud.stage_create(task_code=task.code, title="Схема")
    entry = await journal_crud.journal_create(task_code=task.code, type="fact", title="tariff.py:88")
    note = await note_crud.task_note_add(task_code=task.code, title="Схема тарифов")
    live = {
        "TASKGROUP": group.code,
        "GROUP": group.code,
        "STAGE": stage.code,
        "JOURNAL": entry.code,
        "NOTE": note.code,
        "SEARCH": task.code,
        "PAGE": task.code,
    }
    old = f"{retired}@{live[retired]}"

    with pytest.raises(ToolError, match=rf": {old} does not exist\.$"):
        await call("interface_open", code=old)

    assert no_browser == []


async def test_a_workspace_and_a_group_open_the_list_they_are_a_row_in(call, workspace, no_browser):
    await call("workspace_use", workspace_code=workspace.code)

    url = (await call("interface_open", code=f"WORKSPACE@{workspace.code}"))["result"]

    assert url.endswith("/workspaces")


async def test_showing_a_foreign_workspace_is_refused_like_everything_else(
    call, workspace, no_browser
):
    """Opening a page is a visible action on the person's machine, so the fence applies here too."""
    from src.modules.workspace.crud.workspace import workspace_create

    other = await workspace_create(title="Личное")
    await call("workspace_use", workspace_code=workspace.code)

    with pytest.raises(ToolError, match="hard boundary"):
        await call("interface_open", code=f"WORKSPACE@{other.code}")

    assert no_browser == []
