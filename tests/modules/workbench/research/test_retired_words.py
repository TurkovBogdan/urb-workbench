"""Every code argument of the ``research`` server, under a retired word: nothing read, nothing written.

A web search run or page under its old word (``SEARCH@``, ``PAGE@``) names nothing, and neither does
an old word of the tasks, the handbook's ``CODEX@`` or a research's own word from before it took
``RESEARCH_`` (``AREA@``, ``SOURCE@``, …), even over the hash of the very row it once named: every
argument that takes a code answers it as a code that does not exist, with no hint of the word that
took its place. ``sources_refetch`` reports per code rather than refusing, and reports an old code
as not found; ``move`` refuses its whole list over one old code in it. The arguments are swept from
the server's own schemas, so a new tool or argument that takes a code joins the table below or fails
the sweep.
"""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from fastmcp.exceptions import ToolError

from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.web_search.providers.base import FetchOutcome

from tests.modules.research.conftest import FetchStub, FinderStub, hits

pytestmark = pytest.mark.db

RETIRED = (
    "SEARCH",
    "PAGE",
    "TASKGROUP",
    "GROUP",
    "STAGE",
    "JOURNAL",
    "NOTE",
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
    "group_code", "research_code", "area_code", "source_code", "note_code", "code", "codes",
}

# Every argument that takes a code, and what else its tool needs, built from the world; the
# argument under test gets the old code. ``sources_refetch`` answers per code — its own test.
_CASES = {
    ("group_get", "group_code"): lambda w: {},
    ("group_update", "group_code"): lambda w: {"title": "Иначе"},
    ("research_create", "group_code"): lambda w: {"title": "Ещё"},
    ("research_get", "research_code"): lambda w: {},
    ("research_list", "group_code"): lambda w: {},
    ("research_update", "research_code"): lambda w: {"title": "Иначе"},
    ("research_update", "group_code"): lambda w: {"research_code": w.research},
    ("query_search_run", "area_code"): lambda w: {"query": "тарифы"},
    ("query_search_list", "code"): lambda w: {},
    ("area_create", "research_code"): lambda w: {"title": "Ещё"},
    ("areas_list", "research_code"): lambda w: {},
    ("area_get", "area_code"): lambda w: {},
    ("area_update", "area_code"): lambda w: {"title": "Иначе"},
    ("sources_list", "code"): lambda w: {},
    ("source_get", "source_code"): lambda w: {},
    ("source_review", "source_code"): lambda w: {"decision": "keep", "relevance": 5},
    ("note_create", "research_code"): lambda w: {"kind": "idea", "title": "Ещё"},
    ("notes_list", "research_code"): lambda w: {},
    ("note_get", "note_code"): lambda w: {},
    ("note_update", "note_code"): lambda w: {"title": "Иначе"},
    ("body_set", "code"): lambda w: {"text": "х"},
    ("body_replace", "code"): lambda w: {"find": "Тело", "text": "х"},
    ("body_set_section", "code"): lambda w: {"heading": "# Тело", "text": "х"},
    ("body_add", "code"): lambda w: {"text": "х", "position": "end"},
    ("delete", "code"): lambda w: {},
    ("move", "research_code"): lambda w: {"codes": [f"RESEARCH_AREA@{w.bare['area']}"]},
    ("interface_open", "code"): lambda w: {},
}
# A list of codes refused whole over one of them: the old code goes in as its only item.
_LISTED = {("move", "codes"): lambda w: {"research_code": w.research}}
_PER_CODE = {("sources_refetch", "codes")}


