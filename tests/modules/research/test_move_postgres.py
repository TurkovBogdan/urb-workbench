"""The move again, on PostgreSQL — the provider its locks are for.

On SQLite the writers queue by ``BEGIN IMMEDIATE`` and ``FOR UPDATE`` is not even rendered, so a green
SQLite run proves nothing about the race the move closes. The domain tests of ``test_move.py`` run
here as they are, on a fresh PostgreSQL database (``TEST_PG_DSN``), and the race is played with two
real transactions, in both orders: a search written while its area moves waits for the move and takes
the new research; a move started while a search is being written waits and carries that search too.
"""

from __future__ import annotations

import asyncio

import pytest

from src.core.database import write_scope
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.crud.move import move_to_research
from src.modules.research.models import ResearchArea

from tests.modules.research.conftest import tree
from tests.modules.research.test_move import (  # noqa: F401 — collected here under `heavy`
    test_a_code_named_twice_moves_once,
    test_a_missing_code_moves_nothing_and_is_named,
    test_a_move_locks_the_target_and_the_rows_it_moves,
    test_a_moved_area_takes_its_place_in_the_plan_by_the_time_it_was_made,
    test_a_plain_read_leaves_the_spy_empty,
    test_a_repeated_move_leaves_what_is_there_already,
    test_a_search_reads_its_area_for_update,
    test_a_search_written_after_the_move_takes_the_new_research,
    test_a_split_moves_the_named_areas_with_their_branches_and_the_named_notes,
    test_a_target_missing_or_in_the_trash_is_named_first_and_nothing_moves,
    test_after_a_move_the_trash_works_under_the_new_research,
    test_an_area_or_a_note_in_the_trash_is_missing_and_moves_nothing,
    test_areas_of_two_researches_merge_into_a_third_each_with_its_origin,
    test_the_registry_counts_follow_the_move,
)

pytestmark = pytest.mark.heavy

# Long enough for a writer that does not wait for the lock to have finished.
_WAIT_SECONDS = 0.5


async def test_a_search_written_while_its_area_moves_waits_and_takes_the_new_research(db):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")
    area_locked = asyncio.Event()
    finish_move = asyncio.Event()

    async def move_held_open() -> None:
        """A move caught between taking the area's row and committing, as ``crud.move`` takes it."""
        async with write_scope() as s:
            area = await s.get(ResearchArea, branch["area"], with_for_update=True)
            area_locked.set()
            await finish_move.wait()
            area.research_code = part.code

    mover = asyncio.create_task(move_held_open())
    await area_locked.wait()
    search = asyncio.create_task(
        source_query_crud.source_query_create(
            area_code=branch["area"], search_code="S000000009", query="во время переноса"
        )
    )
    await asyncio.sleep(_WAIT_SECONDS)
    assert not search.done(), "the search was written without waiting for the area's lock"

    finish_move.set()
    await mover
    assert (await search).research_code == part.code


async def test_a_move_started_while_a_search_is_written_waits_and_carries_that_search(db):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")
    search_written = asyncio.Event()
    finish_search = asyncio.Event()

    async def search_held_open() -> str:
        """A search written under the area and not committed yet."""
        async with write_scope() as s:
            row = await source_query_crud.source_query_create(
                area_code=branch["area"], search_code="S000000009", query="до переноса", session=s
            )
            search_written.set()
            await finish_search.wait()
            return row.code

    searcher = asyncio.create_task(search_held_open())
    await search_written.wait()
    mover = asyncio.create_task(move_to_research(part.code, area_codes=[branch["area"]]))
    await asyncio.sleep(_WAIT_SECONDS)
    assert not mover.done(), "the move went ahead of a search still being written"

    finish_search.set()
    search_code = await searcher
    await mover
    assert (await source_query_crud.source_query_get(search_code)).research_code == part.code
