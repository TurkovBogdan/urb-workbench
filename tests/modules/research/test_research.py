"""Researches: create and update with their group, the lists, the counters a row shows."""

from __future__ import annotations

from datetime import datetime

import pytest

from src.core.database import write_scope
from src.modules.research.constants import CODE_ATTEMPTS, DOC_FILTERED, DOC_KEPT
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import common as common_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.errors import GROUP_DELETED, GROUP_NOT_FOUND, ResearchRuleError
from src.modules.research.models import Research

from tests.modules.research.conftest import MISSING, page_done, tree

pytestmark = pytest.mark.db


async def _dated(code: str, *, created_at: datetime, updated_at: datetime) -> None:
    """Dates written directly: the columns hold seconds, and rows made one after another share one —
    the order would be decided by the random code instead."""
    async with write_scope() as s:
        row = await s.get(Research, code)
        row.created_at = created_at
        row.updated_at = updated_at


async def test_create_without_a_group_and_with_one(db):
    group = await group_crud.group_create(title="Полка")

    loose = await research_crud.research_create(title="Сам по себе", group_code="")
    filed = await research_crud.research_create(title="На полке", group_code=group.code)

    assert loose.group_code is None and (loose.description, loose.body) == ("", "")
    assert filed.group_code == group.code


async def test_a_fresh_code_skips_the_one_a_research_in_the_trash_holds(db, monkeypatch):
    """A code written into a body names one row for good: the trash keeps its codes taken."""
    gone = await research_crud.research_create(title="В корзине")
    await research_crud.research_delete(gone.code)
    draws = iter([gone.code, "ABCDEF0123"])
    monkeypatch.setattr(common_crud, "new_code", lambda: next(draws))

    fresh = await research_crud.research_create(title="Новое")

    assert fresh.code == "ABCDEF0123"
    assert (await research_crud.research_get(gone.code, include_deleted=True)).title == "В корзине"


async def test_a_generator_that_only_repeats_fails_loudly_and_writes_nothing(db, monkeypatch):
    taken = await research_crud.research_create(title="Занято")
    monkeypatch.setattr(common_crud, "new_code", lambda: taken.code)

    with pytest.raises(RuntimeError, match=f"No free research_index code after {CODE_ATTEMPTS} draws"):
        await research_crud.research_create(title="Лишнее")

    assert [row.title for row, _ in await research_crud.research_list_paged(include_deleted=True)] == ["Занято"]


@pytest.mark.parametrize("state", ["missing", "deleted"])
async def test_a_research_is_filed_only_into_a_live_group(db, state):
    group = await group_crud.group_create(title="Полка")
    if state == "deleted":
        await group_crud.group_delete(group.code)
    target = MISSING if state == "missing" else group.code

    with pytest.raises(ResearchRuleError) as caught:
        await research_crud.research_create(title="R", group_code=target)

    assert caught.value.code == (GROUP_NOT_FOUND if state == "missing" else GROUP_DELETED)
    assert await research_crud.research_count(include_deleted=True) == 0


async def test_a_refused_regroup_writes_nothing_else_either(db):
    """The group is checked before any field is set: a refused call leaves the title as it was."""
    research = await research_crud.research_create(title="Было")

    with pytest.raises(ResearchRuleError):
        await research_crud.research_update(research.code, title="Стало", group_code=MISSING)

    assert (await research_crud.research_get(research.code)).title == "Было"


async def test_update_changes_the_fields_passed_and_an_empty_group_ungroups(db):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="T", description="d", group_code=group.code)

    kept = await research_crud.research_update(research.code, title="T2")
    assert (kept.title, kept.description, kept.group_code) == ("T2", "d", group.code)

    ungrouped = await research_crud.research_update(research.code, group_code="")
    assert ungrouped.group_code is None


async def test_a_deleted_research_is_not_updated(db):
    research = await research_crud.research_create(title="T")
    await research_crud.research_delete(research.code)

    assert await research_crud.research_update(research.code, title="X") is None
    assert (await research_crud.research_get(research.code, include_deleted=True)).title == "T"


async def test_the_list_filters_by_group_and_by_the_ungrouped(db):
    group = await group_crud.group_create(title="Полка")
    filed = await research_crud.research_create(title="На полке", group_code=group.code)
    loose = await research_crud.research_create(title="Без полки")

    by_group = await research_crud.research_list_paged(group_code=group.code)
    ungrouped = await research_crud.research_list_paged(group_code="")

    assert [row.code for row, _ in by_group] == [filed.code]
    assert [row.code for row, _ in ungrouped] == [loose.code]
    assert await research_crud.research_count() == 2