@pytest.fixture
async def world(call, engines, monkeypatch):
    """A group with a research, its area with a search and the source it found, and its note — live
    rows the old words' hashes point at."""
    monkeypatch.setattr(
        "src.modules.workbench.research.tools.interface.webbrowser.open", lambda url: True
    )
    engines(FinderStub(hits("https://ex.com/0")), FetchStub(pages={"https://ex.com/0": FetchOutcome(content="# b")}))
    group = (await call("group_create", title="Тарифы"))["code"]
    research = (
        await call("research_create", title="Рынок", body="# Тело\n", group_code=group)
    )["code"]
    area = (await call("area_create", research_code=research, title="Цены"))["code"]
    note = (await call("note_create", research_code=research, kind="idea", title="Мысль"))["code"]
    search = await call("query_search_run", area_code=area, query="тарифы")
    codes = {
        "group": group,
        "research": research,
        "area": area,
        "note": note,
        "query": search["code"],
        "source": search["sources"][0]["code"],
    }
    bare = {name: code.split("@", 1)[1] for name, code in codes.items()}
    return SimpleNamespace(
        research=research,
        bare=bare,
        hashes={
            "SEARCH": bare["area"],
            "PAGE": bare["research"],
            "TASKGROUP": bare["group"],
            "GROUP": bare["group"],
            "STAGE": bare["area"],
            "JOURNAL": bare["note"],
            "NOTE": bare["note"],
            "CODEX": bare["research"],
            "RESEARCHGROUP": bare["group"],
            "AREA": bare["area"],
            "RESEARCHNOTE": bare["note"],
            "QUERY": bare["query"],
            "SOURCE": bare["source"],
        },
    )


async def _state(world) -> tuple:
    """What a refused call must leave as it was."""
    research = await research_crud.research_get(world.bare["research"])
    area = await area_crud.area_get(world.bare["area"])
    note = await note_crud.note_get(world.bare["note"])
    group = await group_crud.group_get(world.bare["group"])
    source, _ = await source_document_crud.source_document_get(world.bare["source"])
    return (
        (research.title, research.body, research.group_code, research.updated_at),
        (area.title, area.updated_at),
        (note.title, note.updated_at),
        (group.title, group.updated_at),
        (source.status, source.relevance, source.note, source.updated_at),
        len(await area_crud.area_list_by_research(research.code)),
        len(await note_crud.note_list_by_research(research.code)),
        len(await source_query_crud.source_query_list_by_area(area.code)),
        len(await research_crud.research_list_with_group()),
    )


async def test_every_code_argument_is_in_the_table(mcp):
    swept = {
        (tool.name, name)
        for tool in await mcp.list_tools()
        for name in tool.input_schema.get("properties", {})
        if name in _CODE_ARGUMENTS
    }

    assert swept == set(_CASES) | set(_LISTED) | _PER_CODE, "a tool or an argument that takes a code is missing"


@pytest.mark.parametrize("retired", RETIRED)
async def test_a_retired_word_does_not_exist_for_any_code_argument(call, world, retired):
    old = f"{retired}@{world.hashes[retired]}"
    before = await _state(world)

    for (tool, argument), rest in sorted(_CASES.items()):
        with pytest.raises(ToolError) as refused:
            await call(tool, **{**rest(world), argument: old})
        message = str(refused.value)
        assert f" {old} does not exist." in message, (tool, argument, message)
        assert not CURRENT_WORD.search(message), (tool, argument, message)

    assert await _state(world) == before


@pytest.mark.parametrize("retired", RETIRED)
async def test_a_retired_word_in_a_list_of_codes_does_not_exist(call, world, retired):
    old = f"{retired}@{world.hashes[retired]}"
    before = await _state(world)

    for (tool, argument), rest in sorted(_LISTED.items()):
        with pytest.raises(ToolError) as refused:
            await call(tool, **{**rest(world), argument: [old]})
        message = str(refused.value)
        assert f" {old} does not exist." in message, (tool, argument, message)
        assert not CURRENT_WORD.search(message), (tool, argument, message)

    assert await _state(world) == before


@pytest.mark.parametrize("retired", RETIRED)
async def test_a_refetch_reports_a_retired_word_as_not_found(call, world, retired):
    old = f"{retired}@{world.hashes[retired]}"
    before = await _state(world)

    answer = await call("sources_refetch", codes=[old])

    assert answer == {"sources": [], "skipped": [{"code": old, "reason": "not_found"}]}
    assert await _state(world) == before
