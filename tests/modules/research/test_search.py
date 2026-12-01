"""The search over written text: by layers across the registry, by groups, deep inside a research.

The match is made in Python, so Cyrillic folds its case the same on both providers; the tests use
it on purpose — a Latin-only query would pass a search that never folds.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, literal, select

from src.core.database import session_scope
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.services.search import search_bodies, search_groups, search_researches

from tests.modules.research.conftest import page_done, tree

pytestmark = pytest.mark.db


async def _with_body(title: str, body: str, *, group_code: str | None = None) -> str:
    research = await research_crud.research_create(title=title, group_code=group_code)
    await research_crud.research_update(research.code, body=body)
    return research.code


async def _with_area_body(title: str, body: str, *, group_code: str | None = None) -> str:
    research = await research_crud.research_create(title=title, group_code=group_code)
    area = await area_crud.area_create(research_code=research.code, title="Зона")
    await area_crud.area_update(area.code, body=body)
    return research.code


async def _with_note_body(title: str, body: str, *, group_code: str | None = None) -> str:
    research = await research_crud.research_create(title=title, group_code=group_code)
    note = await note_crud.note_create(research_code=research.code, kind="result", title="Вывод")
    await note_crud.note_update(note.code, body=body)
    return research.code


async def _with_material(title: str, material: str, url: str) -> str:
    research = await research_crud.research_create(title=title)
    area = await area_crud.area_create(research_code=research.code, title="Зона")
    search = await source_query_crud.source_query_create(area_code=area.code, search_code="S000000004", query="q")
    page = await page_done(url, material)
    await source_document_crud.source_document_create(query_code=search.code, page_code=page.code)
    return research.code


async def test_the_title_and_the_description_are_the_base_layer(db):
    by_title = await research_crud.research_create(title="Оренбург и взносы")
    by_description = await research_crud.research_create(title="R", description="Про Оренбург")
    await _with_body("R3", "Синтез про Оренбург")

    found = await search_researches("оренбург", in_body=False, in_areas_and_notes=False)

    assert set(found) == {by_title.code, by_description.code}


async def test_the_body_areas_and_notes_are_layers_of_their_own(db):
    by_body = await _with_body("R1", "Синтез про Оренбург")
    by_area = await _with_area_body("R2", "Тело зоны про Оренбург")
    by_note = await _with_note_body("R3", "Заметка про Оренбург")

    assert set(await search_researches("оренбург")) == {by_body, by_area, by_note}
    assert set(await search_researches("оренбург", in_body=False)) == {by_area, by_note}
    assert await search_researches("оренбург", in_areas_and_notes=False) == [by_body]


async def test_the_case_of_cyrillic_folds(db):
    code = await _with_body("R", "Синтез про Оренбург")

    assert await search_researches("ОрЕнБуРг") == [code]


async def test_an_upper_case_query_finds_lower_case_cyrillic_in_every_layer(db):
    """«ПАРКИ» finds «парки» wherever it is written — the label, the body, an area's body and brief,
    a note, a source's material."""
    by_title = (await research_crud.research_create(title="парки")).code
    by_description = (await research_crud.research_create(title="R", description="городские парки")).code
    by_body = await _with_body("R", "про парки и скверы")
    by_area = await _with_area_body("R", "парки")
    briefed = (await research_crud.research_create(title="R")).code
    await area_crud.area_create(research_code=briefed, title="Зона", scope="только парки")
    by_note = await _with_note_body("R", "парки")
    by_material = await _with_material("R", "материал про парки", "https://example.test/parks")
    await _with_material("Скверы", "материал про скверы", "https://example.test/squares")

    found = await search_researches("ПАРКИ", in_sources=True)

    assert set(found) == {by_title, by_description, by_body, by_area, briefed, by_note, by_material}


