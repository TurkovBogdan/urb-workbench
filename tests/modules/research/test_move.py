"""Moving areas and notes into another research (``crud.move``).

An area takes its whole branch, the rows in the trash included; a note goes alone; a row already in
the target stays; a missing or trashed code moves nothing. Every check reads the rows back rather
than trusting the answer — a branch half carried over would still answer with the right counts.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import event, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.research.constants import AREA_CODE_PREFIX, NOTE_CODE_PREFIX, RESEARCH_CODE_PREFIX
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.crud.move import MovedArea, MovedNote, move_to_research
from src.modules.research.models import ResearchArea, ResearchSourceDocument, ResearchSourceQuery

from tests.modules.research.conftest import MISSING, page_done, tree

pytestmark = pytest.mark.db


async def _area_with_search(research_code: str, title: str, *, search_code: str, url: str) -> dict[str, str]:
    """An area of the research with one search and one source on a page with material."""
    area = await area_crud.area_create(research_code=research_code, title=title)
    search = await source_query_crud.source_query_create(area_code=area.code, search_code=search_code, query=title)
    page = await page_done(url)
    source = await source_document_crud.source_document_create(query_code=search.code, page_code=page.code)
    return {"area": area.code, "query": search.code, "document": source.code}


async def _search_left_in_the_trash(area_code: str, *, search_code: str, url: str) -> str:
    """A search of the area with a source, deleted on its own — before any move."""
    search = await source_query_crud.source_query_create(area_code=area_code, search_code=search_code, query="старый")
    page = await page_done(url)
    await source_document_crud.source_document_create(query_code=search.code, page_code=page.code)
    await source_query_crud.source_query_delete(search.code)
    return search.code


async def _branch_researches(area_code: str) -> set[str]:
    """Every research code the searches and sources under the area carry, trashed rows included."""
    async with session_scope() as s:
        searches = set(
            await s.scalars(select(ResearchSourceQuery.research_code).where(ResearchSourceQuery.area_code == area_code))
        )
        sources = set(
            await s.scalars(
                select(ResearchSourceDocument.research_code).where(ResearchSourceDocument.area_code == area_code)
            )
        )
    return searches | sources


async def _codes(rows) -> list[str]:
    return [row.code for row in await rows]


async def _made_ago(area_code: str, seconds: int) -> None:
    """Set the area's creation time back: rows made within one second share it, and the plan then
    orders them by their codes."""
    async with write_scope() as s:
        row = await s.get(ResearchArea, area_code)
        row.created_at = utc_now() - timedelta(seconds=seconds)


async def test_a_split_moves_the_named_areas_with_their_branches_and_the_named_notes(db):
    research = await research_crud.research_create(title="Большое")
    first = await _area_with_search(research.code, "A1", search_code="S000000001", url="https://example.test/1")
    second = await _area_with_search(research.code, "A2", search_code="S000000002", url="https://example.test/2")
    third = await _area_with_search(research.code, "A3", search_code="S000000003", url="https://example.test/3")
    await _made_ago(second["area"], 120)
    await _made_ago(third["area"], 60)
    await _search_left_in_the_trash(third["area"], search_code="S000000004", url="https://example.test/4")
    kept_note = await note_crud.note_create(research_code=research.code, kind="result", title="Остаётся")
    moved_note = await note_crud.note_create(research_code=research.code, kind="question", title="Уходит")
    part = await research_crud.research_create(title="Часть")

    move = await move_to_research(part.code, area_codes=[second["area"], third["area"]], note_codes=[moved_note.code])

    assert move.missing == ()
    assert move.areas == (
        MovedArea(second["area"], research.code, searches=1, sources=1),
        MovedArea(third["area"], research.code, searches=1, sources=1),
    )
    assert move.notes == (MovedNote(moved_note.code, research.code),)
    assert move.unchanged == ()
    assert await _codes(area_crud.area_list_by_research(part.code)) == [second["area"], third["area"]]
    assert await _codes(area_crud.area_list_by_research(research.code)) == [first["area"]]
    assert await _codes(note_crud.note_list_by_research(part.code)) == [moved_note.code]
    assert await _codes(note_crud.note_list_by_research(research.code)) == [kept_note.code]
    assert await _branch_researches(third["area"]) == {part.code}
    assert await _branch_researches(first["area"]) == {research.code}


async def test_a_moved_area_takes_its_place_in_the_plan_by_the_time_it_was_made(db):
    """The plan of a research is the order of creation; a move keeps the area's own time, so an
    area older than the target's own lands before them, not at the end."""
    target = await research_crud.research_create(title="Цель")
    own = await area_crud.area_create(research_code=target.code, title="Своя")
    branch = await tree()
    await _made_ago(branch["area"], 60)

    await move_to_research(target.code, area_codes=[branch["area"]])

    assert await _codes(area_crud.area_list_by_research(target.code)) == [branch["area"], own.code]


