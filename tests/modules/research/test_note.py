"""Notes: a kind that is checked before the row, a list by kind, edits by the fields passed."""

from __future__ import annotations

import pytest

from src.modules.research.constants import NOTE_KINDS
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.errors import RESEARCH_NOT_FOUND, ResearchRuleError

from tests.modules.research.conftest import MISSING

pytestmark = pytest.mark.db


async def _research() -> str:
    return (await research_crud.research_create(title="R")).code


@pytest.mark.parametrize("kind", NOTE_KINDS)
async def test_every_kind_makes_a_note(db, kind):
    note = await note_crud.note_create(research_code=await _research(), kind=kind, title="N", body="# b")

    stored = await note_crud.note_get(note.code)
    assert (stored.kind, stored.body) == (kind, "# b")


async def test_an_unknown_kind_is_refused_by_name_and_writes_nothing(db):
    research = await _research()

    with pytest.raises(ValueError, match="Unknown note kind 'bogus'. Allowed: 'result'"):
        await note_crud.note_create(research_code=research, kind="bogus", title="N")

    assert await note_crud.note_list_by_research(research, include_deleted=True) == []


async def test_a_note_of_a_missing_research_is_refused(db):
    with pytest.raises(ResearchRuleError) as caught:
        await note_crud.note_create(research_code=MISSING, kind="idea", title="N")

    assert caught.value.code == RESEARCH_NOT_FOUND


async def test_the_list_filters_by_kind(db):
    research = await _research()
    idea = await note_crud.note_create(research_code=research, kind="idea", title="I")
    await note_crud.note_create(research_code=research, kind="question", title="Q")

    assert [row.code for row in await note_crud.note_list_by_research(research, kind="idea")] == [idea.code]
    assert len(await note_crud.note_list_by_research(research)) == 2
    with pytest.raises(ValueError, match="Unknown note kind"):
        await note_crud.note_list_by_research(research, kind="bogus")


async def test_update_changes_the_kind_and_refuses_an_unknown_one(db):
    note = await note_crud.note_create(research_code=await _research(), kind="idea", title="N")

    updated = await note_crud.note_update(note.code, kind="result", title="N2")
    assert (updated.kind, updated.title) == ("result", "N2")

    with pytest.raises(ValueError, match="Unknown note kind"):
        await note_crud.note_update(note.code, kind="bogus", title="lost")
    assert (await note_crud.note_get(note.code)).title == "N2"


async def test_a_missing_or_deleted_note_is_not_updated(db):
    note = await note_crud.note_create(research_code=await _research(), kind="idea", title="N")
    await note_crud.note_delete(note.code)

    assert await note_crud.note_update(MISSING, title="z") is None
    assert await note_crud.note_update(note.code, title="z") is None
