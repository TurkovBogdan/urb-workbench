"""Searches and sources: the chain read from the parent, the review, and how a source's state
follows its page — revived across researches, reset for the sources asked for."""

from __future__ import annotations

import pytest
from sqlalchemy import update

from src.core.database import write_scope
from src.modules.research.constants import DOC_ERROR, DOC_FILTERED, DOC_KEPT, DOC_PENDING
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.errors import SOURCE_NO_CONTENT, ResearchRuleError
from src.modules.research.models import ResearchSourceDocument

from tests.modules.research.conftest import MISSING, page_done, page_failed, tree

pytestmark = pytest.mark.db


async def _source_on(page_code: str, *, status: str) -> str:
    """A source in ``status`` on the page, under a research and an area of its own."""
    research = await research_crud.research_create(title="R")
    area = await area_crud.area_create(research_code=research.code, title="A")
    search = await source_query_crud.source_query_create(area_code=area.code, search_code="S000000003", query="q")
    source = await source_document_crud.source_document_create(
        query_code=search.code, page_code=page_code, status=status
    )
    return source.code


async def _status_of(code: str) -> str:
    found = await source_document_crud.source_document_get(code, include_deleted=True)
    assert found is not None
    return found[0].status


async def test_a_search_and_a_source_take_their_chain_from_the_parent(db):
    branch = await tree()

    search = await source_query_crud.source_query_get(branch["query"])
    doc, page = await source_document_crud.source_document_get(branch["document"])

    assert (search.research_code, search.area_code) == (branch["research"], branch["area"])
    assert (doc.research_code, doc.area_code, doc.query_code) == (
        branch["research"],
        branch["area"],
        branch["query"],
    )
    assert (page.code, page.title, doc.summary, doc.status) == (branch["page"], "Страница", "snip", DOC_PENDING)


async def test_the_page_may_be_gone_and_the_source_still_reads(db):
    branch = await tree()
    gone = await source_document_crud.source_document_create(query_code=branch["query"], page_code=MISSING)

    doc, page = await source_document_crud.source_document_get(gone.code)

    assert doc.code == gone.code and page is None


async def test_a_review_may_be_passed_again_and_keeps_the_note_when_none_is_given(db):
    page = await page_done("https://example.test/alive")
    code = await _source_on(page.code, status=DOC_PENDING)

    await source_document_crud.source_document_review(code, status=DOC_FILTERED, relevance=2, note="дубль")
    again = await source_document_crud.source_document_review(code, status=DOC_KEPT, relevance=8)

    assert (again.status, again.relevance, again.note) == (DOC_KEPT, 8, "дубль")


@pytest.mark.parametrize("status", [DOC_ERROR, DOC_PENDING], ids=["error", "pending_from_before"])
async def test_a_review_of_a_source_without_content_is_refused_and_writes_nothing(db, status):
    """No text — nothing to judge. A ``pending`` over a page without one comes from before a
    search checked for the text; it is refused the same way."""
    page = await page_failed("https://example.test/dead")
    code = await _source_on(page.code, status=status)

    with pytest.raises(ResearchRuleError) as refused:
        await source_document_crud.source_document_review(code, status=DOC_KEPT, relevance=9, note="вслепую")

    assert refused.value.code == SOURCE_NO_CONTENT
    assert refused.value.params == {"code": f"RESEARCH_SOURCE@{code}"}
    doc, _ = await source_document_crud.source_document_get(code)
    assert (doc.status, doc.relevance, doc.note) == (status, None, "")


async def test_an_error_source_is_refused_a_review_even_when_its_page_came_since(db):
    """The search is a snapshot: web_search fetched the page by itself after it, but the source
    moves on only with a refetch — and a review waits for it."""
    page = await page_done("https://example.test/came-later")
    code = await _source_on(page.code, status=DOC_ERROR)

    with pytest.raises(ResearchRuleError) as refused:
        await source_document_crud.source_document_review(code, status=DOC_KEPT, relevance=9)

    assert refused.value.code == SOURCE_NO_CONTENT
    assert await _status_of(code) == DOC_ERROR


async def test_a_source_whose_page_is_gone_is_refused_a_review_too(db):
    branch = await tree()
    gone = await source_document_crud.source_document_create(query_code=branch["query"], page_code=MISSING)

    with pytest.raises(ResearchRuleError) as refused:
        await source_document_crud.source_document_review(gone.code, status=DOC_FILTERED, relevance=1)

    assert refused.value.code == SOURCE_NO_CONTENT


async def test_the_sources_without_material_are_the_error_ones_and_those_whose_page_has_no_text(db):
    branch = await tree()
    research, query = branch["research"], branch["query"]

    async def source(page_code: str, status: str) -> str:
        return (
            await source_document_crud.source_document_create(query_code=query, page_code=page_code, status=status)
        ).code

    error_over_text = await source((await page_done("https://example.test/came-later")).code, DOC_ERROR)
    pending_without_text = await source((await page_failed("https://example.test/failed")).code, DOC_PENDING)
    page_gone = await source(MISSING, DOC_PENDING)

    listed = await source_document_crud.source_document_list_by_research(research, without_material=True)

    assert {doc.code for doc, _ in listed} == {error_over_text, pending_without_text, page_gone}
    assert branch["document"] not in {doc.code for doc, _ in listed}


