"""research server: ``move`` — areas and notes carried into another research in one call.

The rules are the domain's (``tests/modules/research/test_move.py``); here is what the tool adds:
the dispatch by the code's type word and its refusals before the database, the «not found» that
names every code at fault and moves nothing, and the move as the agent meets it — read back through
the other tools of the server.
"""

from __future__ import annotations

import re

import pytest
from fastmcp.exceptions import ToolError

from src.modules.web_search.providers.base import FetchOutcome

from tests.modules.research.conftest import FetchStub, FinderStub, hits
from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db

_URLS = ("https://ex.com/0", "https://ex.com/1")


async def _split_world(call, engines) -> dict[str, str]:
    """A research with two areas — the first searched, two sources found — and two notes, plus an
    empty research to move into: the codes as the agent holds them."""
    engines(FinderStub(hits(*_URLS)), FetchStub(pages={url: FetchOutcome(content="# b") for url in _URLS}))
    research = (await call("research_create", title="Большое"))["code"]
    searched = (await call("area_create", research_code=research, title="A1"))["code"]
    plain = (await call("area_create", research_code=research, title="A2"))["code"]
    await call("query_search_run", area_code=searched, query="q")
    leaving = (await call("note_create", research_code=research, kind="question", title="Уходит"))["code"]
    staying = (await call("note_create", research_code=research, kind="decision", title="Остаётся"))["code"]
    part = (await call("research_create", title="Часть"))["code"]
    return {
        "research": research,
        "searched": searched,
        "plain": plain,
        "leaving": leaving,
        "staying": staying,
        "part": part,
    }


def _codes(listing: dict) -> list[str]:
    return [row["code"] for row in listing["result"]]


async def test_a_move_answers_what_went_and_the_other_tools_find_it_there(call, engines):
    world = await _split_world(call, engines)

    moved = await call("move", codes=[world["searched"], world["leaving"]], research_code=world["part"])

    assert moved == {
        "areas": [{"code": world["searched"], "from_research_code": world["research"], "searches": 1, "sources": 2}],
        "notes": [{"code": world["leaving"], "from_research_code": world["research"]}],
        "unchanged": [],
    }
    assert _codes(await call("areas_list", research_code=world["part"])) == [world["searched"]]
    assert _codes(await call("areas_list", research_code=world["research"])) == [world["plain"]]
    assert _codes(await call("notes_list", research_code=world["part"])) == [world["leaving"]]
    assert _codes(await call("notes_list", research_code=world["research"])) == [world["staying"]]
    assert len((await call("query_search_list", code=world["part"]))["result"]) == 1
    assert len((await call("sources_list", code=world["part"]))["result"]) == 2
    assert (await call("sources_list", code=world["research"]))["result"] == []


async def test_every_code_at_fault_is_named_and_nothing_moves(call, engines):
    world = await _split_world(call, engines)
    await call("delete", code=world["plain"])
    missing_note = f"RESEARCH_NOTE@{MISSING}"

    expected = f"Area {world['plain']} not found. Note {missing_note} not found. Nothing was moved."
    with pytest.raises(ToolError, match=re.escape(expected)):
        await call("move", codes=[world["searched"], world["plain"], missing_note], research_code=world["part"])

    assert _codes(await call("areas_list", research_code=world["part"])) == []
    assert _codes(await call("areas_list", research_code=world["research"])) == [world["searched"]]
    assert len((await call("sources_list", code=world["research"]))["result"]) == 2


async def test_a_target_in_the_trash_is_not_found_and_nothing_moves(call, engines):
    world = await _split_world(call, engines)
    await call("delete", code=world["part"])

    expected = f"Research {world['part']} not found. Nothing was moved."
    with pytest.raises(ToolError, match=re.escape(expected)):
        await call("move", codes=[world["searched"], world["leaving"]], research_code=world["part"])

    # Made within one second, the two share a creation time and come in the order of their codes.
    assert set(_codes(await call("areas_list", research_code=world["research"]))) == {world["searched"], world["plain"]}
    assert set(_codes(await call("notes_list", research_code=world["research"]))) == {world["leaving"], world["staying"]}


async def test_a_repeated_move_comes_back_unchanged(call, engines):
    world = await _split_world(call, engines)
    await call("move", codes=[world["searched"], world["leaving"]], research_code=world["part"])

    again = await call("move", codes=[world["searched"], world["leaving"]], research_code=world["part"])

    assert (again["areas"], again["notes"], again["unchanged"]) == ([], [], [world["searched"], world["leaving"]])


async def test_a_word_in_lower_case_is_read_and_a_code_sent_twice_moves_once(call, engines):
    world = await _split_world(call, engines)

    moved = await call(
        "move", codes=[world["searched"].lower(), world["searched"]], research_code=world["part"].lower()
    )

    assert [area["code"] for area in moved["areas"]] == [world["searched"]]
    assert _codes(await call("areas_list", research_code=world["part"])) == [world["searched"]]


@pytest.mark.parametrize(
    "code",
    [
        MISSING,
        f"RESEARCH_QUERY@{MISSING}",
        f"RESEARCH_SOURCE@{MISSING}",
        f"RESEARCH@{MISSING}",
        f"TASK_NOTE@{MISSING}",
    ],
)
async def test_a_code_that_does_not_move_is_refused_naming_the_forms_that_do(call, code):
    with pytest.raises(ToolError, match="move takes RESEARCH_AREA@ and RESEARCH_NOTE@ codes"):
        await call("move", codes=[f"RESEARCH_AREA@{MISSING}", code], research_code=f"RESEARCH@{MISSING}")


async def test_a_word_no_part_of_the_installation_uses_names_nothing(call):
    with pytest.raises(ToolError, match="does not exist"):
        await call("move", codes=[f"SOURCE@{MISSING}"], research_code=f"RESEARCH@{MISSING}")


@pytest.mark.parametrize("count", [0, 51])
async def test_the_list_holds_1_to_50_codes(call, count):
    with pytest.raises(ToolError, match=re.escape(f"Pass 1 to 50 codes, got {count}.")):
        await call("move", codes=[f"RESEARCH_AREA@{MISSING}"] * count, research_code=f"RESEARCH@{MISSING}")
