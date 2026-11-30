"""The map of codes: every table with codes is a source, deleted rows count, a word the lookup does
not answer for is left out."""

from __future__ import annotations

import pytest

from src.modules.content_repair.code_map import CODE_SOURCES, active_sources, build_code_map
from src.modules.core_lookup import registered_types
from src.modules.core_lookup import registry as lookup_registry
from src.modules.core_storage.constants import FILE_CODE_PREFIX, IMAGE_CODE_PREFIX

from tests.modules.content_repair.rows import delete


@pytest.mark.pure
def test_every_word_the_lookup_answers_for_has_a_table():
    """A new kind of entity without a source here would leave its old references unrepaired. A
    picture is a file quoted another way: its codes are the files'."""
    words = {kind.prefix for kind in registered_types()}

    assert {source.word for source in CODE_SOURCES} == words - {IMAGE_CODE_PREFIX}
    assert FILE_CODE_PREFIX in words


@pytest.mark.pure
def test_a_word_nobody_registered_is_left_out(monkeypatch):
    monkeypatch.setattr(
        lookup_registry,
        "_BY_WORD",
        {word: kind for word, kind in lookup_registry._BY_WORD.items() if word != "RESEARCH_NOTE"},
    )

    assert "RESEARCH_NOTE" not in {source.word for source in active_sources()}


@pytest.mark.db
async def test_the_map_holds_every_entity_under_its_word(world):
    code_map = await build_code_map()

    assert code_map.words_of(world.workspace) == {"WORKSPACE"}
    assert code_map.words_of(world.journal) == {"TASK_JOURNAL"}
    assert code_map.words_of(world.note) == {"TASK_NOTE"}
    assert code_map.words_of(world.handbook) == {"HANDBOOK"}
    assert code_map.words_of(world.page) == {"HANDBOOK"}
    assert code_map.words_of(world.file) == {"FILE"}
    assert code_map.words_of(world.web_page) == {"WEB_PAGE"}
    assert code_map.words_of(world.research_note) == {"RESEARCH_NOTE"}
    assert code_map.words_of(world.note.lower()) == {"TASK_NOTE"}
    assert code_map.module_of("TASK_NOTE") == "tasks"
    assert code_map.module_of("RESEARCH_NOTE") == "research"


@pytest.mark.db
async def test_a_deleted_entity_is_in_the_map(world):
    """A text may quote an entity in the trash: its word changed all the same."""
    await delete("tasks.task", (world.task,))

    assert (await build_code_map()).words_of(world.task) == {"TASK"}


@pytest.mark.db
async def test_a_code_no_row_holds_is_not_in_the_map(world):
    assert (await build_code_map()).words_of("FFFFFFFFFF") == frozenset()