async def test_the_registry_counts_follow_the_move(db):
    research = await research_crud.research_create(title="Большое")
    staying = await _area_with_search(research.code, "A1", search_code="S000000001", url="https://example.test/1")
    leaving = await _area_with_search(research.code, "A2", search_code="S000000002", url="https://example.test/2")
    part = await research_crud.research_create(title="Часть")

    await move_to_research(part.code, area_codes=[leaving["area"]])

    codes = [research.code, part.code]
    assert await area_crud.area_count_by_research_codes(codes) == {research.code: 1, part.code: 1}
    assert await source_query_crud.source_query_count_by_research_codes(codes) == {research.code: 1, part.code: 1}
    assert [doc.code for doc, _ in await source_document_crud.source_document_list_by_research(part.code)] == [
        leaving["document"]
    ]
    assert [doc.code for doc, _ in await source_document_crud.source_document_list_by_research(research.code)] == [
        staying["document"]
    ]


async def test_a_missing_code_moves_nothing_and_is_named(db):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")

    move = await move_to_research(part.code, area_codes=[branch["area"], MISSING], note_codes=[branch["note"]])

    assert move.missing == ((AREA_CODE_PREFIX, MISSING),)
    assert (move.areas, move.notes, move.unchanged) == ((), (), ())
    assert (await area_crud.area_get(branch["area"])).research_code == branch["research"]
    assert (await note_crud.note_get(branch["note"])).research_code == branch["research"]
    assert await _branch_researches(branch["area"]) == {branch["research"]}


async def test_an_area_or_a_note_in_the_trash_is_missing_and_moves_nothing(db):
    branch = await tree()
    trashed_area = await area_crud.area_create(research_code=branch["research"], title="В корзине")
    await area_crud.area_delete(trashed_area.code)
    trashed_note = await note_crud.note_create(research_code=branch["research"], kind="idea", title="В корзине")
    await note_crud.note_delete(trashed_note.code)
    part = await research_crud.research_create(title="Часть")

    move = await move_to_research(
        part.code, area_codes=[branch["area"], trashed_area.code], note_codes=[branch["note"], trashed_note.code]
    )

    assert move.missing == ((AREA_CODE_PREFIX, trashed_area.code), (NOTE_CODE_PREFIX, trashed_note.code))
    assert (await area_crud.area_get(branch["area"])).research_code == branch["research"]
    assert (await note_crud.note_get(branch["note"])).research_code == branch["research"]


@pytest.mark.parametrize("target_state", ["missing", "trashed"])
async def test_a_target_missing_or_in_the_trash_is_named_first_and_nothing_moves(db, target_state):
    branch = await tree()
    target = MISSING
    if target_state == "trashed":
        target = (await research_crud.research_create(title="Удалённое")).code
        await research_crud.research_delete(target)

    move = await move_to_research(target, area_codes=[branch["area"], MISSING])

    assert move.missing == ((RESEARCH_CODE_PREFIX, target), (AREA_CODE_PREFIX, MISSING))
    assert (await area_crud.area_get(branch["area"])).research_code == branch["research"]


async def test_a_repeated_move_leaves_what_is_there_already(db):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")
    await move_to_research(part.code, area_codes=[branch["area"]], note_codes=[branch["note"]])

    again = await move_to_research(part.code, area_codes=[branch["area"]], note_codes=[branch["note"]])

    assert (again.missing, again.areas, again.notes) == ((), (), ())
    assert again.unchanged == ((AREA_CODE_PREFIX, branch["area"]), (NOTE_CODE_PREFIX, branch["note"]))
    assert await _branch_researches(branch["area"]) == {part.code}


