"""research server: the body editor — body_set / body_replace / body_set_section / body_add.

The transforms are pinned by the domain's tests (``tests/modules/research/test_body_*``); here is
what the tools add: the shapes of the answers — a receipt, seams, a preview of the cut — the code
answered canonical, the three types that have a body, and a refusal that writes nothing.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.research.crud import research as research_crud
from src.modules.research.services.body import (
    PREVIEW_ELISION_MARK,
    PREVIEW_WINDOW_CHARS,
    SEAM_TEXT_PLACEHOLDER,
)

from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db


async def _research(call, body: str = "") -> str:
    return (await call("research_create", title="R", body=body))["code"]


async def _body(code: str) -> str:
    return (await research_crud.research_get(code.removeprefix("RESEARCH@"), include_deleted=True)).body


async def test_body_set_answers_with_a_receipt_not_the_body(call):
    code = await _research(call, body="old")

    receipt = await call("body_set", code=code, text="новое тело")

    assert receipt == {"code": code, "length": len("новое тело")}
    assert (await call("research_get", research_code=code))["body"] == "новое тело"


async def test_each_of_the_three_types_takes_a_body(call):
    research = await _research(call)
    area = (await call("area_create", research_code=research, title="A"))["code"]
    note = (await call("note_create", research_code=research, kind="idea", title="N"))["code"]

    for code, reader, key in (
        (research, "research_get", "research_code"),
        (area, "area_get", "area_code"),
        (note, "note_get", "note_code"),
    ):
        assert (await call("body_set", code=code, text="я" * 5000))["code"] == code
        assert (await call(reader, **{key: code}))["body"] == "я" * 5000


async def test_the_code_comes_back_canonical(call):
    code = await _research(call)

    receipt = await call("body_set", code=code.lower(), text="x")

    assert receipt["code"] == code


async def test_body_replace_single_returns_one_seam(call):
    research = await _research(call)
    area = (await call("area_create", research_code=research, title="A"))["code"]
    await call("body_set", code=area, text="alpha beta")

    answer = await call("body_replace", code=area, find="beta", text="gamma")

    assert answer == {"code": area, "replaced": 1, "edits": [f"alpha {SEAM_TEXT_PLACEHOLDER}"]}
    assert (await call("area_get", area_code=area))["body"] == "alpha gamma"


async def test_body_replace_all_returns_a_seam_per_occurrence(call):
    code = await _research(call, body="a b a b a")

    answer = await call("body_replace", code=code, find="a", text="c", mode="all")

    assert answer["replaced"] == 3 == len(answer["edits"])
    assert answer["edits"][1] == f"c b {SEAM_TEXT_PLACEHOLDER} b c"
    assert await _body(code) == "c b c b c"


async def test_body_replace_never_echoes_the_text_it_was_given(call):
    code = await _research(call, body="alpha beta")

    answer = await call("body_replace", code=code, find="beta", text="ЗАМЕНА" * 50)

    assert all("ЗАМЕНА" not in seam for seam in answer["edits"])


@pytest.mark.parametrize(
    ("body", "args", "refusal"),
    [
        ("a a", {"find": "a", "text": "b"}, "occurs 2 times"),
        ("x", {"find": "z", "text": "y", "mode": "all"}, "not found in body"),
        ("x", {"find": "", "text": "y", "mode": "all"}, "find must not be empty"),
        ("x", {"find": "x", "text": "y", "mode": "every"}, "mode must be 'single' or 'all'"),
    ],
    ids=["repeated", "absent", "empty-find", "bad-mode"],
)
async def test_a_refused_replace_writes_nothing(call, body, args, refusal):
    code = await _research(call, body=body)

    with pytest.raises(ToolError, match=refusal):
        await call("body_replace", code=code, **args)

    assert await _body(code) == body


async def test_body_set_section_on_a_note_returns_the_block_it_cut(call):
    research = await _research(call)
    note = (
        await call("note_create", research_code=research, kind="idea", title="N", body="# A\nx\n## B\ny")
    )["code"]

    answer = await call("body_set_section", code=note, heading="## B", text="## B2\nz")

    assert answer == {"code": note, "removed": "## B\ny", "removed_length": 6, "stopped_at": None}
    assert (await call("note_get", note_code=note))["body"] == "# A\nx\n## B2\nz"


async def test_body_set_section_repeated_leaves_one_blank_line_before_the_next_heading(call):
    """The agents of the test research ended the text with a blank line, as the description then
    told them, and every call added one more line break to the body."""
    code = await _research(call, body="## A\nстарое\n\n## B\nb\n")

    first = await call("body_set_section", code=code, heading="## A", text="## A\nновое\n\n")
    second = await call("body_set_section", code=code, heading="## A", text="## A\nновое\n\n")

    assert await _body(code) == "## A\nновое\n\n## B\nb\n"
    assert (first["removed"], second["removed"]) == ("## A\nстарое", "## A\nновое")
    assert second["removed_length"] == len("## A\nновое")


async def test_a_control_character_in_an_edit_is_refused_and_writes_nothing(call):
    code = await _research(call, body="тело")

    for tool, args in (
        ("body_set", {"text": "\x00"}),
        ("body_add", {"text": "\x1b[31m", "position": "end"}),
        ("body_replace", {"find": "тело", "text": "\x07"}),
    ):
        with pytest.raises(ToolError, match="Text holds a control character"):
            await call(tool, code=code, **args)

    assert await _body(code) == "тело"


async def test_body_set_section_previews_a_long_block_and_names_its_length(call):
    block = "## A\n" + "z" * 400 + "\nконец раздела"
    code = await _research(call, body=f"{block}\n## B\nb")

    answer = await call("body_set_section", code=code, heading="## A", text="## A2")

    assert answer["removed_length"] == len(block)
    assert PREVIEW_ELISION_MARK in answer["removed"]
    assert len(answer["removed"]) == PREVIEW_WINDOW_CHARS * 2 + len(PREVIEW_ELISION_MARK)
    assert answer["removed"].endswith("конец раздела")
    assert answer["stopped_at"] == "## B"


async def test_a_fenced_comment_is_no_heading(call):
    code = await _research(call, body="## A\n```python\n# считаем\nn = 1\n```\ntail\n## B\nb")

    answer = await call("body_set_section", code=code, heading="## A", text="## A2")

    assert answer["stopped_at"] == "## B"
    assert await _body(code) == "## A2\n## B\nb"


async def test_a_repeated_heading_is_refused_and_a_path_picks_one(call):
    code = await _research(call, body="## A\n### x\n1\n## B\n### x\n2")

    with pytest.raises(ToolError, match="occurs 2 times in the body .* '## A > ### x'"):
        await call("body_set_section", code=code, heading="### x", text="y")
    answer = await call("body_set_section", code=code, heading="## B > ### x", text="### x\nнового")

    assert answer["removed"] == "### x\n2"
    assert await _body(code) == "## A\n### x\n1\n## B\n### x\nнового"


async def test_every_segment_of_a_path_carries_its_own_hashes(call):
    code = await _research(call, body="## A\n### x\n1")

    with pytest.raises(ToolError, match="is not a markdown heading"):
        await call("body_set_section", code=code, heading="A > ### x", text="y")

    assert await _body(code) == "## A\n### x\n1"


async def test_body_add_start_and_end(call):
    code = await _research(call, body="MID")

    await call("body_add", code=code, text="PRE ", position="start")
    answer = await call("body_add", code=code, text=" POST", position="end")

    assert answer == {"code": code, "edit": f"PRE MID{SEAM_TEXT_PLACEHOLDER}"}
    assert await _body(code) == "PRE MID POST"


async def test_body_add_after_an_anchor_splices_it_in_verbatim(call):
    code = await _research(call, body="XY")

    answer = await call("body_add", code=code, text="_", position="after", anchor="X")

    assert answer["edit"] == f"X{SEAM_TEXT_PLACEHOLDER}Y"
    assert await _body(code) == "X_Y"


@pytest.mark.parametrize(
    ("args", "refusal"),
    [
        ({"position": "before"}, "requires 'anchor'"),
        ({"position": "sideways"}, "position must be"),
        ({"position": "after", "anchor": "Q"}, "Anchor 'Q' not found in body"),
        ({"position": "after", "anchor": "X"}, "occurs 2 times — must be unique"),
        ({"position": "before", "anchor": ""}, "Anchor '' occurs 4 times — must be unique"),
    ],
)
async def test_a_refused_add_writes_nothing(call, args, refusal):
    code = await _research(call, body="XYX")

    with pytest.raises(ToolError, match=refusal):
        await call("body_add", code=code, text="_", **args)

    assert await _body(code) == "XYX"


@pytest.mark.parametrize(
    "code",
    [
        f"RESEARCH_QUERY@{MISSING}",
        f"RESEARCH_SOURCE@{MISSING}",
        f"RESEARCH_GROUP@{MISSING}",
        f"TASK_NOTE@{MISSING}",
        f"WEB_SEARCH@{MISSING}",
        MISSING,
    ],
)
async def test_the_editor_names_the_three_types_that_have_a_body(call, code):
    with pytest.raises(ToolError, match=r"not supported .* RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@"):
        await call("body_set", code=code, text="x")


@pytest.mark.parametrize("prefix", ["RESEARCH", "RESEARCH_AREA", "RESEARCH_NOTE"])
async def test_a_missing_entity_is_not_found(call, prefix):
    noun = {"RESEARCH": "Research", "RESEARCH_AREA": "Area", "RESEARCH_NOTE": "Note"}[prefix]

    with pytest.raises(ToolError, match=f"{noun} {prefix}@{MISSING} not found"):
        await call("body_set", code=f"{prefix}@{MISSING}", text="x")


async def test_an_entity_in_the_trash_is_not_found_and_keeps_its_body(call):
    """The editor's own refusal for a deleted row asks to restore it first — the person's move,
    not the agent's; the agent reads the server's one «not found»."""
    code = await _research(call, body="было")
    await call("delete", code=code)

    with pytest.raises(ToolError, match=f"Research {code} not found"):
        await call("body_add", code=code, text="!", position="end")

    assert await _body(code) == "было"