async def test_an_upper_case_query_finds_lower_case_cyrillic_by_groups_and_deep_inside(db):
    shelf = await group_crud.group_create(title="парки")
    holder = await group_crud.group_create(title="Полка")
    await group_crud.group_create(title="Мимо")
    await _with_note_body("R", "заметка про парки", group_code=holder.code)
    branch = await tree()
    await area_crud.area_update(branch["area"], body="парки")

    matches = await search_groups("ПАРКИ")

    assert (set(matches.codes), matches.ungrouped) == ({shelf.code, holder.code}, True)
    assert (await search_bodies(branch["research"], "ПАРКИ")).areas == [branch["area"]]


async def test_sqlite_folds_no_cyrillic_case_which_is_why_the_match_is_made_in_python(db):
    """The control behind the two tests above: matched in SQL on this provider, «ПАРКИ» would find
    nothing."""
    async with session_scope() as s:
        assert await s.scalar(select(func.lower(literal("ПАРКИ")))) == "ПАРКИ"
        assert not await s.scalar(select(literal("парки").like("%ПАРКИ%")))


async def test_the_deep_search_starts_at_two_letters_counted_without_the_spaces(db):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="Ёж")

    assert (await search_bodies(branch["research"], "ЁЖ")).areas == [branch["area"]]
    assert (await search_bodies(branch["research"], "  ё  ")).areas == []


async def test_what_a_live_research_holds_in_the_trash_does_not_make_it_match(db):
    by_note = await tree("По заметке", url="https://example.test/note")
    await note_crud.note_update(by_note["note"], body="Заметка про Оренбург")
    by_material = await tree("По материалу", url="https://example.test/material")
    rich = await page_done("https://example.test/rich", "Материал про Оренбург")
    await source_document_crud.source_document_create(query_code=by_material["query"], page_code=rich.code)
    assert set(await search_researches("оренбург", in_sources=True)) == {by_note["research"], by_material["research"]}

    await note_crud.note_delete(by_note["note"])
    await source_query_crud.source_query_delete(by_material["query"])

    assert await search_researches("оренбург", in_sources=True) == []
    assert await search_researches("оренбург", in_sources=True, include_deleted=True) == []


async def test_the_material_of_a_trashed_research_is_searched_only_with_the_trash(db):
    code = await _with_material("R", "Материал про Оренбург", "https://example.test/gone")
    await research_crud.research_delete(code)

    assert await search_researches("оренбург", in_sources=True) == []
    assert await search_researches("оренбург", in_sources=True, include_deleted=True) == [code]


async def test_a_trashed_research_makes_neither_its_group_nor_the_ungrouped_match(db):
    """A research keeps its group in the trash: the group must not be matched by what lies there."""
    group = await group_crud.group_create(title="Полка")
    filed = await _with_body("R1", "Синтез про Оренбург", group_code=group.code)
    loose = await _with_body("R2", "Синтез про Оренбург")
    before = await search_groups("оренбург")
    assert (before.codes, before.ungrouped) == ([group.code], True)

    await research_crud.research_delete(filed)
    await research_crud.research_delete(loose)

    after = await search_groups("оренбург")
    assert (after.codes, after.ungrouped) == ([], False)
    assert (await research_crud.research_get(filed, include_deleted=True)).group_code == group.code


async def test_the_material_of_the_sources_is_searched_only_when_asked_and_once(db):
    code = await _with_material("R", "Материал про Оренбург", "https://example.test/one")
    area = (await area_crud.area_list_by_research(code))[0]
    search = (await source_query_crud.source_query_list_by_area(area.code))[0]
    twin = await page_done("https://example.test/two", "Ещё про Оренбург")
    await source_document_crud.source_document_create(query_code=search.code, page_code=twin.code)

    assert await search_researches("оренбург") == []
    assert await search_researches("оренбург", in_sources=True) == [code]


async def test_a_deleted_research_is_searched_only_with_the_trash_and_then_whole(db):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="Синтез про Оренбург")
    await research_crud.research_delete(branch["research"])

    assert await search_researches("оренбург") == []
    assert await search_researches("оренбург", include_deleted=True) == [branch["research"]]