@pytest.mark.parametrize(("status", "relevance"), [("pending", 5), ("error", 5), ("kept", 0), ("kept", 11)])
async def test_a_review_outside_the_verdicts_or_the_scale_is_refused_and_writes_nothing(db, status, relevance):
    page = await page_done("https://example.test/ok")
    code = await _source_on(page.code, status=DOC_PENDING)

    with pytest.raises(ValueError):
        await source_document_crud.source_document_review(code, status=status, relevance=relevance)

    assert await _status_of(code) == DOC_PENDING


async def test_a_review_of_a_missing_or_deleted_source_is_none(db):
    branch = await tree()
    await research_crud.research_delete(branch["research"])

    assert await source_document_crud.source_document_review(MISSING, status=DOC_KEPT, relevance=5) is None
    assert await source_document_crud.source_document_review(branch["document"], status=DOC_KEPT, relevance=5) is None


async def test_revive_lifts_error_from_every_source_of_a_page_that_came(db):
    page = await page_done("https://shared.example/doc")
    first = await _source_on(page.code, status=DOC_ERROR)
    second = await _source_on(page.code, status=DOC_ERROR)

    await source_document_crud.source_document_revive_by_pages([page.code])

    assert [await _status_of(first), await _status_of(second)] == [DOC_PENDING, DOC_PENDING]


async def test_revive_leaves_the_reviewed_sources_and_the_pages_without_material(db):
    done = await page_done("https://shared.example/reviewed")
    dead = await page_failed("https://shared.example/dead")
    kept = await _source_on(done.code, status=DOC_KEPT)
    filtered = await _source_on(done.code, status=DOC_FILTERED)
    broken = await _source_on(dead.code, status=DOC_ERROR)

    await source_document_crud.source_document_revive_by_pages([done.code, dead.code])

    assert [await _status_of(code) for code in (kept, filtered, broken)] == [DOC_KEPT, DOC_FILTERED, DOC_ERROR]


async def test_reset_sets_the_asked_sources_by_their_pages_and_drops_the_verdict(db):
    done = await page_done("https://example.test/came")
    dead = await page_failed("https://example.test/dead")
    came = await _source_on(done.code, status=DOC_KEPT)
    lost = await _source_on(dead.code, status=DOC_FILTERED)
    untouched = await _source_on(done.code, status=DOC_KEPT)
    await source_document_crud.source_document_review(came, status=DOC_KEPT, relevance=7, note="ключевой")

    await source_document_crud.source_document_reset_by_codes([came, lost])

    doc, _ = await source_document_crud.source_document_get(came)
    assert (doc.status, doc.relevance, doc.note) == (DOC_PENDING, 7, "ключевой")
    assert await _status_of(lost) == DOC_ERROR
    assert await _status_of(untouched) == DOC_KEPT


async def test_reset_leaves_a_source_in_the_trash_alone(db):
    """A source that went to the trash while its page was being fetched keeps its verdict: nobody
    would see it drop, and the caller answers the source as gone."""
    branch = await tree()
    await source_document_crud.source_document_review(branch["document"], status=DOC_KEPT, relevance=7, note="ключевой")
    await research_crud.research_delete(branch["research"])

    await source_document_crud.source_document_reset_by_codes([branch["document"]])

    doc, _ = await source_document_crud.source_document_get(branch["document"], include_deleted=True)
    assert (doc.status, doc.relevance, doc.note) == (DOC_KEPT, 7, "ключевой")


async def test_empty_inputs_touch_nothing(db):
    assert await source_document_crud.source_document_list_by_codes([]) == []
    assert await source_document_crud.sources_any([]) == []
    await source_document_crud.source_document_revive_by_pages([])
    await source_document_crud.source_document_reset_by_codes([])


async def test_the_lists_go_by_level_and_by_state(db):
    branch = await tree()
    other = await page_failed("https://example.test/other")
    broken = await source_document_crud.source_document_create(
        query_code=branch["query"], page_code=other.code, status=DOC_ERROR
    )

    for listed in (
        await source_document_crud.source_document_list_by_query(branch["query"]),
        await source_document_crud.source_document_list_by_area(branch["area"]),
        await source_document_crud.source_document_list_by_research(branch["research"]),
    ):
        # Both were made within one second: the tie is broken by the code, not by the order made.
        assert {doc.code for doc, _ in listed} == {branch["document"], broken.code}
    errors = await source_document_crud.source_document_list_by_research(branch["research"], status=DOC_ERROR)
    assert [doc.code for doc, _ in errors] == [broken.code]


async def test_the_material_for_the_deep_search_comes_from_the_pages(db):
    branch = await tree()
    without = await page_failed("https://example.test/none")
    await source_document_crud.source_document_create(query_code=branch["query"], page_code=without.code)

    material = await source_document_crud.source_material_by_research(branch["research"])

    assert material == [(branch["document"], "# material")]


async def test_a_source_without_material_still_brings_its_snippet_and_note_to_the_search(db):
    """A verdict passed blind before the review asked for a text — such sources come with the data
    of urb-research — still brings its note."""
    branch = await tree()
    without = await page_failed("https://example.test/none")
    source = await source_document_crud.source_document_create(
        query_code=branch["query"], page_code=without.code, summary="сниппет"
    )
    async with write_scope() as s:
        await s.execute(
            update(ResearchSourceDocument)
            .where(ResearchSourceDocument.code == source.code)
            .values(status=DOC_FILTERED, relevance=1, note="мимо")
        )

    texts = dict(
        (text, research) for research, text in await source_document_crud.source_search_texts()
    )

    assert texts == {"snip\n# material": branch["research"], "сниппет\nмимо": branch["research"]}
