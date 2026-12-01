"""The research codes in the lookup: a preview, ``deleted`` or ``not_found`` for every code, one
read per table however long the batch."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from sqlalchemy import event

from src.core.config import Config
from src.modules.core_changes import entities as change_entities
from src.modules.core_lookup import Miss, Preview, engine
from src.modules.core_lookup import registry as lookup_registry
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.lookup import (
    area_preview,
    group_preview,
    note_preview,
    query_preview,
    research_preview,
    source_preview,
)
from src.modules.research.module import ResearchModule

from tests.modules.research.conftest import MISSING, page_done, page_failed, tree

pytestmark = pytest.mark.db

# A filter the module ignores: nothing of research lives in a workspace.
_FILTERS = {"workspace": "WORKSPACE@1111111111"}

_HANDLERS = (group_preview, research_preview, area_preview, note_preview, query_preview, source_preview)
# A key of ``tree()`` → the type word of its code and the segment of its page.
_WORDS = {
    "research": ("RESEARCH", "researches"),
    "area": ("RESEARCH_AREA", "areas"),
    "note": ("RESEARCH_NOTE", "notes"),
    "query": ("RESEARCH_QUERY", "queries"),
    "document": ("RESEARCH_SOURCE", "sources"),
}
# The same keys under the words the codes had before they took ``RESEARCH_``.
_RETIRED_WORDS = {"area": "AREA", "note": "RESEARCHNOTE", "query": "QUERY", "document": "SOURCE"}


@pytest.fixture
def configured(config: Config, monkeypatch):
    """The module's ``configure()`` as the application runs it, into registries of the test's own:
    the lookup's and the change feed's are process-wide."""
    monkeypatch.setattr(lookup_registry, "_BY_WORD", {})
    for registry_name in ("_BY_NAME", "_BY_MODEL", "_BY_TABLE"):
        monkeypatch.setattr(change_entities, registry_name, {})
    ResearchModule().configure(FastAPI(), config)


def _select_counter(db):
    """``(count, seen)`` — a cursor listener to attach around a call, and the ``SELECT``s it saw."""
    seen: list[str] = []

    def count(conn, cursor, statement, *args):
        if statement.lstrip().upper().startswith("SELECT"):
            seen.append(statement)

    return count, seen


async def test_configure_answers_for_the_six_words_and_declares_the_six_entities(db, configured):
    assert {kind.prefix for kind in lookup_registry.registered_types()} == {
        "RESEARCH_GROUP",
        "RESEARCH",
        "RESEARCH_AREA",
        "RESEARCH_NOTE",
        "RESEARCH_QUERY",
        "RESEARCH_SOURCE",
    }
    assert {entity.name for entity in change_entities.declared_entities()} == {
        "research.group",
        "research.research",
        "research.area",
        "research.note",
        "research.query",
        "research.source",
    }


async def test_the_executor_answers_every_word_found_deleted_or_missing(db, configured):
    group = await group_crud.group_create(title="Полка", description="про всё")
    live = await tree(group_code=group.code)
    gone = await tree("Удалённое", url="https://example.test/gone")
    await research_crud.research_delete(gone["research"])
    gone_group = await group_crud.group_create(title="Удалённая")
    await group_crud.group_delete(gone_group.code)
    found = [f"RESEARCH_GROUP@{group.code}"] + [f"{word}@{live[key]}" for key, (word, _) in _WORDS.items()]
    deleted = [f"RESEARCH_GROUP@{gone_group.code}"] + [f"{word}@{gone[key]}" for key, (word, _) in _WORDS.items()]
    missing = [f"{word}@{MISSING}" for word in ("RESEARCH_GROUP", *(word for word, _ in _WORDS.values()))]

    records = {record.code: record for record in await engine.preview(found + deleted + missing, _FILTERS)}

    pages = [f"/research/researches/RESEARCH_GROUP@{group.code}"] + [
        f"/research/{segment}/{word}@{live[key]}" for key, (word, segment) in _WORDS.items()
    ]
    assert [(records[code].link, records[code].error) for code in found] == [(page, None) for page in pages]
    assert [records[code].title for code in found] == ["Полка", "Исследование", "Область", "Заметка", "как оно работает", "Страница"]
    assert {code: records[code].error.code for code in deleted + missing} == {
        **{code: Miss.DELETED for code in deleted},
        **{code: Miss.NOT_FOUND for code in missing},
    }


async def test_a_retired_word_is_not_found_even_over_a_live_row(db, configured):
    """The words before ``RESEARCH_`` name nothing now: the lookup knows no such type and answers
    ``not_found``, never the row the hash still names."""
    group = await group_crud.group_create(title="Полка")
    live = await tree(group_code=group.code)
    retired = [f"RESEARCHGROUP@{group.code}"] + [f"{word}@{live[key]}" for key, word in _RETIRED_WORDS.items()]

    records = await engine.preview(retired, _FILTERS)

    assert {record.code: record.error.code for record in records} == {code: Miss.NOT_FOUND for code in retired}


async def test_a_batch_through_the_executor_costs_one_select_per_word_however_long(db, configured):
    """Twelve trees, their misses mixed in: what one code of each word costs."""
    branches = [await tree(f"R{index}", url=f"https://example.test/{index}") for index in range(12)]
    groups = [await group_crud.group_create(title=f"G{index}") for index in range(12)]
    await research_crud.research_delete(branches[0]["research"])
    by_word = {"RESEARCH_GROUP": [f"RESEARCH_GROUP@{row.code}" for row in groups] + [f"RESEARCH_GROUP@{MISSING}"]}
    for key, (word, _) in _WORDS.items():
        by_word[word] = [f"{word}@{branch[key]}" for branch in branches] + [f"{word}@{MISSING}"]

    async def selects(codes: list[str]) -> int:
        count, seen = _select_counter(db)
        event.listen(db.sync_engine, "before_cursor_execute", count)
        try:
            assert len(await engine.preview(codes, _FILTERS)) == len(codes)
        finally:
            event.remove(db.sync_engine, "before_cursor_execute", count)
        return len(seen)

    one = await selects([codes[1] for codes in by_word.values()])
    every = await selects([code for codes in by_word.values() for code in codes])

    assert one == every == len(by_word)


async def test_an_empty_batch_reads_nothing(db):
    count, seen = _select_counter(db)
    event.listen(db.sync_engine, "before_cursor_execute", count)
    try:
        answers = [await handler([], _FILTERS) for handler in _HANDLERS]
    finally:
        event.remove(db.sync_engine, "before_cursor_execute", count)

    assert answers == [{}] * len(_HANDLERS)
    assert seen == []


async def test_the_entities_with_a_title_preview_by_their_own_fields(db):
    group = await group_crud.group_create(title="Полка", description="про всё")
    research = await research_crud.research_create(title="Иссл", description="о чём", group_code=group.code)
    area = await area_crud.area_create(research_code=research.code, title="Область", description="часть")
    note = await note_crud.note_create(research_code=research.code, kind="idea", title="Мысль", description="d")

    previews = {
        "group": (await group_preview([group.code], _FILTERS))[group.code],
        "research": (await research_preview([research.code], _FILTERS))[research.code],
        "area": (await area_preview([area.code], _FILTERS))[area.code],
        "note": (await note_preview([note.code], _FILTERS))[note.code],
    }

    assert {kind: (p.title, p.description, p.link) for kind, p in previews.items()} == {
        "group": ("Полка", "про всё", f"/research/researches/RESEARCH_GROUP@{group.code}"),
        "research": ("Иссл", "о чём", f"/research/researches/RESEARCH@{research.code}"),
        "area": ("Область", "часть", f"/research/areas/RESEARCH_AREA@{area.code}"),
        "note": ("Мысль", "d", f"/research/notes/RESEARCH_NOTE@{note.code}"),
    }


async def test_a_search_previews_by_its_query_and_its_area(db):
    branch = await tree()
    long = await source_query_crud.source_query_create(
        area_code=branch["area"], search_code="S000000006", query="what " * 50
    )

    result = await query_preview([branch["query"], long.code], {})

    first = result[branch["query"]]
    assert (first.title, first.description, first.link) == (
        "как оно работает",
        "Область",
        f"/research/queries/RESEARCH_QUERY@{branch['query']}",
    )
    assert len(result[long.code].title) == 160 and result[long.code].title.endswith("…")


async def test_a_source_previews_by_its_page_title_or_url(db):
    branch = await tree()
    untitled = await page_failed("https://example.test/untitled")
    bare = await source_document_crud.source_document_create(query_code=branch["query"], page_code=untitled.code)

    result = await source_preview([branch["document"], bare.code], {})

    assert (result[branch["document"]].title, result[branch["document"]].description) == (
        "Страница",
        "https://example.test/a",
    )
    assert result[branch["document"]].link == f"/research/sources/RESEARCH_SOURCE@{branch['document']}"
    assert (result[bare.code].title, result[bare.code].description) == (
        "https://example.test/untitled",
        "https://example.test/untitled",
    )


async def test_a_missing_code_is_not_found_and_a_deleted_one_says_so(db):
    branch = await tree()
    await research_crud.research_delete(branch["research"])

    for handler, code in (
        (research_preview, branch["research"]),
        (area_preview, branch["area"]),
        (note_preview, branch["note"]),
        (query_preview, branch["query"]),
        (source_preview, branch["document"]),
    ):
        result = await handler([code, MISSING], {})
        assert (result[code], result[MISSING]) == (Miss.DELETED, Miss.NOT_FOUND), handler.__name__

    group = await group_crud.group_create(title="G")
    await group_crud.group_delete(group.code)
    assert (await group_preview([group.code, MISSING], {}))[group.code] is Miss.DELETED


async def test_every_handler_reads_once_however_long_the_batch(db):
    branches = [await tree(f"R{index}", url=f"https://example.test/{index}") for index in range(3)]
    groups = [await group_crud.group_create(title=f"G{index}") for index in range(3)]
    handlers = {
        group_preview: [group.code for group in groups],
        research_preview: [branch["research"] for branch in branches],
        area_preview: [branch["area"] for branch in branches],
        note_preview: [branch["note"] for branch in branches],
        query_preview: [branch["query"] for branch in branches],
        source_preview: [branch["document"] for branch in branches],
    }

    async def selects(handler, codes) -> int:
        count, seen = _select_counter(db)
        event.listen(db.sync_engine, "before_cursor_execute", count)
        try:
            answered = await handler(codes, {})
        finally:
            event.remove(db.sync_engine, "before_cursor_execute", count)
        assert all(isinstance(answered[code], Preview) for code in codes)
        return len(seen)

    for handler, codes in handlers.items():
        assert await selects(handler, codes[:1]) == await selects(handler, codes) == 1, handler.__name__


async def test_a_source_whose_page_is_gone_still_previews(db):
    branch = await tree()
    orphan = await source_document_crud.source_document_create(query_code=branch["query"], page_code=MISSING)
    await page_done("https://example.test/other")

    preview = (await source_preview([orphan.code], {}))[orphan.code]

    assert isinstance(preview, Preview) and preview.link == f"/research/sources/RESEARCH_SOURCE@{orphan.code}"
