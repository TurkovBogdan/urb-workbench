"""Searching an area: one blocking run of web_search, recorded as a search with a source per page
— ``pending`` where the page came with its text, ``error`` otherwise — recorded whatever it
brought, and answered together with the run, so a failed search is not an empty one."""

from __future__ import annotations

import pytest

from src.modules.research.constants import DOC_ERROR, DOC_PENDING
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.errors import AREA_DELETED, AREA_NOT_FOUND, ResearchRuleError
from src.modules.research.services.search_run import run_area_search
from src.modules.web_search.constants import ENGINE_UNREACHABLE, STATUS_DONE, STATUS_ERROR, STATUS_PENDING
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.errors import UnknownEngineError
from src.modules.web_search.providers.base import Failure, FetchOutcome, SearchHit

from tests.modules.research.conftest import MISSING, FetchStub, FinderStub, TrashingFinder, hits

pytestmark = pytest.mark.db


async def _area() -> tuple[str, str]:
    research = await research_crud.research_create(title="R")
    area = await area_crud.area_create(research_code=research.code, title="A")
    return research.code, area.code


async def test_a_run_becomes_a_search_with_a_source_per_page_in_the_order_of_the_results(db, engines):
    engines(
        FinderStub(hits("https://a.example/", "https://b.example/")),
        FetchStub(pages={"https://a.example/": FetchOutcome(content="# A")}),
    )
    research, area = await _area()

    outcome = await run_area_search(area, "парки")

    assert [(page.url, doc.status, doc.summary) for doc, page in outcome.sources] == [
        ("https://a.example/", DOC_PENDING, "snip1"),
        ("https://b.example/", DOC_ERROR, "snip2"),
    ]
    [search] = await source_query_crud.source_query_list_by_area(area)
    assert (search.code, search.research_code, search.query) == (outcome.search.code, research, "парки")
    assert (outcome.run.code, outcome.run.status, outcome.run.query) == (search.search_code, STATUS_DONE, "парки")
    assert all(
        (doc.query_code, doc.area_code, doc.research_code) == (search.code, area, research) for doc, _ in outcome.sources
    )


async def test_a_failed_search_engine_records_a_search_without_sources_and_says_why(db, engines):
    engines(FinderStub(raises=ConnectionError("search api down")))
    _, area = await _area()

    outcome = await run_area_search(area, "q")

    assert (outcome.sources, outcome.run.status) == ([], STATUS_ERROR)
    assert "search api down" in outcome.run.error_text
    [search] = await source_query_crud.source_query_list_by_area(area)
    assert search.code == outcome.search.code


async def test_an_empty_result_records_a_search_without_sources(db, engines):
    engines(FinderStub([]))
    _, area = await _area()

    outcome = await run_area_search(area, "ничего")

    assert (outcome.sources, outcome.run.status, outcome.run.error_text) == ([], STATUS_DONE, None)
    assert [row.query for row in await source_query_crud.source_query_list_by_area(area)] == ["ничего"]


@pytest.mark.parametrize("query", ["", "   "], ids=["empty", "blank"])
async def test_a_query_with_nothing_to_search_for_is_refused_before_the_network(db, engines, query):
    finder, _ = engines(FinderStub(hits("https://a.example/")))
    research, area = await _area()

    with pytest.raises(ValueError, match="empty"):
        await run_area_search(area, query)

    assert finder.requests == []
    assert await search_crud.search_count() == 0
    assert await source_query_crud.source_query_list_by_research(research, include_deleted=True) == []


async def test_the_search_keeps_the_query_as_the_run_sent_it(db, engines):
    engines(FinderStub([]))
    _, area = await _area()

    outcome = await run_area_search(area, "  парки \n")

    assert (outcome.search.query, outcome.run.query) == ("парки", "парки")


async def test_the_same_url_found_twice_in_one_run_is_one_source(db, engines):
    engines(
        FinderStub([SearchHit(url="https://a.example/", rank=1), SearchHit(url="https://a.example/", rank=2)]),
        FetchStub(pages={"https://a.example/": FetchOutcome(content="# A")}),
    )
    _, area = await _area()

    assert len((await run_area_search(area, "q")).sources) == 1


