"""CRUD of runs, pages, results and attempts: dedup, the status machine, the material, the reaper."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.core.utils.hashing import text_hash
from src.modules.content_search.constants import (
    ABANDONED,
    BLOCKED,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
    SUMMARY_MAX,
    TITLE_MAX,
)
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.crud import query as query_crud
from src.modules.content_search.crud import query_result as result_crud
from src.modules.content_search.models import ContentSearchPage, ContentSearchQuery


async def _claim(code: str, *, engine: str = "tavily", access: int | None = None) -> int:
    attempts = await page_crud.pages_claim(
        [code], from_statuses=(STATUS_PENDING, STATUS_ERROR, STATUS_DONE), fetch_engine=engine, access_id=access
    )
    return attempts[code]


@pytest.mark.db
async def test_a_url_found_twice_is_one_page_titled_by_the_first_find(db):
    first = await page_crud.page_upsert("http://Example.com/a#intro", title="First")
    second = await page_crud.page_upsert("https://example.com/a", title="Second")

    assert first.code == second.code
    assert second.title == "First"
    assert (second.url, second.host, second.type) == ("https://example.com/a", "example.com", "web")
    assert second.status == STATUS_PENDING and second.revision == 0


@pytest.mark.db
async def test_a_url_that_names_no_page_makes_no_row(db):
    assert await page_crud.page_upsert("mailto:someone@example.com") is None


@pytest.mark.db
async def test_a_deleted_page_found_again_comes_back(db):
    page = await page_crud.page_upsert("https://example.com/a")
    async with write_scope() as s:
        row = await s.get(ContentSearchPage, page.code)
        row.deleted_at = utc_now()

    again = await page_crud.page_upsert("https://example.com/a")

    assert again.code == page.code and again.deleted_at is None


@pytest.mark.db
async def test_a_long_title_is_cut_to_its_column(db):
    page = await page_crud.page_upsert("https://example.com/a", title="ж" * (TITLE_MAX + 10))

    assert len(page.title) == TITLE_MAX


@pytest.mark.db
async def test_a_claim_takes_only_the_pages_in_the_expected_statuses(db):
    pending = await page_crud.page_upsert("https://example.com/pending")
    busy = await page_crud.page_upsert("https://example.com/busy")
    await _claim(busy.code)

    taken = await page_crud.pages_claim(
        [pending.code, busy.code],
        from_statuses=(STATUS_PENDING, STATUS_ERROR),
        fetch_engine="simple_web_scraper",
        access_id=6,
    )

    # The page another run is fetching is not taken twice
    assert list(taken) == [pending.code]
    fetches = await page_crud.page_fetches(pending.code)
    assert [(f.fetch_engine, f.fetch_access_id, f.finished_at) for f in fetches] == [
        ("simple_web_scraper", 6, None)
    ]
    assert (await page_crud.page_get(pending.code)).status == STATUS_PROCESSING


@pytest.mark.db
async def test_material_makes_the_page_done_and_the_revision_counts_changes_only(db):
    page = await page_crud.page_upsert("https://example.com/a")

    attempt = await _claim(page.code)
    assert await page_crud.page_store_material(page.code, attempt_id=attempt, body="# One")
    done = await page_crud.page_get(page.code)
    assert (done.status, done.revision, done.body_hash, done.body_size) == (
        STATUS_DONE,
        1,
        text_hash("# One"),
        5,
    )
    assert await page_crud.page_body(page.code) == "# One"

    attempt = await _claim(page.code)
    await page_crud.page_store_material(page.code, attempt_id=attempt, body="# One")
    assert (await page_crud.page_get(page.code)).revision == 1

    attempt = await _claim(page.code)
    await page_crud.page_store_material(page.code, attempt_id=attempt, body="# Two")
    assert (await page_crud.page_get(page.code)).revision == 2
    assert await page_crud.page_body(page.code) == "# Two"
    assert all(f.finished_at is not None and f.error is None for f in await page_crud.page_fetches(page.code))


@pytest.mark.db
async def test_a_failed_attempt_settles_the_page_by_its_material(db):
    fresh = await page_crud.page_upsert("https://example.com/fresh")
    known = await page_crud.page_upsert("https://example.com/known")
    attempt = await _claim(known.code)
    await page_crud.page_store_material(known.code, attempt_id=attempt, body="text")

    for page in (fresh, known):
        attempt = await _claim(page.code)
        await page_crud.page_close_failure(
            page.code, attempt_id=attempt, error=BLOCKED, error_status=403, error_text="wall", settle=True
        )

    # A failed repeat over a page with material keeps it done
    assert (await page_crud.page_get(fresh.code)).status == STATUS_ERROR
    assert (await page_crud.page_get(known.code)).status == STATUS_DONE
    last = (await page_crud.last_fetches([fresh.code]))[fresh.code]
    assert (last.error, last.error_status, last.error_text) == (BLOCKED, 403, "wall")


@pytest.mark.db
async def test_a_failure_left_to_the_fallback_keeps_the_page_in_processing(db):
    page = await page_crud.page_upsert("https://example.com/a")
    attempt = await _claim(page.code)

    await page_crud.page_close_failure(
        page.code, attempt_id=attempt, error=BLOCKED, error_status=None, error_text=None, settle=False
    )
    second = await page_crud.attempts_open([page.code], fetch_engine="simple_web_scraper", access_id=6)

    assert (await page_crud.page_get(page.code)).status == STATUS_PROCESSING
    assert len(await page_crud.page_fetches(page.code)) == 2 and page.code in second


@pytest.mark.db
async def test_a_late_answer_does_not_rewrite_a_page_the_reaper_closed(db):
    page = await page_crud.page_upsert("https://example.com/a")
    attempt = await _claim(page.code)

    reaped = await page_crud.pages_reap(
        before=utc_now() + timedelta(seconds=1), reason="stale", retry_budget=0
    )
    stored = await page_crud.page_store_material(page.code, attempt_id=attempt, body="late")

    assert reaped == 1 and stored is False
    assert (await page_crud.page_get(page.code)).status == STATUS_ERROR
    assert await page_crud.page_body(page.code) is None
    last = (await page_crud.last_fetches([page.code]))[page.code]
    assert (last.error, last.error_text) == (ABANDONED, "stale")


@pytest.mark.db
async def test_the_reaper_leaves_fresh_pages_alone(db):
    page = await page_crud.page_upsert("https://example.com/a")
    await _claim(page.code)

    reaped = await page_crud.pages_reap(
        before=utc_now() - timedelta(minutes=15), reason="stale", retry_budget=1
    )
    assert reaped == 0
    assert (await page_crud.page_get(page.code)).status == STATUS_PROCESSING


@pytest.mark.db
async def test_a_result_line_is_kept_once_per_run_and_its_summary_is_cut(db):
    run = await query_crud.query_create(search_engine="tavily", fetch_route=None, query="q", params=None)
    page = await page_crud.page_upsert("https://example.com/a")

    await result_crud.result_add(query_code=run.code, page_code=page.code, rank=1, summary="s" * (SUMMARY_MAX + 5))
    await result_crud.result_add(query_code=run.code, page_code=page.code, rank=2, summary="again")

    pairs = await result_crud.results_with_pages(run.code)
    assert [(r.rank, len(r.summary), p.code) for r, p in pairs] == [(1, SUMMARY_MAX, page.code)]


@pytest.mark.db
async def test_empty_params_and_meta_are_sql_null(db):
    run = await query_crud.query_create(search_engine="tavily", fetch_route=None, query="q", params=None)

    async with session_scope() as s:
        is_null = await s.scalar(
            select(ContentSearchQuery.params.is_(None)).where(ContentSearchQuery.code == run.code)
        )

    assert is_null is True


@pytest.mark.db
async def test_a_run_moves_only_from_the_status_expected(db):
    run = await query_crud.query_create(search_engine="tavily", fetch_route=None, query="q", params={"max_results": 5})

    assert await query_crud.query_move(run.code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,))
    assert not await query_crud.query_move(run.code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,))
    assert await query_crud.query_move(
        run.code, to=STATUS_ERROR, expected=(STATUS_PROCESSING,), error_status=429, error_text="slow down"
    )
    row = await query_crud.query_get(run.code)
    assert (row.status, row.error_status, row.error_text) == (STATUS_ERROR, 429, "slow down")


@pytest.mark.db
async def test_a_slot_is_a_fresh_processing_run_of_its_engine(db):
    runs = [
        await query_crud.query_create(search_engine=engine, fetch_route=None, query="q", params=None)
        for engine in ("tavily", "tavily", "firecrawl")
    ]
    for run in runs:
        await query_crud.query_move(run.code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,))

    now = utc_now()
    assert await query_crud.query_busy_slots("tavily", since=now - timedelta(minutes=15)) == 2
    # A run older than the term is one the reaper is about to close: it holds no slot
    assert await query_crud.query_busy_slots("tavily", since=now + timedelta(seconds=1)) == 0


@pytest.mark.db
async def test_the_reaper_closes_a_run_by_how_long_its_status_stands(db):
    waiting = await query_crud.query_create(search_engine="tavily", fetch_route=None, query="q", params=None)

    assert await query_crud.queries_reap(
        status=STATUS_PENDING, before=utc_now() - timedelta(minutes=60), reason="stale"
    ) == 0
    assert await query_crud.queries_reap(
        status=STATUS_PENDING, before=utc_now() + timedelta(seconds=1), reason="stale"
    ) == 1

    row = await query_crud.query_get(waiting.code)
    assert (row.status, row.error_text) == (STATUS_ERROR, "stale")
