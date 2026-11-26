"""research server: the order each list promises, where the times differ.

Every list tool promises its order in words: areas and notes in the order they were made,
researches «most recently updated first», groups «in the order the user arranged them». The order is no ornament: by
it the agent reads an area's plan and decides what is done. Time has one-second precision here and a
random code breaks the ties, so the rows are moved apart in time; inside one second the order of the
domain's lists is the codes', as it was in urb-research.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.research.models import Research, ResearchArea, ResearchNote

pytestmark = pytest.mark.db


async def _backdate(model, code: str, seconds: int) -> None:
    """Move a row's ``created_at`` / ``updated_at`` into the past — another second, with no wait."""
    async with write_scope() as s:
        row = await s.get(model, code.split("@", 1)[1])
        row.created_at = utc_now() - timedelta(seconds=seconds)
        row.updated_at = row.created_at


async def _research(call, title: str = "R") -> str:
    return (await call("research_create", title=title))["code"]


async def test_areas_list_puts_the_older_area_first(call):
    research = await _research(call)
    second = (await call("area_create", research_code=research, title="A2"))["code"]
    first = (await call("area_create", research_code=research, title="A1"))["code"]
    await _backdate(ResearchArea, first, seconds=60)

    rows = (await call("areas_list", research_code=research))["result"]

    assert [row["code"] for row in rows] == [first, second]


async def test_research_get_lists_areas_and_notes_in_the_order_they_were_made(call):
    """The areas are the plan of the research: an edit of the first one must not move it to the
    end, or the body gets assembled in a shuffled order."""
    research = await _research(call)
    edited = (await call("area_create", research_code=research, title="Тронутая"))["code"]
    untouched = (await call("area_create", research_code=research, title="Нетронутая"))["code"]
    first_note = (await call("note_create", research_code=research, kind="idea", title="N1"))["code"]
    second_note = (await call("note_create", research_code=research, kind="idea", title="N2"))["code"]
    for code, model, seconds in (
        (edited, ResearchArea, 120),
        (untouched, ResearchArea, 60),
        (first_note, ResearchNote, 120),
        (second_note, ResearchNote, 60),
    ):
        await _backdate(model, code, seconds=seconds)
    await call("area_update", area_code=edited, description="позже всех")
    await call("note_update", note_code=first_note, description="тоже позже")

    view = await call("research_get", research_code=research)

    assert [area["code"] for area in view["areas"]] == [edited, untouched]
    assert [row["code"] for row in view["notes"]] == [first_note, second_note]


async def test_research_list_puts_the_freshly_updated_research_first(call):
    older = await _research(call, title="Older")
    await _research(call, title="Newer")
    await _backdate(Research, older, seconds=60)

    assert [row["title"] for row in (await call("research_list"))["result"]] == ["Newer", "Older"]


async def test_research_list_moves_a_research_up_when_it_is_edited(call):
    """The list answers «where did I work last», and an edit is what changes that answer."""
    first = await _research(call, title="First")
    second = await _research(call, title="Second")
    for code in (first, second):
        await _backdate(Research, code, seconds=60)

    await call("research_update", research_code=first, description="тронули")

    assert [row["title"] for row in (await call("research_list"))["result"]] == ["First", "Second"]


async def test_notes_list_keeps_its_order_under_a_kind_filter(call):
    research = await _research(call)
    new_idea = (await call("note_create", research_code=research, kind="idea", title="I2"))["code"]
    await call("note_create", research_code=research, kind="question", title="Q")
    old_idea = (await call("note_create", research_code=research, kind="idea", title="I1"))["code"]
    await _backdate(ResearchNote, old_idea, seconds=60)

    rows = (await call("notes_list", research_code=research, kind="idea"))["result"]

    assert [row["code"] for row in rows] == [old_idea, new_idea]
