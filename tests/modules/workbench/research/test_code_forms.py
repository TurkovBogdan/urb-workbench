"""research server: the forms a code comes in — the type word, its absence, its case, a foreign one.

A typed argument takes the bare code and either case, and answers with the canonical form; a code of
another type is a mixed-up argument, refused naming both types before anything is read — never a
quiet «not found». Where the type word picks the entity (``delete``, ``sources_list``, ``body_*``,
``interface_open``), a bare code is not a shortcut but nothing, and the refusal names the forms that
work.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db


async def test_a_typed_read_takes_the_code_bare_and_in_lower_case(call):
    code = (await call("research_create", title="R"))["code"]
    bare = code.removeprefix("RESEARCH@")
    area = (await call("area_create", research_code=bare.lower(), title="A"))["code"]

    assert (await call("research_get", research_code=bare))["code"] == code
    assert (await call("research_get", research_code=code.lower()))["code"] == code
    assert [row["code"] for row in (await call("areas_list", research_code=bare))["result"]] == [area]


@pytest.mark.parametrize(
    ("tool", "args", "given", "expected"),
    [
        ("research_get", {"research_code": f"RESEARCH_AREA@{MISSING}"}, "RESEARCH_AREA", "RESEARCH"),
        ("area_get", {"area_code": f"RESEARCH@{MISSING}"}, "RESEARCH", "RESEARCH_AREA"),
        ("note_get", {"note_code": f"TASK_NOTE@{MISSING}"}, "TASK_NOTE", "RESEARCH_NOTE"),
        ("group_get", {"group_code": f"TASK_GROUP@{MISSING}"}, "TASK_GROUP", "RESEARCH_GROUP"),
        ("source_get", {"source_code": f"WEB_PAGE@{MISSING}"}, "WEB_PAGE", "RESEARCH_SOURCE"),
        (
            "query_search_run",
            {"area_code": f"RESEARCH_QUERY@{MISSING}", "query": "q"},
            "RESEARCH_QUERY",
            "RESEARCH_AREA",
        ),
        ("research_list", {"group_code": f"RESEARCH@{MISSING}"}, "RESEARCH", "RESEARCH_GROUP"),
    ],
)
async def test_a_code_of_another_type_is_refused_naming_both(call, tool, args, given, expected):
    with pytest.raises(ToolError, match=f"names {given}@, while this argument takes {expected}@"):
        await call(tool, **args)


@pytest.mark.parametrize(
    ("args", "words"),
    [
        ({"research_code": f"RESEARCH_AREA@{MISSING}"}, ("RESEARCH_AREA@", "RESEARCH@")),
        ({"research_code": "RESEARCH@"}, ("RESEARCH@",)),
    ],
    ids=["foreign-word", "word-alone"],
)
async def test_a_refusal_puts_no_article_before_a_type_word(call, args, words):
    """«a RESEARCH_AREA@» reads as a typo of the server's: the refusal names a type word bare."""
    with pytest.raises(ToolError) as refused:
        await call("research_get", **args)

    assert all(f" a {word}" not in str(refused.value) for word in words)


async def test_a_foreign_group_code_files_nothing(call):
    """The refusal comes before the write: the research is not made under a mixed-up group."""
    with pytest.raises(ToolError, match="this argument takes RESEARCH_GROUP@"):
        await call("research_create", title="R", group_code=f"TASK_GROUP@{MISSING}")

    assert (await call("research_list"))["result"] == []


async def test_a_foreign_group_code_writes_none_of_the_fields_sent_with_it(call):
    code = (await call("research_create", title="Было", body="тело"))["code"]

    with pytest.raises(ToolError, match="this argument takes RESEARCH_GROUP@"):
        await call(
            "research_update", research_code=code, title="Стало", body="новое", group_code=f"TASK_GROUP@{MISSING}"
        )

    view = await call("research_get", research_code=code)
    assert (view["title"], view["body"], view["group_code"]) == ("Было", "тело", None)


@pytest.mark.parametrize(
    ("tool", "args", "forms"),
    [
        (
            "delete",
            {"code": MISSING},
            "RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@ / RESEARCH_NOTE@ / RESEARCH_GROUP@",
        ),
        ("sources_list", {"code": MISSING}, "RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@"),
        ("query_search_list", {"code": MISSING}, "RESEARCH_AREA@ or RESEARCH@"),
        ("interface_open", {"code": MISSING}, "RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@"),
        ("body_set", {"code": MISSING, "text": "x"}, "RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@"),
    ],
    ids=["delete", "sources_list", "query_search_list", "interface_open", "body_set"],
)
async def test_a_tool_that_dispatches_on_the_type_refuses_a_bare_code(call, tool, args, forms):
    with pytest.raises(ToolError, match=forms):
        await call(tool, **args)


async def test_the_type_word_is_read_in_any_case(call):
    code = (await call("research_create", title="R"))["code"]

    await call("body_set", code=code.lower(), text="тело")

    assert (await call("research_get", research_code=code))["body"] == "тело"
    assert (await call("delete", code=code.lower()))["result"] is True
