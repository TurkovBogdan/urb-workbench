"""The trash: a soft delete takes the branch under its root with one mark, a restore brings back
what carries that mark, a restore under a deleted parent is refused, a purge removes the rows.

Asserted by the state after the operation, on every table of the branch: a refusal that wrote half
of its work would read as «nothing happened».
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from src.core.utils.date import utc_now
from src.modules.content_search.crud import page as page_crud
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.crud import tree as tree_crud
from src.modules.research.errors import (
    AREA_DELETED,
    QUERY_DELETED,
    RESEARCH_DELETED,
    ResearchRuleError,
)

from tests.modules.research.conftest import tree

pytestmark = pytest.mark.db


async def _marks(branch: dict) -> dict[str, object]:
    """``deleted_at`` of every row of a tree, read past the trash."""
    source = await source_document_crud.source_document_get(branch["document"], include_deleted=True)
    return {
        "research": (await research_crud.research_get(branch["research"], include_deleted=True)).deleted_at,
        "area": (await area_crud.area_get(branch["area"], include_deleted=True)).deleted_at,
        "query": (await source_query_crud.source_query_get(branch["query"], include_deleted=True)).deleted_at,
        "document": source[0].deleted_at,
        "note": (await note_crud.note_get(branch["note"], include_deleted=True)).deleted_at,
    }


async def test_a_deleted_research_takes_its_whole_tree_under_one_mark(db):
    branch = await tree()

    assert await research_crud.research_delete(branch["research"]) is True

    marks = await _marks(branch)
    assert marks["research"] is not None
    assert set(marks.values()) == {marks["research"]}


async def test_a_deleted_research_stays_out_of_the_way_of_its_neighbour(db):
    branch = await tree()
    neighbour = await tree("Соседнее", url="https://example.test/b")

    await research_crud.research_delete(branch["research"])

    assert set((await _marks(neighbour)).values()) == {None}


async def test_a_restored_research_brings_back_what_left_with_it(db):
    branch = await tree()
    await research_crud.research_delete(branch["research"])

    assert await research_crud.research_restore(branch["research"]) is True

    assert set((await _marks(branch)).values()) == {None}


async def test_a_child_deleted_before_its_research_stays_in_the_trash(db):
    branch = await tree()
    await area_crud.area_delete(branch["area"])
    area_mark = (await _marks(branch))["area"]
    await research_crud.research_delete(branch["research"])

    await research_crud.research_restore(branch["research"])

    marks = await _marks(branch)
    assert (marks["research"], marks["note"]) == (None, None)
    assert marks["area"] == marks["query"] == marks["document"] == area_mark


async def test_two_deletions_within_one_second_keep_two_marks(db, monkeypatch):
    """The mark has one-second precision: the research's own mark is moved past the area's, or its
    restore would bring back what the person had removed a moment before."""
    branch = await tree()
    frozen = utc_now()
    monkeypatch.setattr(tree_crud, "utc_now", lambda: frozen)

    await area_crud.area_delete(branch["area"])
    await research_crud.research_delete(branch["research"])
    marks = await _marks(branch)
    await research_crud.research_restore(branch["research"])

    assert marks["area"] == frozen and marks["research"] == frozen + timedelta(seconds=1)
    assert (await _marks(branch))["area"] == frozen


async def test_three_deletions_within_one_second_keep_three_marks_and_three_restores(db, monkeypatch):
    """A search, then its area, then the research, all inside one second: each deletion moves its
    mark past the marks its branch holds already, so each restore takes back its own rows only."""
    branch = await tree()
    frozen = utc_now()
    monkeypatch.setattr(tree_crud, "utc_now", lambda: frozen)

    await source_query_crud.source_query_delete(branch["query"])
    await area_crud.area_delete(branch["area"])
    await research_crud.research_delete(branch["research"])

    assert await _marks(branch) == {
        "query": frozen,
        "document": frozen,
        "area": frozen + timedelta(seconds=1),
        "research": frozen + timedelta(seconds=2),
        "note": frozen + timedelta(seconds=2),
    }
    await research_crud.research_restore(branch["research"])
    assert await _marks(branch) == {
        "query": frozen,
        "document": frozen,
        "area": frozen + timedelta(seconds=1),
        "research": None,
        "note": None,
    }
    await area_crud.area_restore(branch["area"])
    assert await _marks(branch) == {
        "query": frozen,
        "document": frozen,
        "area": None,
        "research": None,
        "note": None,
    }
    await source_query_crud.source_query_restore(branch["query"])
    assert set((await _marks(branch)).values()) == {None}


async def test_a_note_deleted_within_the_second_of_its_research_stays_in_the_trash(db, monkeypatch):
    branch = await tree()
    frozen = utc_now()
    monkeypatch.setattr(tree_crud, "utc_now", lambda: frozen)

    await note_crud.note_delete(branch["note"])
    await research_crud.research_delete(branch["research"])
    await research_crud.research_restore(branch["research"])

    marks = await _marks(branch)
    assert marks["note"] == frozen
    assert [marks[key] for key in ("research", "area", "query", "document")] == [None] * 4


async def test_a_group_s_trash_leaves_behind_what_left_within_the_same_second(db, monkeypatch):
    """The researches a group takes to the trash get a mark of their own — not the one their area
    got a moment before — so restoring one does not bring the area back."""
    group = await group_crud.group_create(title="Полка")
    branch = await tree(group_code=group.code)
    frozen = utc_now()
    monkeypatch.setattr(tree_crud, "utc_now", lambda: frozen)

    await area_crud.area_delete(branch["area"])
    await group_crud.group_delete(group.code, researches="delete")
    await research_crud.research_restore(branch["research"])

    marks = await _marks(branch)
    assert (marks["research"], marks["note"]) == (None, None)
    assert marks["area"] == marks["query"] == marks["document"] == frozen


async def test_researches_trashed_with_their_group_come_back_one_at_a_time(db):
    group = await group_crud.group_create(title="Полка")
    first = await tree("Первое", url="https://example.test/first", group_code=group.code)
    second = await tree("Второе", url="https://example.test/second", group_code=group.code)
    await group_crud.group_delete(group.code, researches="delete")

    assert await research_crud.research_restore(first["research"]) is True

    assert set((await _marks(first)).values()) == {None}
    assert None not in set((await _marks(second)).values())


async def test_a_child_purged_inside_the_trash_is_gone_and_the_rest_comes_back(db):
    branch = await tree()
    await research_crud.research_delete(branch["research"])

    assert await area_crud.area_delete(branch["area"], hard=True) is True
    assert await research_crud.research_restore(branch["research"]) is True

    assert await area_crud.area_get(branch["area"], include_deleted=True) is None
    assert await source_query_crud.source_query_get(branch["query"], include_deleted=True) is None
    assert await source_document_crud.source_document_get(branch["document"], include_deleted=True) is None
    assert (await note_crud.note_get(branch["note"])).deleted_at is None
    assert (await research_crud.research_get(branch["research"])).deleted_at is None


async def test_a_deleted_area_takes_its_searches_and_sources_but_not_the_notes(db):
    branch = await tree()

    await area_crud.area_delete(branch["area"])

    marks = await _marks(branch)
    assert marks["area"] is not None and marks["query"] == marks["document"] == marks["area"]
    assert (marks["research"], marks["note"]) == (None, None)


async def test_a_deleted_search_takes_its_sources(db):
    branch = await tree()

    await source_query_crud.source_query_delete(branch["query"])

    marks = await _marks(branch)
    assert marks["query"] is not None and marks["document"] == marks["query"]
    assert (marks["research"], marks["area"], marks["note"]) == (None, None, None)


async def test_a_deleted_note_goes_alone(db):
    branch = await tree()

    await note_crud.note_delete(branch["note"])

    marks = await _marks(branch)
    assert marks["note"] is not None
    assert [marks[key] for key in ("research", "area", "query", "document")] == [None] * 4


@pytest.mark.parametrize(
    ("restore", "key", "deleted_parent", "code"),
    [
        (area_crud.area_restore, "area", "research", RESEARCH_DELETED),
        (note_crud.note_restore, "note", "research", RESEARCH_DELETED),
        (source_query_crud.source_query_restore, "query", "research", RESEARCH_DELETED),
        (source_query_crud.source_query_restore, "query", "area", AREA_DELETED),
    ],
)
async def test_a_child_is_not_restored_under_a_deleted_parent(db, restore, key, deleted_parent, code):
    branch = await tree()
    deleters = {"area": area_crud.area_delete, "note": note_crud.note_delete, "query": source_query_crud.source_query_delete}
    await deleters[key](branch[key])
    parent_deleters = {"research": research_crud.research_delete, "area": area_crud.area_delete}
    await parent_deleters[deleted_parent](branch[deleted_parent])
    before = await _marks(branch)

    with pytest.raises(ResearchRuleError) as caught:
        await restore(branch[key])

    assert caught.value.code == code
    assert await _marks(branch) == before


async def test_a_refused_restore_names_the_deleted_research_first(db):
    """Both parents of a search in the trash — the research is named: it is the one that can be
    restored now."""
    branch = await tree()
    await source_query_crud.source_query_delete(branch["query"])
    await research_crud.research_delete(branch["research"])

    with pytest.raises(ResearchRuleError) as caught:
        await source_query_crud.source_query_restore(branch["query"])

    assert caught.value.code == RESEARCH_DELETED
    assert caught.value.params == {"code": f"RESEARCH@{branch['research']}"}


async def test_a_restored_search_brings_back_its_sources(db):
    branch = await tree()
    await source_query_crud.source_query_delete(branch["query"])

    assert await source_query_crud.source_query_restore(branch["query"]) is True

    assert set((await _marks(branch)).values()) == {None}


@pytest.mark.parametrize(
    ("key", "delete"),
    [
        ("research", research_crud.research_delete),
        ("area", area_crud.area_delete),
        ("query", source_query_crud.source_query_delete),
        ("note", note_crud.note_delete),
    ],
    ids=["research", "area", "query", "note"],
)
async def test_a_second_delete_keeps_the_first_mark(db, monkeypatch, key, delete):
    """The second delete comes an hour later, so a mark it put would show: there is none — a
    restore still brings back what left with the first."""
    branch = await tree()
    await delete(branch[key])
    first = await _marks(branch)
    later = utc_now() + timedelta(hours=1)
    monkeypatch.setattr(tree_crud, "utc_now", lambda: later)

    assert await delete(branch[key]) is True

    assert await _marks(branch) == first


async def test_a_restore_of_a_live_row_or_a_missing_one_is_false(db):
    branch = await tree()

    assert await research_crud.research_restore(branch["research"]) is False
    assert await area_crud.area_restore(branch["area"]) is False
    assert await note_crud.note_restore("0" * 10) is False
    assert await source_query_crud.source_query_restore("0" * 10) is False


async def test_a_purged_research_takes_every_row_of_its_tree_and_leaves_the_page(db):
    branch = await tree()
    await area_crud.area_delete(branch["area"])

    assert await research_crud.research_delete(branch["research"], hard=True) is True

    assert await research_crud.research_get(branch["research"], include_deleted=True) is None
    assert await area_crud.area_get(branch["area"], include_deleted=True) is None
    assert await source_query_crud.source_query_get(branch["query"], include_deleted=True) is None
    assert await source_document_crud.source_document_get(branch["document"], include_deleted=True) is None
    assert await note_crud.note_get(branch["note"], include_deleted=True) is None
    assert await page_crud.page_get(branch["page"]) is not None


async def test_a_purged_area_takes_its_searches_and_sources_only(db):
    branch = await tree()

    assert await area_crud.area_delete(branch["area"], hard=True) is True

    assert await source_query_crud.source_query_get(branch["query"], include_deleted=True) is None
    assert await source_document_crud.source_document_get(branch["document"], include_deleted=True) is None
    assert await note_crud.note_get(branch["note"]) is not None
    assert await research_crud.research_get(branch["research"]) is not None


async def test_a_purged_search_and_note_leave_their_neighbours(db):
    branch = await tree()

    assert await source_query_crud.source_query_delete(branch["query"], hard=True) is True
    assert await note_crud.note_delete(branch["note"], hard=True) is True

    assert await source_document_crud.source_document_get(branch["document"], include_deleted=True) is None
    assert await area_crud.area_get(branch["area"]) is not None
    assert await note_crud.note_get(branch["note"], include_deleted=True) is None


async def test_nothing_is_made_under_a_deleted_parent(db):
    branch = await tree()
    await research_crud.research_delete(branch["research"])

    with pytest.raises(ResearchRuleError) as research_refused:
        await area_crud.area_create(research_code=branch["research"], title="A")
    with pytest.raises(ResearchRuleError):
        await note_crud.note_create(research_code=branch["research"], kind="idea", title="N")
    with pytest.raises(ResearchRuleError) as area_refused:
        await source_query_crud.source_query_create(area_code=branch["area"], search_code="S000000002", query="q")
    with pytest.raises(ResearchRuleError) as query_refused:
        await source_document_crud.source_document_create(query_code=branch["query"], page_code=branch["page"])

    assert research_refused.value.code == RESEARCH_DELETED
    assert area_refused.value.code == AREA_DELETED
    assert query_refused.value.code == QUERY_DELETED
    assert len(await area_crud.area_list_by_research(branch["research"], include_deleted=True)) == 1


async def test_a_deleted_parent_lists_its_children_whole(db):
    branch = await tree()
    await research_crud.research_delete(branch["research"])

    assert await area_crud.area_list_by_research(branch["research"]) == []
    assert [row.code for row in await area_crud.area_list_by_research(branch["research"], include_deleted=True)] == [
        branch["area"]
    ]
    listed = await source_document_crud.source_document_list_by_research(branch["research"], include_deleted=True)
    assert [doc.code for doc, _ in listed] == [branch["document"]]