async def test_a_trashed_area_does_not_make_a_live_research_match(db):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="Синтез про Оренбург")
    await area_crud.area_delete(branch["area"])

    assert await search_researches("оренбург", include_deleted=True) == []


async def test_a_group_matches_by_its_own_text_or_by_a_research_it_holds(db):
    by_text = await group_crud.group_create(title="Экология", description="Про Оренбург")
    by_research = await group_crud.group_create(title="Полка")
    await _with_area_body("R", "Зона про Оренбург", group_code=by_research.code)
    await group_crud.group_create(title="Мимо")

    matches = await search_groups("оренбург")

    assert set(matches.codes) == {by_text.code, by_research.code} and matches.ungrouped is False
    assert (await search_groups("оренбург", in_researches=False)).codes == [by_text.code]


async def test_the_ungrouped_match_rides_as_a_flag(db):
    await group_crud.group_create(title="Полка")
    await _with_note_body("R", "Заметка про Оренбург")

    matches = await search_groups("ОРЕНБУРГ")

    assert (matches.codes, matches.ungrouped) == ([], True)
    assert (await search_groups("оренбург", in_researches=False)).ungrouped is False


async def test_the_group_search_does_not_read_the_material(db):
    group = await group_crud.group_create(title="Полка")
    code = await _with_material("R", "Материал про Оренбург", "https://example.test/m")
    await research_crud.research_update(code, group_code=group.code)

    matches = await search_groups("оренбург")

    assert (matches.codes, matches.ungrouped) == ([], False)


async def test_an_empty_group_query_narrows_nothing(db):
    first = await group_crud.group_create(title="Первая")
    second = await group_crud.group_create(title="Вторая")

    matches = await search_groups("   ")

    assert set(matches.codes) == {first.code, second.code} and matches.ungrouped is True


async def test_the_deep_search_finds_bodies_of_every_kind_inside_one_research(db):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="Синтез про Оренбург")
    note = await note_crud.note_create(research_code=branch["research"], kind="idea", title="N")
    await note_crud.note_update(note.code, body="ОРЕНБУРГ")
    await _with_area_body("Чужое", "Тоже про Оренбург")
    material = await page_done("https://example.test/deep", "Материал: оренбург")
    deep = await source_document_crud.source_document_create(query_code=branch["query"], page_code=material.code)

    matches = await search_bodies(branch["research"], "оренбург")

    assert (matches.areas, matches.notes, matches.sources) == ([branch["area"]], [note.code], [deep.code])


async def test_the_deep_search_ignores_a_too_short_query(db):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="о")

    matches = await search_bodies(branch["research"], "о")

    assert (matches.areas, matches.notes, matches.sources) == ([], [], [])


async def test_the_deep_search_of_a_live_research_skips_what_it_holds_in_the_trash(db):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="Синтез про Оренбург")
    await note_crud.note_update(branch["note"], body="Заметка про Оренбург")
    rich = await page_done("https://example.test/deep", "Материал про Оренбург")
    deep = await source_document_crud.source_document_create(query_code=branch["query"], page_code=rich.code)
    found = await search_bodies(branch["research"], "оренбург")
    assert (found.areas, found.notes, found.sources) == ([branch["area"]], [branch["note"]], [deep.code])

    await area_crud.area_delete(branch["area"])
    await note_crud.note_delete(branch["note"])

    matches = await search_bodies(branch["research"], "оренбург")
    assert (matches.areas, matches.notes, matches.sources) == ([], [], [])


async def test_the_deep_search_of_a_deleted_research_reads_its_children_whole(db):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="Синтез про Оренбург")
    await research_crud.research_delete(branch["research"])

    assert (await search_bodies(branch["research"], "оренбург")).areas == []
    assert (await search_bodies(branch["research"], "оренбург", include_deleted=True)).areas == [branch["area"]]
