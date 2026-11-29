"""Fetching the material again: by pages, the requested sources set by their page with the verdict
dropped, the neighbours on the page only lifted out of ``error``; the archive first — a page that
holds its text is not downloaded again; no ready route — a refusal before the network and before
any state changes."""

from __future__ import annotations

import pytest

from src.modules.research.constants import DOC_ERROR, DOC_FILTERED, DOC_KEPT, DOC_PENDING
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.services.refetch import plan_unfetched, refetch_sources
from src.modules.web_search.crud import page_body as page_body_crud
from src.modules.web_search.errors import FetchRouteUnavailableError
from src.modules.web_search.providers.base import FetchOutcome

from tests.modules.research.conftest import FetchStub, page_done, page_failed

pytestmark = pytest.mark.db

URL = "https://example.test/doc"


async def _source_on(page_code: str, *, status: str) -> str:
    research = await research_crud.research_create(title="R")
    area = await area_crud.area_create(research_code=research.code, title="A")
    search = await source_query_crud.source_query_create(area_code=area.code, search_code="S000000005", query="q")
    return (
        await source_document_crud.source_document_create(query_code=search.code, page_code=page_code, status=status)
    ).code


async def _state(code: str):
    doc, page = await source_document_crud.source_document_get(code, include_deleted=True)
    return doc, page


async def test_a_page_that_comes_revives_the_source_and_its_neighbours(db, engines):
    engines(fetcher=FetchStub(pages={URL: FetchOutcome(content="# material")}))
    page = await page_failed(URL)
    asked = await _source_on(page.code, status=DOC_ERROR)
    neighbour = await _source_on(page.code, status=DOC_ERROR)
    reviewed = await _source_on(page.code, status=DOC_KEPT)

    rows = await refetch_sources([await _state(asked)])

    assert [(doc.code, doc.status) for doc, _ in rows] == [(asked, DOC_PENDING)]
    assert (await _state(neighbour))[0].status == DOC_PENDING
    assert (await _state(reviewed))[0].status == DOC_KEPT


async def test_a_reviewed_source_refreshed_by_its_code_loses_the_verdict_but_keeps_the_review(db, engines):
    _, fetcher = engines(fetcher=FetchStub(pages={URL: FetchOutcome(content="# new")}))
    page = await page_done(URL, "# old")
    code = await _source_on(page.code, status=DOC_PENDING)
    await source_document_crud.source_document_review(code, status=DOC_FILTERED, relevance=3, note="слабо")

    [(doc, _)] = await refetch_sources([await _state(code)], refresh=True)

    assert (doc.status, doc.relevance, doc.note) == (DOC_PENDING, 3, "слабо")
    assert fetcher.seen == [URL]
    assert await page_body_crud.page_body_get(page.code) == "# new"


async def test_a_page_that_holds_its_text_is_taken_from_the_archive_without_a_route(db, engines):
    """The source is a snapshot of its search; web_search may have fetched the page by itself
    since. Its text is taken as it is — no download, so no route is asked for at all."""
    _, fetcher = engines(fetcher=FetchStub(ready=False))
    page = await page_done(URL, "# came with a retry")
    code = await _source_on(page.code, status=DOC_ERROR)

    [(doc, _)] = await refetch_sources([await _state(code)])

    assert doc.status == DOC_PENDING
    assert fetcher.batches == []


async def test_only_the_pages_without_a_text_go_to_the_network(db, engines):
    missing = "https://example.test/missing"
    _, fetcher = engines(fetcher=FetchStub(pages={missing: FetchOutcome(content="# now")}))
    came = await _source_on((await page_done(URL)).code, status=DOC_ERROR)
    lacking = await _source_on((await page_failed(missing)).code, status=DOC_ERROR)

    rows = await refetch_sources([await _state(came), await _state(lacking)])

    assert {doc.code: doc.status for doc, _ in rows} == {came: DOC_PENDING, lacking: DOC_PENDING}
    assert fetcher.seen == [missing]


async def test_a_page_that_fails_again_leaves_the_source_in_error(db, engines):
    engines(fetcher=FetchStub())
    page = await page_failed(URL)
    code = await _source_on(page.code, status=DOC_ERROR)

    [(doc, _)] = await refetch_sources([await _state(code)])

    assert doc.status == DOC_ERROR


async def test_no_ready_route_is_refused_before_any_state_changes(db, engines):
    _, fetcher = engines(fetcher=FetchStub(ready=False))
    reviewed = await _source_on((await page_done(URL)).code, status=DOC_PENDING)
    await source_document_crud.source_document_review(reviewed, status=DOC_KEPT, relevance=9)
    broken = await _source_on((await page_failed("https://example.test/dead")).code, status=DOC_ERROR)

    with pytest.raises(FetchRouteUnavailableError):
        await refetch_sources([await _state(reviewed), await _state(broken)], refresh=True)

    assert [(await _state(code))[0].status for code in (reviewed, broken)] == [DOC_KEPT, DOC_ERROR]
    assert fetcher.batches == []


async def test_nothing_to_fetch_asks_no_route(db):
    assert await refetch_sources([]) == []


async def test_the_plan_folds_the_sources_to_their_pages(db):
    shared = await page_failed("https://example.test/shared")
    alone = await page_failed("https://example.test/alone")
    first = await _source_on(shared.code, status=DOC_ERROR)
    second = await _source_on(shared.code, status=DOC_ERROR)
    third = await _source_on(alone.code, status=DOC_ERROR)

    plan = plan_unfetched([await _state(code) for code in (first, second, third)])

    assert [(entry.document.code, entry.page.url, entry.sources) for entry in plan] == [
        (first, "https://example.test/shared", 2),
        (third, "https://example.test/alone", 1),
    ]
