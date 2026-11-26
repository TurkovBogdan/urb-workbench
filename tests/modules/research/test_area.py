"""Areas: made under a live research with a brief, listed in the order they were made, edited by
the fields passed."""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.errors import RESEARCH_NOT_FOUND, ResearchRuleError
from src.modules.research.models import ResearchArea

from tests.modules.research.conftest import MISSING

pytestmark = pytest.mark.db


async def _research() -> str:
    return (await research_crud.research_create(title="R")).code


async def test_an_area_keeps_its_brief_and_starts_without_a_body(db):
    area = await area_crud.area_create(
        research_code=await _research(), title="A", objective="obj", scope="sc", expectations="ex"
    )

    stored = await area_crud.area_get(area.code)
    assert (stored.objective, stored.scope, stored.expectations, stored.body) == ("obj", "sc", "ex", "")


async def test_an_area_of_a_missing_research_is_refused(db):
    with pytest.raises(ResearchRuleError) as caught:
        await area_crud.area_create(research_code=MISSING, title="A")

    assert caught.value.code == RESEARCH_NOT_FOUND


async def test_the_areas_come_oldest_first(db):
    research = await _research()
    first = await area_crud.area_create(research_code=research, title="A1")
    second = await area_crud.area_create(research_code=research, title="A2")
    async with write_scope() as s:
        row = await s.get(ResearchArea, first.code)
        row.created_at = utc_now() - timedelta(seconds=60)

    rows = await area_crud.area_list_by_research(research)

    assert [row.code for row in rows] == [first.code, second.code]


async def test_update_changes_the_fields_passed(db):
    area = await area_crud.area_create(research_code=await _research(), title="A", objective="o")

    updated = await area_crud.area_update(area.code, description="d2", body="# synth")

    assert (updated.title, updated.objective, updated.description, updated.body) == ("A", "o", "d2", "# synth")


async def test_a_missing_or_deleted_area_is_not_updated(db):
    area = await area_crud.area_create(research_code=await _research(), title="A")
    await area_crud.area_delete(area.code)

    assert await area_crud.area_update(MISSING, title="z") is None
    assert await area_crud.area_update(area.code, title="z") is None


async def test_the_bodies_for_the_deep_search_are_those_of_one_research(db):
    research = await _research()
    other = await _research()
    area = await area_crud.area_create(research_code=research, title="A")
    await area_crud.area_update(area.code, body="тело")
    await area_crud.area_create(research_code=other, title="B")

    assert await area_crud.area_bodies_by_research(research) == [(area.code, "тело")]


async def test_the_search_texts_hold_the_brief(db):
    research = await _research()
    await area_crud.area_create(research_code=research, title="Зона", objective="Тарифы Оренбурга")

    texts = await area_crud.area_search_texts()

    assert texts == [(research, "Зона\nТарифы Оренбурга")]
