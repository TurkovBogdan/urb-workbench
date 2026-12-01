"""research server: groups — the four tools, filing researches into them, and how a group outlives
the operations around it.

A group is a folder over the registry: the agent names it and files researches into it; how it
looks and where it stands in the list is the person's, and never reaches this surface.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.research.crud import group as group_crud
from src.modules.research.crud import research as research_crud

from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db

_UNKNOWN_GROUP = f"RESEARCH_GROUP@{MISSING}"


async def test_create_returns_only_the_tagged_code(call):
    created = await call("group_create", title="Фронтенд")

    assert list(created) == ["code"]
    assert created["code"].startswith("RESEARCH_GROUP@")


async def test_get_answers_with_the_code_it_was_asked_for(call):
    code = (await call("group_create", title="G", description="что тут лежит"))["code"]

    row = await call("group_get", group_code=code)

    assert row == {
        "code": code,
        "title": "G",
        "description": "что тут лежит",
        "updated_at": row["updated_at"],
    }


async def test_the_list_is_in_the_order_the_person_set(call):
    await group_crud.group_create(title="Бета", sort=100)
    await group_crud.group_create(title="Альфа", sort=900)

    rows = (await call("group_list"))["result"]

    assert [row["title"] for row in rows] == ["Альфа", "Бета"]


async def test_groups_of_one_position_are_listed_by_title(call):
    """A new group takes the default position, so the tie is broken by the title — not by the
    random code, which would shuffle the list from one call to the next."""
    for title in ("Ваня", "Аня", "Боря"):
        await call("group_create", title=title)

    rows = (await call("group_list"))["result"]

    assert [row["title"] for row in rows] == ["Аня", "Боря", "Ваня"]


async def test_reordering_in_the_interface_reorders_the_agent_s_list(call):
    first = await group_crud.group_create(title="Первая", sort=900)
    second = await group_crud.group_create(title="Вторая", sort=100)
    tagged = [f"RESEARCH_GROUP@{first.code}", f"RESEARCH_GROUP@{second.code}"]

    assert [g["code"] for g in (await call("group_list"))["result"]] == tagged

    await group_crud.group_update(second.code, sort=1000)

    assert [g["code"] for g in (await call("group_list"))["result"]] == tagged[::-1]


async def test_update_keeps_the_fields_left_out(call):
    code = (await call("group_create", title="Старое", description="что тут лежит"))["code"]

    row = await call("group_update", group_code=code, title="Новое")

    assert (row["title"], row["description"]) == ("Новое", "что тут лежит")


async def test_the_person_s_icon_and_position_survive_an_agent_s_edit(call):
    code = (await call("group_create", title="G"))["code"]
    bare = code.removeprefix("RESEARCH_GROUP@")
    await group_crud.group_update(bare, icon="flask", sort=900)

    await call("group_update", group_code=code, title="G2", description="d")

    row = await group_crud.group_get(bare)
    assert (row.title, row.icon, row.sort) == ("G2", "flask", 900)


async def test_the_agent_never_sees_how_a_group_looks_or_where_it_stands(mcp, call):
    """Neither an argument, nor a field of an answer, nor a palette tool."""
    presentation = {"icon", "color", "sort"}
    group_tools = [tool for tool in await mcp.list_tools() if tool.name.startswith("group_")]
    assert len(group_tools) == 4
    for tool in group_tools:
        assert not presentation & set(tool.input_schema["properties"])

    code = (await call("group_create", title="G"))["code"]
    answers = [
        await call("group_get", group_code=code),
        await call("group_update", group_code=code, title="G2"),
        (await call("group_list"))["result"][0],
    ]
    for answer in answers:
        assert not presentation & set(answer)


@pytest.mark.parametrize("tool", ["group_get", "group_update"])
async def test_a_missing_group_is_not_found(call, tool):
    with pytest.raises(ToolError, match=f"Group {_UNKNOWN_GROUP} not found"):
        await call(tool, group_code=_UNKNOWN_GROUP)


async def test_an_overlong_field_is_refused_and_nothing_is_written(call):
    code = (await call("group_create", title="Было", description="d"))["code"]

    with pytest.raises(ToolError, match="Group title is 200 characters long, the limit is 96"):
        await call("group_create", title="я" * 200)
    with pytest.raises(ToolError, match="Group description is 600 characters long, the limit is 512"):
        await call("group_update", group_code=code, title="Стало", description="ю" * 600)

    assert [row["code"] for row in (await call("group_list"))["result"]] == [code]
    row = await call("group_get", group_code=code)
    assert (row["title"], row["description"]) == ("Было", "d")


# ── filing researches ─────────────────────────────────────────────────────────


async def test_a_research_is_filed_into_a_group_and_reports_it(call):
    group = (await call("group_create", title="Экология"))["code"]

    research = (await call("research_create", title="Парки", group_code=group))["code"]

    view = await call("research_get", research_code=research)
    assert (view["group_code"], view["group_name"]) == (group, "Экология")


async def test_an_ungrouped_research_reports_an_empty_pair(call):
    research = (await call("research_create", title="Сам по себе"))["code"]

    view = await call("research_get", research_code=research)

    assert (view["group_code"], view["group_name"]) == (None, "")


async def test_the_group_name_follows_a_rename(call):
    """The name comes by a join, not as a copy — a renamed group shows at once."""
    group = (await call("group_create", title="Старое имя"))["code"]
    research = (await call("research_create", title="R", group_code=group))["code"]

    await call("group_update", group_code=group, title="Новое имя")

    assert (await call("research_get", research_code=research))["group_name"] == "Новое имя"


async def test_research_update_moves_unfiles_and_keeps_the_group(call):
    first = (await call("group_create", title="Первая"))["code"]
    second = (await call("group_create", title="Вторая"))["code"]
    research = (await call("research_create", title="R", group_code=first))["code"]

    moved = await call("research_update", research_code=research, group_code=second)
    kept = await call("research_update", research_code=research, title="R2")
    unfiled = await call("research_update", research_code=research, group_code="")

    assert (moved["group_code"], moved["group_name"]) == (second, "Вторая")
    assert (kept["group_code"], kept["group_name"]) == (second, "Вторая")
    assert (unfiled["group_code"], unfiled["group_name"]) == (None, "")


async def test_research_list_filters_by_a_group_by_none_or_not_at_all(call):
    group = (await call("group_create", title="Полка"))["code"]
    await call("research_create", title="На полке", group_code=group)
    await call("research_create", title="Без полки")

    everything = (await call("research_list"))["result"]
    filed = (await call("research_list", group_code=group))["result"]
    bare = (await call("research_list", group_code=group.removeprefix("RESEARCH_GROUP@")))["result"]
    ungrouped = (await call("research_list", group_code=""))["result"]

    assert {row["title"] for row in everything} == {"На полке", "Без полки"}
    by_title = {row["title"]: row for row in everything}
    assert by_title["Без полки"]["group_code"] is None
    assert by_title["На полке"]["group_name"] == "Полка"
    assert [row["title"] for row in filed] == [row["title"] for row in bare] == ["На полке"]
    assert [row["title"] for row in ungrouped] == ["Без полки"]


async def test_the_list_of_an_empty_group_is_empty(call):
    group = (await call("group_create", title="Пустая"))["code"]
    await call("research_create", title="Без полки")

    assert (await call("research_list", group_code=group))["result"] == []


@pytest.mark.parametrize(
    ("tool", "needs_research"),
    [("research_create", False), ("research_update", True), ("research_list", False)],
)
async def test_an_unknown_group_is_refused_and_nothing_is_filed(call, tool, needs_research):
    args = {"group_code": _UNKNOWN_GROUP}
    if tool == "research_create":
        args["title"] = "R"
    if needs_research:
        args["research_code"] = (await call("research_create", title="R"))["code"]

    with pytest.raises(ToolError, match=f"Group {_UNKNOWN_GROUP} not found"):
        await call(tool, **args)

    assert all(row.group_code is None for row, _ in await research_crud.research_list_with_group())
    assert len(await research_crud.research_list_with_group()) == (1 if needs_research else 0)


async def test_a_group_s_code_works_with_and_without_its_type_word(call):
    tagged = (await call("group_create", title="Полка"))["code"]
    bare = tagged.removeprefix("RESEARCH_GROUP@")

    assert (await call("group_get", group_code=bare))["code"] == tagged
    research = (await call("research_create", title="R", group_code=bare))["code"]
    assert (await call("research_get", research_code=research))["group_code"] == tagged


# ── a group around the other operations ──────────────────────────────────────


async def test_deleting_a_group_unfiles_every_research_and_keeps_them(call):
    group = (await call("group_create", title="Полка"))["code"]
    codes = [(await call("research_create", title=f"R{i}", group_code=group))["code"] for i in range(3)]

    assert (await call("delete", code=group))["result"] is True

    for code in codes:
        view = await call("research_get", research_code=code)
        assert (view["group_code"], view["group_name"]) == (None, "")
    assert (await call("group_list"))["result"] == []


async def test_a_deleted_group_is_not_found_and_takes_no_research(call):
    group = (await call("group_create", title="Полка"))["code"]
    await call("delete", code=group)
    research = (await call("research_create", title="R"))["code"]

    with pytest.raises(ToolError, match="Group .* not found"):
        await call("group_get", group_code=group)
    with pytest.raises(ToolError, match="Group .* not found"):
        await call("research_update", research_code=research, group_code=group)


async def test_a_group_outlives_deleting_a_research_it_holds(call):
    group = (await call("group_create", title="Полка"))["code"]
    doomed = (await call("research_create", title="R1", group_code=group))["code"]
    kept = (await call("research_create", title="R2", group_code=group))["code"]

    await call("delete", code=doomed)

    assert (await call("group_get", group_code=group))["title"] == "Полка"
    assert (await call("research_get", research_code=kept))["group_name"] == "Полка"


async def test_a_body_edit_keeps_the_research_in_its_group(call):
    group = (await call("group_create", title="Полка"))["code"]
    research = (await call("research_create", title="R", group_code=group, body="# Итог"))["code"]

    await call("body_add", code=research, text="\nещё абзац", position="end")

    view = await call("research_get", research_code=research)
    assert (view["group_code"], view["group_name"]) == (group, "Полка")
    assert view["body"].endswith("ещё абзац")
