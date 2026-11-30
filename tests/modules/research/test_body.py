"""The body editor over the database: the prefix picks the table, the row must be live, and a
refused edit writes nothing."""

from __future__ import annotations

import pytest

from src.modules.research.crud import area as area_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.errors import AREA_DELETED, RESEARCH_NOT_FOUND, ResearchRuleError
from src.modules.research.services import body

from tests.modules.research.conftest import MISSING

pytestmark = pytest.mark.db


async def test_each_kind_with_a_body_is_edited_through_its_code(db):
    research = await research_crud.research_create(title="R", body="alpha beta")
    area = await area_crud.area_create(research_code=research.code, title="A")
    note = await note_crud.note_create(research_code=research.code, kind="idea", title="N", body="# A\nx")

    row, seams = await body.apply_edit(
        f"RESEARCH@{research.code}", lambda text: body.op_replace(text, find="beta", text="gamma")
    )
    assert (row.body, seams) == ("alpha gamma", [f"alpha {body.SEAM_TEXT_PLACEHOLDER}"])

    row, _ = await body.apply_edit(
        f"research_area@{area.code.lower()}", lambda text: body.op_append(text, text="tail", position="end")
    )
    assert (await area_crud.area_get(area.code)).body == "tail"

    row, cut = await body.apply_edit(
        f"RESEARCH_NOTE@{note.code}", lambda text: body.op_set_section(text, heading="# A", text="# B\ny")
    )
    assert (row.body, cut.removed) == ("# B\ny", "# A\nx")


@pytest.mark.parametrize(
    "code", ["RESEARCH_QUERY@0000000000", "RESEARCH_SOURCE@0000000000", "TASK_NOTE@0000000000", MISSING]
)
async def test_a_code_without_a_body_is_refused_naming_the_three_that_have_one(db, code):
    with pytest.raises(ValueError, match="RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@"):
        await body.apply(code, lambda text: "x")


async def test_a_retired_word_finds_no_owner_even_over_a_live_body(db):
    """``AREA@`` and ``RESEARCHNOTE@`` named an area and a note before the words took ``RESEARCH_``:
    the editor no longer reads them, so the body behind the hash stays as it was."""
    research = await research_crud.research_create(title="R")
    area = await area_crud.area_create(research_code=research.code, title="A")
    note = await note_crud.note_create(research_code=research.code, kind="idea", title="N")
    await area_crud.area_update(area.code, body="было")
    await note_crud.note_update(note.code, body="было")

    for code in (f"AREA@{area.code}", f"RESEARCHNOTE@{note.code}"):
        with pytest.raises(ValueError, match="RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@"):
            await body.apply(code, lambda text: "стало")

    assert (await area_crud.area_get(area.code)).body == "было"
    assert (await note_crud.note_get(note.code)).body == "было"


async def test_a_missing_entity_is_refused_by_its_code(db):
    with pytest.raises(ResearchRuleError) as caught:
        await body.apply(f"RESEARCH@{MISSING}", lambda text: "x")

    assert caught.value.code == RESEARCH_NOT_FOUND


async def test_a_deleted_entity_is_not_edited(db):
    research = await research_crud.research_create(title="R")
    area = await area_crud.area_create(research_code=research.code, title="A")
    await area_crud.area_update(area.code, body="было")
    await area_crud.area_delete(area.code)

    with pytest.raises(ResearchRuleError) as caught:
        await body.apply(f"RESEARCH_AREA@{area.code}", lambda text: "стало")

    assert caught.value.code == AREA_DELETED
    assert (await area_crud.area_get(area.code, include_deleted=True)).body == "было"


async def test_a_failed_transform_writes_nothing(db):
    research = await research_crud.research_create(title="R", body="a a")

    with pytest.raises(ValueError, match="occurs 2 times"):
        await body.apply_edit(f"RESEARCH@{research.code}", lambda text: body.op_replace(text, find="a", text="b"))

    assert (await research_crud.research_get(research.code)).body == "a a"
