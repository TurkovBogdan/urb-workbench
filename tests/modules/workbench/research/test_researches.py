"""research server: researches and their areas — the answers' shapes, the refusals, the long fields.

A create answers with the code alone, an update with the scan and no body, a read whole and without
the way up — the page's fields: the agent knows where in the tree it works.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.research.crud import area as area_crud
from src.modules.research.crud import research as research_crud

from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db

_UNKNOWN_RESEARCH = f"RESEARCH@{MISSING}"
_UNKNOWN_AREA = f"RESEARCH_AREA@{MISSING}"


async def _research(call, **fields) -> str:
    return (await call("research_create", title="R", **fields))["code"]


# ── researches ────────────────────────────────────────────────────────────────


async def test_research_create_returns_only_the_code(call):
    created = await call("research_create", title="T", description="d", body="b")

    assert list(created) == ["code"]
    assert created["code"].startswith("RESEARCH@")


async def test_research_get_carries_the_body_areas_and_notes_and_ends_with_the_date(call):
    code = await _research(call, description="d", body="# body")
    await call("area_create", research_code=code, title="A1")
    await call("note_create", research_code=code, kind="idea", title="N1")

    view = await call("research_get", research_code=code)

    assert (view["title"], view["description"], view["body"]) == ("R", "d", "# body")
    assert list(view)[-1] == "updated_at"
    assert "created_at" not in view
    assert [set(area) for area in view["areas"]] == [{"code", "title", "description"}]
    assert [set(note) for note in view["notes"]] == [{"code", "kind", "title", "description"}]
    assert view["notes"][0]["code"].startswith("RESEARCH_NOTE@")


async def test_research_list_rows_are_lean(call):
    await _research(call)

    [row] = (await call("research_list"))["result"]

    assert set(row) == {"code", "title", "description", "group_code", "group_name", "updated_at"}


async def test_research_update_returns_the_scan_without_dates_or_body(call):
    code = await _research(call, body="тело")

    scan = await call("research_update", research_code=code, title="T2", description="d2")

    assert scan == {
        "code": code,
        "title": "T2",
        "description": "d2",
        "group_code": None,
        "group_name": "",
    }
    assert (await research_crud.research_get(code.removeprefix("RESEARCH@"))).body == "тело"


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("research_get", {}),
        ("research_update", {"title": "z"}),
        ("areas_list", {}),
        ("area_create", {"title": "A"}),
        ("notes_list", {}),
        ("note_create", {"kind": "idea", "title": "N"}),
    ],
)
async def test_a_missing_research_is_not_found(call, tool, args):
    with pytest.raises(ToolError, match=f"Research {_UNKNOWN_RESEARCH} not found"):
        await call(tool, research_code=_UNKNOWN_RESEARCH, **args)


async def test_a_research_in_the_trash_is_not_found_and_takes_nothing(call):
    """The trash keeps the research for the person; for the agent it is gone, and nothing is made
    under it."""
    code = await _research(call)
    await call("delete", code=code)

    for tool, args in (
        ("research_get", {}),
        ("research_update", {"title": "z"}),
        ("area_create", {"title": "A"}),
        ("note_create", {"kind": "idea", "title": "N"}),
    ):
        with pytest.raises(ToolError, match=f"Research {code} not found"):
            await call(tool, research_code=code, **args)

    bare = code.removeprefix("RESEARCH@")
    assert (await research_crud.research_get(bare, include_deleted=True)).title == "R"
    assert await area_crud.area_list_by_research(bare, include_deleted=True) == []


async def test_an_overlong_research_field_is_refused_and_nothing_is_written(call):
    code = await _research(call, description="d")

    with pytest.raises(ToolError, match="Research title is 150 characters long, the limit is 96 — shorten it by 54"):
        await call("research_create", title="я" * 150)
    with pytest.raises(ToolError, match="Research description is 513 characters long, the limit is 512"):
        await call("research_update", research_code=code, title="T2", description="ю" * 513)

    assert [row["code"] for row in (await call("research_list"))["result"]] == [code]
    view = await call("research_get", research_code=code)
    assert (view["title"], view["description"]) == ("R", "d")


async def test_a_field_at_its_limit_is_written_whole(call):
    code = (await call("research_create", title="я" * 96, description="ю" * 512))["code"]

    view = await call("research_get", research_code=code)

    assert (view["title"], view["description"]) == ("я" * 96, "ю" * 512)


async def test_a_control_character_in_a_research_is_refused_and_nothing_is_written(call):
    code = await _research(call, body="тело")

    with pytest.raises(ToolError, match=r"Research title holds a control character \(U\+0009\); it is a single line"):
        await call("research_create", title="с\tтабуляцией")
    with pytest.raises(ToolError, match=r"Research body holds a control character \(U\+0000\); only tabs and line breaks"):
        await call("research_update", research_code=code, title="T2", body="тело\x00")

    assert len((await call("research_list"))["result"]) == 1
    view = await call("research_get", research_code=code)
    assert (view["title"], view["body"]) == ("R", "тело")


async def test_prose_keeps_its_tabs_and_line_breaks(call):
    code = await _research(call, description="строка\tодин\r\nстрока два", body="# Тело\n\n\tотступ\n")

    view = await call("research_get", research_code=code)

    assert (view["description"], view["body"]) == ("строка\tодин\r\nстрока два", "# Тело\n\n\tотступ\n")


async def test_an_empty_string_erases_a_description_and_omitting_it_keeps_it(call):
    code = await _research(call, description="d")

    kept = await call("research_update", research_code=code, title="T2")
    erased = await call("research_update", research_code=code, description="")

    assert kept["description"] == "d"
    assert (erased["description"], erased["title"]) == ("", "T2")


# ── areas ─────────────────────────────────────────────────────────────────────


async def test_area_create_returns_only_the_code(call):
    created = await call("area_create", research_code=await _research(call), title="A", description="d")

    assert list(created) == ["code"]
    assert created["code"].startswith("RESEARCH_AREA@")


async def test_area_get_shows_the_brief_before_the_body_and_hides_the_way_up(call):
    area = (
        await call(
            "area_create",
            research_code=await _research(call),
            title="A",
            objective="obj",
            scope="sc",
            expectations="ex",
        )
    )["code"]

    view = await call("area_get", area_code=area)

    assert list(view) == [
        "code",
        "title",
        "description",
        "objective",
        "scope",
        "expectations",
        "body",
        "updated_at",
    ]
    assert (view["objective"], view["scope"], view["expectations"]) == ("obj", "sc", "ex")


async def test_areas_list_is_the_scan_layer(call):
    research = await _research(call)
    await call("area_create", research_code=research, title="One")
    await call("area_create", research_code=research, title="Two")

    rows = (await call("areas_list", research_code=research))["result"]

    assert {row["title"] for row in rows} == {"One", "Two"}
    assert all(set(row) == {"code", "title", "description"} for row in rows)


async def test_area_update_writes_the_synthesis_into_the_body(call):
    area = (await call("area_create", research_code=await _research(call), title="A"))["code"]

    scan = await call("area_update", area_code=area, description="d2", objective="o2", body="# synth")

    assert scan == {"code": area, "title": "A", "description": "d2"}
    view = await call("area_get", area_code=area)
    assert (view["objective"], view["body"]) == ("o2", "# synth")


@pytest.mark.parametrize(("tool", "args"), [("area_get", {}), ("area_update", {"title": "z"})])
async def test_a_missing_area_is_not_found(call, tool, args):
    with pytest.raises(ToolError, match=f"Area {_UNKNOWN_AREA} not found"):
        await call(tool, area_code=_UNKNOWN_AREA, **args)


async def test_the_brief_is_wider_than_the_description(call):
    """Two limits: confusing them would refuse the area's plan at the measure of a list line."""
    research = await _research(call)
    brief = "b" * 1024
    area = (
        await call("area_create", research_code=research, title="A", description="d" * 512, objective=brief)
    )["code"]

    view = await call("area_get", area_code=area)

    assert (len(view["description"]), view["objective"]) == (512, brief)
    with pytest.raises(ToolError, match="Area objective is 1025 characters long, the limit is 1024"):
        await call("area_update", area_code=area, objective=brief + "!")
    with pytest.raises(ToolError, match="Area description is 1024 characters long, the limit is 512"):
        await call("area_create", research_code=research, title="A2", description=brief)
    assert [row["code"] for row in (await call("areas_list", research_code=research))["result"]] == [area]
    assert (await call("area_get", area_code=area))["objective"] == brief