async def test_the_trash_is_listed_only_when_asked(db):
    live = await research_crud.research_create(title="Живое")
    gone = await research_crud.research_create(title="В корзине")
    await research_crud.research_delete(gone.code)

    assert [row.code for row, _ in await research_crud.research_list_paged()] == [live.code]
    assert {row.code for row, _ in await research_crud.research_list_paged(include_deleted=True)} == {
        live.code,
        gone.code,
    }
    assert await research_crud.research_count(include_deleted=True) == 2
    assert [row.code for row, _ in await research_crud.research_list_with_group()] == [live.code]


async def test_the_list_sorts_by_the_dates_independently(db):
    old = await research_crud.research_create(title="Старое")
    new = await research_crud.research_create(title="Новое")
    await _dated(old.code, created_at=datetime(2026, 1, 1), updated_at=datetime(2026, 8, 1))
    await _dated(new.code, created_at=datetime(2026, 6, 1), updated_at=datetime(2026, 2, 1))

    by_created = await research_crud.research_list_paged(sort_by="created_at", sort_dir="desc")
    by_updated = await research_crud.research_list_paged(sort_by="updated_at", sort_dir="desc")

    assert [row.title for row, _ in by_created] == ["Новое", "Старое"]
    assert [row.title for row, _ in by_updated] == ["Старое", "Новое"]


async def test_an_unknown_sort_key_falls_back_to_the_default(db):
    first = await research_crud.research_create(title="Первое")
    second = await research_crud.research_create(title="Второе")
    await _dated(first.code, created_at=datetime(2026, 1, 1), updated_at=datetime(2026, 1, 1))
    await _dated(second.code, created_at=datetime(2026, 2, 1), updated_at=datetime(2026, 2, 1))

    rows = await research_crud.research_list_paged(sort_by="title; DROP TABLE", sort_dir="desc")

    assert [row.title for row, _ in rows] == ["Второе", "Первое"]


async def _with_reviewed_sources(title: str, *, kept: int, filtered: int) -> str:
    research = await research_crud.research_create(title=title)
    area = await area_crud.area_create(research_code=research.code, title="A")
    search = await source_query_crud.source_query_create(area_code=area.code, search_code="S000000001", query="q")
    for index in range(kept + filtered):
        page = await page_done(f"https://example.test/{title}/{index}")
        source = await source_document_crud.source_document_create(query_code=search.code, page_code=page.code)
        status = DOC_KEPT if index < kept else DOC_FILTERED
        await source_document_crud.source_document_review(source.code, status=status, relevance=5)
    return research.code


async def test_sorting_by_a_count_counts_what_the_research_page_shows(db):
    await _with_reviewed_sources("Отсеивает", kept=1, filtered=3)
    await _with_reviewed_sources("Принимает", kept=2, filtered=0)

    by_kept = await research_crud.research_list_paged(sort_by="document_kept", sort_dir="desc")
    by_filtered = await research_crud.research_list_paged(sort_by="document_filtered", sort_dir="desc")
    by_all = await research_crud.research_list_paged(sort_by="document_count", sort_dir="desc")

    assert [row.title for row, _ in by_kept] == ["Принимает", "Отсеивает"]
    assert [row.title for row, _ in by_filtered] == ["Отсеивает", "Принимает"]
    assert [row.title for row, _ in by_all] == ["Отсеивает", "Принимает"]


async def test_a_trashed_child_leaves_the_counters_of_a_live_research(db):
    branch = await tree()
    research = branch["research"]
    await area_crud.area_delete(branch["area"])

    assert await area_crud.area_count_by_research_codes([research]) == {}
    assert await source_query_crud.source_query_count_by_research_codes([research]) == {}
    assert await source_document_crud.source_document_status_counts_by_research_codes([research]) == {}


async def test_a_trashed_research_counts_its_children_whole(db):
    branch = await tree()
    research = branch["research"]
    await research_crud.research_delete(research)

    assert await area_crud.area_count_by_research_codes([research]) == {research: 1}
    assert await source_query_crud.source_query_count_by_research_codes([research]) == {research: 1}
    assert await source_document_crud.source_document_status_counts_by_research_codes([research]) == {
        research: {"pending": 1}
    }
