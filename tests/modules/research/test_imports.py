"""The data migration's write into research: rows of another installation land as they were, what
is here stays, and the rules of the tree hold — a row under a deleted parent takes its mark, a
research whose group is in the trash lands without one, the chain of a search and a source is its
parent's."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import select

from src.core.database import session_scope, write_scope
from src.modules.research.crud.imports import (
    area_import_many,
    group_import_many,
    note_import_many,
    research_import_many,
    source_document_import_many,
    source_query_import_many,
)
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)

pytestmark = pytest.mark.db

AT = datetime(2026, 7, 6, 18, 51, 16)
LATER = datetime(2026, 7, 7, 9, 0, 0)
MARK = datetime(2026, 11, 1, 10, 0, 0)


def group(code: str, **values) -> dict:
    return {"code": code, "title": f"Group {code}", "description": "", "icon": "", "color": "",
            "sort": 500, "created_at": AT, "updated_at": LATER, **values}


def research(code: str, group_code: str | None = None, **values) -> dict:
    return {"code": code, "group_code": group_code, "title": f"Research {code}", "description": "",
            "body": "", "created_at": AT, "updated_at": LATER, **values}


def area(code: str, research_code: str, **values) -> dict:
    return {"code": code, "research_code": research_code, "title": "Area", "description": "",
            "objective": "", "scope": "", "expectations": "", "body": "", "created_at": AT,
            "updated_at": LATER, **values}


def query(code: str, research_code: str, area_code: str, search_code: str = "AAAAAAAAAA") -> dict:
    return {"code": code, "research_code": research_code, "area_code": area_code,
            "search_code": search_code, "query": "q", "created_at": AT}


def source(code: str, query_code: str, page_code: str = "BBBBBBBBBB", **values) -> dict:
    return {"code": code, "research_code": "0000000000", "area_code": "0000000000",
            "query_code": query_code, "page_code": page_code, "status": "kept", "relevance": 7,
            "summary": "s", "note": "n", "created_at": AT, "updated_at": LATER, **values}


async def get(model, code: str):
    async with session_scope() as s:
        return await s.get(model, code)


async def all_of(model) -> list:
    async with session_scope() as s:
        return list((await s.execute(select(model))).scalars().all())


async def test_rows_land_with_their_codes_dates_and_texts(db):
    body = "Text with\x0b a control character and NOTE@0123456789abcdef012345"
    await group_import_many([group("A1A1A1A1A1")])

    imported = await research_import_many([research("B1B1B1B1B1", "A1A1A1A1A1", body=body)])

    assert imported.added == ("B1B1B1B1B1",)
    stored = await get(Research, "B1B1B1B1B1")
    assert (stored.body, stored.group_code) == (body, "A1A1A1A1A1")
    assert (stored.created_at, stored.updated_at, stored.deleted_at) == (AT, LATER, None)


async def test_a_row_whose_code_is_here_is_left_as_it_is(db):
    await group_import_many([group("A1A1A1A1A1", title="First")])

    imported = await group_import_many([group("A1A1A1A1A1", title="Second"), group("A2A2A2A2A2")])

    assert (imported.added, imported.existing) == (("A2A2A2A2A2",), ("A1A1A1A1A1",))
    assert (await get(ResearchGroup, "A1A1A1A1A1")).title == "First"


async def test_a_research_whose_group_is_deleted_or_gone_lands_without_one(db):
    async with write_scope() as s:
        s.add(ResearchGroup(code="A1A1A1A1A1", title="Trash", deleted_at=MARK))

    await research_import_many(
        [research("B1B1B1B1B1", "A1A1A1A1A1"), research("B2B2B2B2B2", "A9A9A9A9A9")]
    )

    assert (await get(Research, "B1B1B1B1B1")).group_code is None
    assert (await get(Research, "B2B2B2B2B2")).group_code is None


async def test_a_row_without_its_parent_is_not_written(db):
    imported = await area_import_many([area("C1C1C1C1C1", "B9B9B9B9B9")])

    assert (imported.added, imported.orphans) == ((), ("C1C1C1C1C1",))
    assert await all_of(ResearchArea) == []


async def test_a_row_under_a_deleted_parent_takes_its_mark(db):
    async with write_scope() as s:
        s.add(Research(code="B1B1B1B1B1", title="Trash", deleted_at=MARK))

    await area_import_many([area("C1C1C1C1C1", "B1B1B1B1B1")])
    await note_import_many(
        [
            {"code": "D1D1D1D1D1", "research_code": "B1B1B1B1B1", "kind": "idea", "title": "N",
             "description": "", "body": "", "created_at": AT, "updated_at": LATER},
        ]
    )
    await source_query_import_many([query("E1E1E1E1E1", "B1B1B1B1B1", "C1C1C1C1C1")])
    await source_document_import_many([source("F1F1F1F1F1", "E1E1E1E1E1")])

    for model, code in (
        (ResearchArea, "C1C1C1C1C1"),
        (ResearchNote, "D1D1D1D1D1"),
        (ResearchSourceQuery, "E1E1E1E1E1"),
        (ResearchSourceDocument, "F1F1F1F1F1"),
    ):
        assert (await get(model, code)).deleted_at == MARK, model.__name__


async def test_the_chain_of_a_search_and_a_source_is_their_parent_s(db):
    await research_import_many([research("B1B1B1B1B1"), research("B2B2B2B2B2")])
    await area_import_many([area("C1C1C1C1C1", "B1B1B1B1B1")])

    await source_query_import_many([query("E1E1E1E1E1", "B2B2B2B2B2", "C1C1C1C1C1")])
    await source_document_import_many([source("F1F1F1F1F1", "E1E1E1E1E1")])

    assert (await get(ResearchSourceQuery, "E1E1E1E1E1")).research_code == "B1B1B1B1B1"
    stored = await get(ResearchSourceDocument, "F1F1F1F1F1")
    assert (stored.research_code, stored.area_code) == ("B1B1B1B1B1", "C1C1C1C1C1")


async def test_a_pair_the_unique_index_holds_is_skipped(db):
    await research_import_many([research("B1B1B1B1B1")])
    await area_import_many([area("C1C1C1C1C1", "B1B1B1B1B1")])
    await source_query_import_many([query("E1E1E1E1E1", "B1B1B1B1B1", "C1C1C1C1C1")])

    searches = await source_query_import_many(
        [query("E2E2E2E2E2", "B1B1B1B1B1", "C1C1C1C1C1")]
    )
    sources = await source_document_import_many(
        [source("F1F1F1F1F1", "E1E1E1E1E1"), source("F2F2F2F2F2", "E1E1E1E1E1")]
    )

    assert searches.existing == ("E2E2E2E2E2",)
    assert (sources.added, sources.existing) == (("F1F1F1F1F1",), ("F2F2F2F2F2",))


async def test_a_text_longer_than_its_column_is_refused_before_any_write(db):
    with pytest.raises(ValueError, match="96"):
        await group_import_many([group("A2A2A2A2A2"), group("A1A1A1A1A1", title="t" * 97)])

    assert await all_of(ResearchGroup) == []


async def test_a_column_the_table_lacks_is_refused(db):
    with pytest.raises(ValueError, match="not a column"):
        await group_import_many([group("A1A1A1A1A1", planted="x")])