async def test_a_code_named_twice_moves_once(db):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")

    move = await move_to_research(part.code, area_codes=[branch["area"], branch["area"]])

    assert [area.code for area in move.areas] == [branch["area"]]
    assert move.unchanged == ()


async def test_areas_of_two_researches_merge_into_a_third_each_with_its_origin(db):
    left = await tree("Левое", url="https://example.test/left")
    right = await tree("Правое", url="https://example.test/right")
    merged = await research_crud.research_create(title="Общее")

    move = await move_to_research(merged.code, area_codes=[left["area"], right["area"]])

    assert [(area.code, area.from_research_code) for area in move.areas] == [
        (left["area"], left["research"]),
        (right["area"], right["research"]),
    ]
    assert await _branch_researches(left["area"]) == {merged.code}
    assert await _branch_researches(right["area"]) == {merged.code}


async def test_after_a_move_the_trash_works_under_the_new_research(db):
    """The new research takes the area to the trash and back; the search deleted before the move
    keeps its own mark and is restored under the new research; a purge of the old research leaves
    the area alone — no row of its branch still names the old research."""
    branch = await tree()
    dropped = await _search_left_in_the_trash(branch["area"], search_code="S000000004", url="https://example.test/4")
    part = await research_crud.research_create(title="Часть")
    await move_to_research(part.code, area_codes=[branch["area"]])

    await research_crud.research_delete(part.code)
    assert await area_crud.area_get(branch["area"]) is None
    await research_crud.research_restore(part.code)
    assert await area_crud.area_get(branch["area"]) is not None
    assert await source_query_crud.source_query_get(dropped) is None

    assert await source_query_crud.source_query_restore(dropped)
    await research_crud.research_delete(branch["research"], hard=True)

    assert (await area_crud.area_get(branch["area"])).research_code == part.code
    assert {search.code for search in await source_query_crud.source_query_list_by_research(part.code)} == {
        branch["query"],
        dropped,
    }


async def test_a_search_written_after_the_move_takes_the_new_research(db):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")
    await move_to_research(part.code, area_codes=[branch["area"]])

    search = await source_query_crud.source_query_create(area_code=branch["area"], search_code="S000000009", query="после")

    assert search.research_code == part.code


class _LockingReads:
    """The tables an ORM statement read ``FOR UPDATE`` while the spy was on. SQLite renders no
    ``FOR UPDATE``, so every statement is compiled for PostgreSQL, where the lock matters."""

    def __init__(self) -> None:
        self.tables: set[str] = set()

    def __call__(self, state) -> None:
        sql = str(state.statement.compile(dialect=postgresql.dialect()))
        if state.is_select and "FOR UPDATE" in sql:
            self.tables.update(table.name for table in state.statement.get_final_froms())

    def __enter__(self) -> _LockingReads:
        event.listen(Session, "do_orm_execute", self)
        return self

    def __exit__(self, *_exc) -> None:
        event.remove(Session, "do_orm_execute", self)


async def test_a_move_locks_the_target_and_the_rows_it_moves(db):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")

    with _LockingReads() as spy:
        await move_to_research(part.code, area_codes=[branch["area"]], note_codes=[branch["note"]])

    assert {"research_index", "research_area", "research_note"} <= spy.tables


async def test_a_search_reads_its_area_for_update(db):
    """On PostgreSQL a search written while its area moves waits for the move and takes the new
    research only if its read of the area locks the row."""
    branch = await tree()

    with _LockingReads() as spy:
        await source_query_crud.source_query_create(area_code=branch["area"], search_code="S000000009", query="q")

    assert "research_area" in spy.tables


async def test_a_plain_read_leaves_the_spy_empty(db):
    """The control of the two checks above: without it a spy that saw every read would pass them."""
    branch = await tree()

    with _LockingReads() as spy:
        await area_crud.area_get(branch["area"])

    assert spy.tables == set()
