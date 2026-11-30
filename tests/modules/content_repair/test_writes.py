"""The owners' writes the run falls back to: a deleted row is written too, only text columns are
taken, a text longer than its column is refused before anything is written."""

from __future__ import annotations

import pytest

from src.core.database import session_scope, write_scope
from src.core.utils.hashing import text_hash
from src.modules.handbook.crud import texts as handbook_texts
from src.modules.handbook.models import HandbookPage
from src.modules.research.crud import texts as research_texts
from src.modules.research.models import ResearchSourceDocument
from src.modules.tasks.crud import texts as tasks_texts
from src.modules.tasks.models import TasksFile, TasksJournal, TasksStage, TasksTask
from src.modules.web_search import service as web_search
from src.modules.workspace.crud.workspace import workspace_texts_put
from src.modules.workspace.models import Workspace

from tests.modules.content_repair.rows import delete, texts_of

pytestmark = pytest.mark.db


async def test_texts_put_writes_a_row_its_module_closed(world):
    await delete("tasks.task", (world.task,))

    assert await tasks_texts.texts_put(TasksTask, world.task, {"context": "c", "title": "t"})
    assert await texts_of("tasks.task", (world.task,)) == {
        "title": "t",
        "description": "",
        "context": "c",
        "constraints": "",
        "criteria": "",
        "plan": "",
        "progress": "",
        "result": "",
    }


async def test_texts_put_writes_the_journal_entry_s_title_and_resolution(world):
    texts = {"title": "t", "resolution": "r"}

    assert await tasks_texts.texts_put(TasksJournal, world.journal, texts)

    texts = await texts_of("tasks.journal", (world.journal,))
    assert (texts["title"], texts["resolution"]) == ("t", "r")


async def test_texts_put_takes_a_file_of_a_task_by_both_codes(world):
    assert await tasks_texts.texts_put(TasksFile, (world.task, world.file), {"title": "Plan"})

    assert (await texts_of("tasks.file", (world.task, world.file)))["title"] == "Plan"


async def test_texts_put_answers_false_for_a_row_that_is_not_there(world):
    assert not await tasks_texts.texts_put(TasksJournal, "FFFFFFFFFF", {"body": "b"})


@pytest.mark.parametrize(
    ("model", "texts"),
    [
        (TasksStage, {"number": "2"}),
        (TasksStage, {"task_code": "FFFFFFFFFF"}),
        (TasksStage, {"code": "FFFFFFFFFF"}),
        (TasksStage, {"status_at": "x"}),
        (Workspace, {"title": "t"}),
    ],
)
async def test_texts_put_takes_only_its_module_s_text_columns(world, model, texts):
    with pytest.raises(ValueError):
        await tasks_texts.texts_put(model, world.stage, texts)

    assert (await texts_of("tasks.stage", (world.stage,)))["title"] == "Stage"


async def test_texts_put_refuses_a_text_longer_than_its_column_and_writes_nothing(world):
    with pytest.raises(ValueError, match="takes 128"):
        await tasks_texts.texts_put(TasksStage, world.stage, {"body": "b", "title": "x" * 129})

    assert await texts_of("tasks.stage", (world.stage,)) == {
        "title": "Stage",
        "description": "",
        "body": "",
        "evidence": "",
    }


async def test_handbook_texts_put_writes_a_deleted_page(world):
    await delete("handbook.page", (world.page,))

    assert await handbook_texts.texts_put(HandbookPage, world.page, {"body": "rules"})
    assert (await texts_of("handbook.page", (world.page,)))["body"] == "rules"


async def test_handbook_texts_put_refuses_another_module_s_table(world):
    with pytest.raises(ValueError):
        await handbook_texts.texts_put(TasksStage, world.stage, {"title": "t"})


async def test_research_texts_put_writes_a_source_s_review(world):
    assert await research_texts.texts_put(
        ResearchSourceDocument, world.source, {"summary": "s", "note": "n"}
    )

    assert await texts_of("research.source", (world.source,)) == {"summary": "s", "note": "n"}


async def test_research_texts_put_refuses_a_key_column(world):
    with pytest.raises(ValueError):
        await research_texts.texts_put(ResearchSourceDocument, world.source, {"page_code": "x"})


async def test_workspace_texts_put_writes_a_deleted_workspace(world):
    await delete("workspace.workspace", (world.workspace,))

    assert await workspace_texts_put(world.workspace, title="T", description="D")
    assert await texts_of("workspace.workspace", (world.workspace,)) == {
        "title": "T",
        "description": "D",
    }


async def test_workspace_texts_put_refuses_a_text_longer_than_its_column(world):
    with pytest.raises(ValueError):
        await workspace_texts_put(world.workspace, title="T", description="d" * 129)

    assert (await texts_of("workspace.workspace", (world.workspace,)))["title"] == "Workspace"


async def test_workspace_texts_put_answers_false_for_a_workspace_that_is_not_there(world):
    assert not await workspace_texts_put("FFFFFFFFFF", title="T")


async def test_search_query_put_writes_a_deleted_run(world):
    await delete("web_search.search", (world.search,))

    assert await web_search.search_query_put(world.search, "new query")
    assert (await texts_of("web_search.search", (world.search,)))["query"] == "new query"
    assert not await web_search.search_query_put("FFFFFFFFFF", "q")


async def test_page_texts_put_keeps_the_hash_size_and_revision_with_the_text(world):
    assert await web_search.page_texts_put(world.web_page, title="T", body="new text")

    async with session_scope() as s:
        page = await s.get(web_search.WebSearchPage, world.web_page)
    assert (page.title, page.body_hash, page.body_size, page.revision) == (
        "T",
        text_hash("new text"),
        len("new text"),
        1,
    )


async def test_page_texts_put_leaves_the_revision_for_the_same_text(world):
    assert await web_search.page_texts_put(world.web_page, body="text")

    async with session_scope() as s:
        page = await s.get(web_search.WebSearchPage, world.web_page)
    assert (page.body_hash, page.revision) == ("b" * 22, 0)


async def test_page_texts_put_writes_nothing_for_a_text_of_a_page_without_one(world):
    async with write_scope() as s:
        await s.delete(await s.get(web_search.WebSearchPageBody, world.web_page))

    assert not await web_search.page_texts_put(world.web_page, title="T", body="text")
    assert (await texts_of("web_search.page", (world.web_page,)))["title"] == "Page"


async def test_page_texts_put_refuses_a_title_longer_than_its_column(world):
    with pytest.raises(ValueError):
        await web_search.page_texts_put(world.web_page, title="x" * 513)
