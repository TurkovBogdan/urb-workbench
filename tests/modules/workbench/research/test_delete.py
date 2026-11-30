"""research server: ``delete`` — one door for every type, and every deletion a move to the trash.

The cascades are the domain's (``tests/modules/research/test_trash.py``); here is what the tool adds:
the dispatch by the code's type word, the refusal that names what can be deleted, and the trash as
the agent meets it — the entity is gone for every tool, its rows stay, and a person's restore brings
it back whole.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.providers.base import FetchOutcome

from tests.modules.research.conftest import FetchStub, FinderStub, hits
from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db


def _bare(code: str) -> str:
    return code.split("@", 1)[1]


async def _world(call, engines) -> dict[str, str]:
    """A group holding a research with an area, a search with a reviewed source, and a note — the
    codes as the agent holds them."""
    engines(FinderStub(hits("https://ex.com/0")), FetchStub(pages={"https://ex.com/0": FetchOutcome(content="# b")}))
    group = (await call("group_create", title="Полка", description="d"))["code"]
    research = (await call("research_create", title="R", description="d", body="тело", group_code=group))["code"]
    area = (await call("area_create", research_code=research, title="A", objective="o"))["code"]
    await call("area_update", area_code=area, body="## Итог\nтекст")
    note = (await call("note_create", research_code=research, kind="idea", title="N", body="тело"))["code"]
    [source] = (await call("query_search_run", area_code=area, query="q"))["sources"]
    await call("source_review", source_code=source["code"], decision="keep", relevance=9, note="ключевой")
    [search] = (await call("query_search_list", code=area))["result"]
    return {
        "group": group,
        "research": research,
        "area": area,
        "note": note,
        "query": search["code"],
        "source": source["code"],
    }


async def _state(world: dict[str, str]) -> dict:
    """Every row of the world and the counts a creation would move, read past the trash."""
    group = await group_crud.group_get(_bare(world["group"]), include_deleted=True)
    research = await research_crud.research_get(_bare(world["research"]), include_deleted=True)
    area = await area_crud.area_get(_bare(world["area"]), include_deleted=True)
    note = await note_crud.note_get(_bare(world["note"]), include_deleted=True)
    search = await source_query_crud.source_query_get(_bare(world["query"]), include_deleted=True)
    source, _ = await source_document_crud.source_document_get(_bare(world["source"]), include_deleted=True)
    return {
        "group": (group.title, group.description, group.deleted_at),
        "research": (research.title, research.description, research.body, research.group_code, research.deleted_at),
        "area": (area.title, area.objective, area.body, area.deleted_at),
        "note": (note.kind, note.title, note.body, note.deleted_at),
        "query": search.deleted_at,
        "source": (source.status, source.relevance, source.note, source.deleted_at),
        "researches": await research_crud.research_count(include_deleted=True),
        "areas": len(await area_crud.area_list_by_research(_bare(world["research"]), include_deleted=True)),
        "notes": len(await note_crud.note_list_by_research(_bare(world["research"]), include_deleted=True)),
        "runs": await search_crud.search_count(),
    }


# What goes to the trash, then a tool that reaches it — the codes as ``{key}`` of the world.
_TRASH_MEETINGS = [
    ("research", "research_update", {"research_code": "{research}", "title": "X", "body": "Y"}, "Research {research}"),
    ("research", "area_create", {"research_code": "{research}", "title": "X"}, "Research {research}"),
    ("research", "note_create", {"research_code": "{research}", "kind": "idea", "title": "X"}, "Research {research}"),
    ("research", "body_set", {"code": "{research}", "text": "Y"}, "Research {research}"),
    ("area", "area_update", {"area_code": "{area}", "title": "X", "body": "Y"}, "Area {area}"),
    ("area", "body_set_section", {"code": "{area}", "heading": "## Итог", "text": "## Итог\nY"}, "Area {area}"),
    ("area", "query_search_run", {"area_code": "{area}", "query": "q2"}, "Area {area}"),
    ("note", "note_update", {"note_code": "{note}", "kind": "result", "title": "X"}, "Note {note}"),
    ("note", "body_add", {"code": "{note}", "text": "Y", "position": "end"}, "Note {note}"),
    ("query", "source_review", {"source_code": "{source}", "decision": "filter", "relevance": 1}, "Source {source}"),
    ("group", "group_update", {"group_code": "{group}", "title": "X"}, "Group {group}"),
    ("group", "research_create", {"title": "X", "group_code": "{group}"}, "Group {group}"),
    ("group", "research_update", {"research_code": "{research}", "title": "X", "group_code": "{group}"}, "Group {group}"),
]


@pytest.mark.parametrize(
    ("trash", "tool", "args", "named"),
    _TRASH_MEETINGS,
    ids=[f"{trash}-{tool}" for trash, tool, _, _ in _TRASH_MEETINGS],
)
async def test_every_tool_meets_the_trash_as_not_found_and_writes_nothing(call, engines, trash, tool, args, named):
    """For the agent a deleted entity is gone: the tool refuses it in the server's one wording, and the
    refusal writes nothing — a field passed along with the code included."""
    world = await _world(call, engines)
    await call("delete", code=world[trash])
    before = await _state(world)

    with pytest.raises(ToolError, match=f"{named.format(**world)} not found"):
        await call(tool, **{key: value.format(**world) if isinstance(value, str) else value for key, value in args.items()})

    assert await _state(world) == before


async def test_a_refused_delete_of_a_real_code_deletes_nothing(call, engines):
    """A source, a run and a page are refused by their type word before anything is read, and the
    retired words of a run and a page name nothing — a real row behind the code changes nothing."""
    world = await _world(call, engines)
    search = await source_query_crud.source_query_get(_bare(world["query"]))
    source, _ = await source_document_crud.source_document_get(_bare(world["source"]))
    before = await _state(world)

    for code in (
        world["source"],
        f"WEB_SEARCH@{search.search_code}",
        f"WEB_PAGE@{source.page_code}",
    ):
        with pytest.raises(ToolError, match="RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@ / RESEARCH_NOTE@ / RESEARCH_GROUP@"):
            await call("delete", code=code)
    for code in (f"SEARCH@{search.search_code}", f"PAGE@{source.page_code}"):
        with pytest.raises(ToolError, match=rf": {code} does not exist\.$"):
            await call("delete", code=code)

    assert await _state(world) == before
    assert await search_crud.search_get(search.search_code) is not None
    assert await page_crud.page_get(source.page_code) is not None


@pytest.mark.parametrize(
    "code",
    [
        f"RESEARCH_SOURCE@{MISSING}",
        f"WEB_SEARCH@{MISSING}",
        f"WEB_PAGE@{MISSING}",
        f"TASK_GROUP@{MISSING}",
        f"TASK_NOTE@{MISSING}",
        f"TASK@{MISSING}",
        MISSING,
    ],
    ids=["source", "search", "page", "task-group-word", "task-note-word", "task", "bare"],
)
async def test_a_code_that_deletes_nothing_is_refused_naming_what_does(call, code):
    with pytest.raises(ToolError, match=r"RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@ / RESEARCH_NOTE@ / RESEARCH_GROUP@"):
        await call("delete", code=code)


async def test_a_source_is_told_to_be_reviewed_or_refetched(call):
    with pytest.raises(ToolError, match="source_review.*sources_refetch"):
        await call("delete", code=f"RESEARCH_SOURCE@{MISSING}")


@pytest.mark.parametrize(
    "prefix", ["RESEARCH", "RESEARCH_AREA", "RESEARCH_QUERY", "RESEARCH_NOTE", "RESEARCH_GROUP"]
)
async def test_every_deletable_type_answers_false_for_a_code_that_names_nothing(call, prefix):
    assert (await call("delete", code=f"{prefix}@{MISSING}"))["result"] is False


async def test_a_type_word_without_a_code_deletes_nothing(call):
    assert (await call("delete", code="RESEARCH@"))["result"] is False


async def test_a_deleted_research_goes_to_the_trash_with_its_tree(call):
    research = (await call("research_create", title="T"))["code"]
    area = (await call("area_create", research_code=research, title="A"))["code"]
    note = (await call("note_create", research_code=research, kind="idea", title="N"))["code"]

    assert (await call("delete", code=research))["result"] is True

    assert (await call("research_list"))["result"] == []
    with pytest.raises(ToolError, match=f"Area {area} not found"):
        await call("area_get", area_code=area)
    with pytest.raises(ToolError, match=f"Note {note} not found"):
        await call("note_get", note_code=note)
    trashed = await research_crud.research_get(_bare(research), include_deleted=True)
    assert trashed is not None and trashed.deleted_at is not None
    assert (await area_crud.area_get(_bare(area), include_deleted=True)).deleted_at == trashed.deleted_at


async def test_a_restore_by_the_person_brings_it_back_whole(call):
    research = (await call("research_create", title="T", body="тело"))["code"]
    await call("area_create", research_code=research, title="A")
    await call("delete", code=research)

    assert await research_crud.research_restore(_bare(research)) is True

    view = await call("research_get", research_code=research)
    assert (view["body"], [area["title"] for area in view["areas"]]) == ("тело", ["A"])


@pytest.mark.parametrize("kind", ["research", "area", "note", "group"])
async def test_deleting_what_is_in_the_trash_already_answers_false_and_keeps_its_first_mark(call, kind):
    """For the agent a trashed row is gone, so the second call answers as for a code that names
    nothing — and moves nothing: a restore still brings back what left with the first."""
    research = (await call("research_create", title="T"))["code"]
    codes = {
        "research": research,
        "area": (await call("area_create", research_code=research, title="A"))["code"],
        "note": (await call("note_create", research_code=research, kind="idea", title="N"))["code"],
        "group": (await call("group_create", title="G"))["code"],
    }
    crud_get = {
        "research": research_crud.research_get,
        "area": area_crud.area_get,
        "note": note_crud.note_get,
        "group": group_crud.group_get,
    }[kind]
    code = codes[kind]
    await call("delete", code=code)
    first = (await crud_get(_bare(code), include_deleted=True)).deleted_at

    assert (await call("delete", code=code))["result"] is False

    assert (await crud_get(_bare(code), include_deleted=True)).deleted_at == first


async def test_a_deleted_note_goes_alone(call):
    research = (await call("research_create", title="T"))["code"]
    kept = (await call("note_create", research_code=research, kind="idea", title="Остаётся"))["code"]
    gone = (await call("note_create", research_code=research, kind="idea", title="Уходит"))["code"]

    assert (await call("delete", code=gone))["result"] is True

    assert [row["code"] for row in (await call("notes_list", research_code=research))["result"]] == [kept]


async def test_a_deleted_group_leaves_its_researches_ungrouped_and_a_restore_brings_it_back_alone(call):
    group = (await call("group_create", title="Полка"))["code"]
    research = (await call("research_create", title="R", group_code=group))["code"]

    assert (await call("delete", code=group))["result"] is True

    assert (await call("research_get", research_code=research))["group_code"] is None
    assert await group_crud.group_restore(_bare(group)) is True
    assert (await call("group_get", group_code=group))["title"] == "Полка"
    assert (await call("research_get", research_code=research))["group_code"] is None


async def test_the_five_entity_deletes_are_not_on_the_surface(mcp):
    names = {tool.name for tool in await mcp.list_tools()}

    assert "delete" in names
    assert not names & {"research_delete", "area_delete", "note_delete", "group_delete", "query_search_delete"}