async def test_a_page_found_again_by_another_area_is_another_source(db, engines):
    engines(FinderStub(hits("https://a.example/")), FetchStub(pages={"https://a.example/": FetchOutcome(content="# A")}))
    _, first = await _area()
    _, second = await _area()

    [(one, page)] = (await run_area_search(first, "q")).sources
    [(other, same_page)] = (await run_area_search(second, "q")).sources

    assert one.code != other.code and page.code == same_page.code
    assert other.status == DOC_PENDING


async def test_a_page_waiting_for_a_retry_gives_an_error_source(db, engines):
    """The search is a snapshot of what the run got. A page that failed for a reason of the moment
    waits in ``pending`` for its automatic retry, but it has no text — so its source starts
    ``error``, out of the review queue; a refetch takes the text once the retry brings it."""
    engines(
        FinderStub(hits("https://a.example/")),
        FetchStub(pages={"https://a.example/": FetchOutcome(failure=Failure(ENGINE_UNREACHABLE))}),
    )
    _, area = await _area()

    [(doc, page)] = (await run_area_search(area, "q")).sources

    assert (page.status, doc.status) == (STATUS_PENDING, DOC_ERROR)


@pytest.mark.parametrize("state", ["missing", "deleted"])
async def test_a_missing_or_deleted_area_is_refused_before_the_network(db, engines, state):
    finder, _ = engines(FinderStub(hits("https://a.example/")))
    research, area = await _area()
    if state == "deleted":
        await area_crud.area_delete(area)
    target = MISSING if state == "missing" else area

    with pytest.raises(ResearchRuleError) as caught:
        await run_area_search(target, "q")

    assert caught.value.code == (AREA_NOT_FOUND if state == "missing" else AREA_DELETED)
    assert finder.requests == []
    assert await search_crud.search_count() == 0
    assert await source_query_crud.source_query_list_by_research(research, include_deleted=True) == []


async def test_an_unknown_search_engine_in_the_settings_is_refused_before_any_run(db, engines, monkeypatch):
    from src.modules.web_search import settings as web_search_settings

    engines()
    research, area = await _area()
    monkeypatch.setattr(web_search_settings, "search_engine", lambda: "retired_engine")

    with pytest.raises(UnknownEngineError):
        await run_area_search(area, "q")

    assert await search_crud.search_count() == 0
    assert await source_query_crud.source_query_list_by_research(research, include_deleted=True) == []


@pytest.mark.parametrize(("hard", "code"), [(False, AREA_DELETED), (True, AREA_NOT_FOUND)], ids=["trashed", "purged"])
async def test_an_area_deleted_while_it_is_searched_records_nothing(db, engines, hard, code):
    """The search and its sources are written together after the run, under a live area only: no
    half of the run is left in research."""
    research, area = await _area()
    engines(
        TrashingFinder(area, hits("https://a.example/"), hard=hard),
        FetchStub(pages={"https://a.example/": FetchOutcome(content="# A")}),
    )

    with pytest.raises(ResearchRuleError) as caught:
        await run_area_search(area, "q")

    assert caught.value.code == code
    assert await source_query_crud.source_query_list_by_research(research, include_deleted=True) == []
    assert await source_document_crud.source_document_list_by_research(research, include_deleted=True) == []


async def test_the_sources_of_a_run_are_listed_for_the_area(db, engines):
    engines(
        FinderStub(hits("https://a.example/", "https://b.example/")),
        FetchStub(pages={"https://a.example/": FetchOutcome(content="# A"), "https://b.example/": FetchOutcome(content="# B")}),
    )
    _, area = await _area()

    found = (await run_area_search(area, "q")).sources

    listed = await source_document_crud.source_document_list_by_area(area)
    assert {doc.code for doc, _ in listed} == {doc.code for doc, _ in found}


async def test_the_sources_of_a_run_are_listed_in_the_order_of_its_results(db, engines):
    """A run writes all its sources within one second: the list follows the rank of the results,
    not the random code that broke the tie of equal times."""
    urls = [f"https://{letter}.example/" for letter in "abcdefgh"]
    engines(
        FinderStub(hits(*urls)),
        FetchStub(pages={url: FetchOutcome(content=f"# {url}") for url in urls}),
    )
    _, area = await _area()

    await run_area_search(area, "q")

    listed = await source_document_crud.source_document_list_by_area(area)
    assert [page.url for _, page in listed] == urls
