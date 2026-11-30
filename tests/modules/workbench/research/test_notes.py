"""research server: notes — the typed working memory of a research, under the word RESEARCH_NOTE@.

The kind is checked before anything is read or written, and an unknown one is refused naming the
six; a note of this server is not a task note, and a TASK_NOTE@ is refused as a foreign type.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.research.crud import note as note_crud

from tests.modules.workbench.research.conftest import MISSING

pytestmark = pytest.mark.db

_UNKNOWN_NOTE = f"RESEARCH_NOTE@{MISSING}"


async def _research(call) -> str:
    return (await call("research_create", title="R"))["code"]


async def _note(call, research: str, **fields) -> str:
    return (await call("note_create", research_code=research, **{"kind": "idea", "title": "N", **fields}))[
        "code"
    ]


async def test_note_create_returns_only_the_code(call):
    created = await call("note_create", research_code=await _research(call), kind="idea", title="N")

    assert list(created) == ["code"]
    assert created["code"].startswith("RESEARCH_NOTE@")


async def test_an_unknown_kind_is_refused_before_anything_is_written(call):
    research = await _research(call)

    with pytest.raises(ToolError, match="Unknown note kind 'bogus'. Allowed: 'result', 'idea'"):
        await call("note_create", research_code=research, kind="bogus", title="N")

    assert await note_crud.note_list_by_research(research.removeprefix("RESEARCH@"), include_deleted=True) == []


async def test_notes_list_filters_by_kind_and_refuses_an_unknown_one(call):
    research = await _research(call)
    await _note(call, research, kind="idea", title="I")
    await _note(call, research, kind="question", title="Q")

    every = (await call("notes_list", research_code=research))["result"]
    ideas = (await call("notes_list", research_code=research, kind="idea"))["result"]

    assert len(every) == 2
    assert all(set(row) == {"code", "kind", "title", "description"} for row in every)
    assert [row["title"] for row in ideas] == ["I"]
    with pytest.raises(ToolError, match="Unknown note kind"):
        await call("notes_list", research_code=research, kind="bogus")


async def test_note_get_is_whole_and_hides_the_way_up(call):
    note = await _note(call, await _research(call), kind="memory", body="# note body")

    view = await call("note_get", note_code=note)

    assert list(view) == ["code", "kind", "title", "description", "body", "updated_at"]
    assert (view["kind"], view["body"]) == ("memory", "# note body")


async def test_note_update_changes_the_kind_and_answers_with_the_scan(call):
    note = await _note(call, await _research(call))

    scan = await call("note_update", note_code=note, kind="result", title="N2")

    assert scan == {"code": note, "kind": "result", "title": "N2", "description": ""}


async def test_note_update_refuses_an_unknown_kind_and_keeps_the_note(call):
    note = await _note(call, await _research(call))

    with pytest.raises(ToolError, match="Unknown note kind"):
        await call("note_update", note_code=note, kind="bogus", title="другое")

    assert (await call("note_get", note_code=note))["title"] == "N"


@pytest.mark.parametrize(("tool", "args"), [("note_get", {}), ("note_update", {"title": "z"})])
async def test_a_missing_note_is_not_found(call, tool, args):
    with pytest.raises(ToolError, match=f"Note {_UNKNOWN_NOTE} not found"):
        await call(tool, note_code=_UNKNOWN_NOTE, **args)


async def test_a_task_note_s_word_is_a_foreign_type(call):
    """TASK_NOTE@ is a task note of this app: a research tool refuses it naming both words,
    instead of looking a research note up by its hash."""
    note = await _note(call, await _research(call))

    with pytest.raises(ToolError, match="names TASK_NOTE@, while this argument takes RESEARCH_NOTE@"):
        await call("note_get", note_code=note.replace("RESEARCH_NOTE@", "TASK_NOTE@"))


async def test_an_overlong_note_field_is_refused_and_nothing_is_written(call):
    research = await _research(call)
    note = await _note(call, research, title="Было", description="d")

    with pytest.raises(ToolError, match="Note title is 97 characters long, the limit is 96 — shorten it by 1"):
        await _note(call, research, title="я" * 97)
    with pytest.raises(ToolError, match="Note description is 513 characters long, the limit is 512"):
        await call("note_update", note_code=note, title="Стало", description="ю" * 513)

    assert [row["code"] for row in (await call("notes_list", research_code=research))["result"]] == [note]
    view = await call("note_get", note_code=note)
    assert (view["title"], view["description"]) == ("Было", "d")


async def test_a_control_character_in_a_note_is_refused_and_nothing_is_written(call):
    research = await _research(call)
    note = await _note(call, research, body="тело")

    with pytest.raises(ToolError, match=r"Note title holds a control character \(U\+000A\)"):
        await _note(call, research, title="Строка один\nСтрока два")
    with pytest.raises(ToolError, match=r"Note body holds a control character \(U\+0000\)"):
        await call("note_update", note_code=note, body="тело\x00")

    assert len((await call("notes_list", research_code=research))["result"]) == 1
    assert (await call("note_get", note_code=note))["body"] == "тело"
