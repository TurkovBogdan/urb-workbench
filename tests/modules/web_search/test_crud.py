"""CRUD of runs, pages, results and attempts: dedup, the status machine, the material, the reaper,
the text filters of the lists."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import event, select

from src.core.database import get_engine, session_scope, write_scope
from src.core.utils.date import utc_now
from src.core.utils.hashing import text_hash
from src.modules.web_search.constants import (
    ABANDONED,
    BLOCKED,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
    SUMMARY_MAX,
    TITLE_MAX,
)
from src.modules.web_search.crud import fetching as fetching_crud
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import page_body as page_body_crud
from src.modules.web_search.crud import page_fetch as page_fetch_crud
from src.modules.web_search.crud import result as result_crud
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.models import WebSearch, WebSearchPage


async def _claim(code: str, *, engine: str = "tavily", access: int | None = None) -> int:
    attempts = await fetching_crud.page_claim_many(
        [code], from_statuses=(STATUS_PENDING, STATUS_ERROR, STATUS_DONE), fetch_engine=engine, access_id=access
    )
    return attempts[code]


async def _run(query: str = "q", *, engine: str = "tavily", params: dict | None = None) -> WebSearch:
    return await search_crud.search_create(search_engine=engine, fetch_route=None, query=query, params=params)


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
        row = await s.get(WebSearchPage, page.code)
        row.deleted_at = utc_now()

    again = await page_crud.page_upsert("https://example.com/a")

    assert again.code == page.code and again.deleted_at is None
    assert (await page_crud.page_get(page.code)).deleted_at is None


@pytest.mark.db
async def test_a_long_title_is_cut_to_its_column(db):
    page = await page_crud.page_upsert("https://example.com/a", title="ж" * (TITLE_MAX + 10))

    assert len(page.title) == TITLE_MAX


@pytest.mark.db
async def test_pages_and_result_lines_written_in_the_callers_transaction_go_back_with_it(db):
    run = await _run()

    with pytest.raises(RuntimeError):
        async with write_scope() as s:
            page = await page_crud.page_upsert("https://example.com/a", session=s)
            await result_crud.result_add(search_code=run.code, page_code=page.code, rank=1, session=s)
            raise RuntimeError("the run broke half-way")

    assert await page_crud.page_count() == 0
    assert await result_crud.result_list_by_search(run.code) == []


@pytest.mark.db
async def test_a_claim_takes_only_the_pages_in_the_expected_statuses(db):
    pending = await page_crud.page_upsert("https://example.com/pending")
    busy = await page_crud.page_upsert("https://example.com/busy")
    await _claim(busy.code)

    taken = await fetching_crud.page_claim_many(
        [pending.code, busy.code],
        from_statuses=(STATUS_PENDING, STATUS_ERROR),
        fetch_engine="simple_web_scraper",
        access_id=6,
    )

    # The page another run is fetching is not taken twice
    assert list(taken) == [pending.code]
    fetches = await page_fetch_crud.page_fetch_list_by_page(pending.code)
    assert [(f.fetch_engine, f.fetch_access_id, f.finished_at) for f in fetches] == [
        ("simple_web_scraper", 6, None)
    ]
    assert (await page_crud.page_get(pending.code)).status == STATUS_PROCESSING


@pytest.mark.db
async def test_material_makes_the_page_done_and_the_revision_counts_changes_only(db):
    page = await page_crud.page_upsert("https://example.com/a")

    attempt = await _claim(page.code)
    assert await fetching_crud.page_store_material(page.code, attempt_id=attempt, body="# One")
    done = await page_crud.page_get(page.code)
    assert (done.status, done.revision, done.body_hash, done.body_size) == (
        STATUS_DONE,
        1,
        text_hash("# One"),
        5,
    )
    assert await page_body_crud.page_body_get(page.code) == "# One"

    attempt = await _claim(page.code)
    await fetching_crud.page_store_material(page.code, attempt_id=attempt, body="# One")
    assert (await page_crud.page_get(page.code)).revision == 1

    attempt = await _claim(page.code)
    await fetching_crud.page_store_material(page.code, attempt_id=attempt, body="# Two")
    assert (await page_crud.page_get(page.code)).revision == 2
    assert await page_body_crud.page_body_get_many([page.code]) == {page.code: "# Two"}
    assert all(
        f.finished_at is not None and f.error is None
        for f in await page_fetch_crud.page_fetch_list_by_page(page.code)
    )


@pytest.mark.db
async def test_a_failed_attempt_settles_the_page_by_its_material(db):
    fresh = await page_crud.page_upsert("https://example.com/fresh")
    known = await page_crud.page_upsert("https://example.com/known")
    attempt = await _claim(known.code)
    await fetching_crud.page_store_material(known.code, attempt_id=attempt, body="text")

    for page in (fresh, known):
        attempt = await _claim(page.code)
        await fetching_crud.page_close_failure(
            page.code, attempt_id=attempt, error=BLOCKED, error_status=403, error_text="wall", settle=True
        )

    # A failed repeat over a page with material keeps it done
    assert (await page_crud.page_get(fresh.code)).status == STATUS_ERROR
    assert (await page_crud.page_get(known.code)).status == STATUS_DONE
    last = (await page_fetch_crud.page_fetch_last_by_page_codes([fresh.code]))[fresh.code]
    assert (last.error, last.error_status, last.error_text) == (BLOCKED, 403, "wall")


@pytest.mark.db
async def test_a_failure_left_to_the_fallback_keeps_the_page_in_processing(db):
    page = await page_crud.page_upsert("https://example.com/a")
    attempt = await _claim(page.code)

    await fetching_crud.page_close_failure(
        page.code, attempt_id=attempt, error=BLOCKED, error_status=None, error_text=None, settle=False
    )
    second = await page_fetch_crud.page_fetch_open_many(
        [page.code], fetch_engine="simple_web_scraper", access_id=6
    )

    assert (await page_crud.page_get(page.code)).status == STATUS_PROCESSING
    assert len(await page_fetch_crud.page_fetch_list_by_page(page.code)) == 2 and page.code in second


@pytest.mark.db
async def test_a_late_answer_does_not_rewrite_a_page_the_reaper_closed(db):
    page = await page_crud.page_upsert("https://example.com/a")
    attempt = await _claim(page.code)

    reaped = await fetching_crud.page_reap(
        before=utc_now() + timedelta(seconds=1), reason="stale", retry_budget=0
    )
    stored = await fetching_crud.page_store_material(page.code, attempt_id=attempt, body="late")

    assert reaped == 1 and stored is False
    assert (await page_crud.page_get(page.code)).status == STATUS_ERROR
    assert await page_body_crud.page_body_get(page.code) is None
    last = (await page_fetch_crud.page_fetch_last_by_page_codes([page.code]))[page.code]
    assert (last.error, last.error_text) == (ABANDONED, "stale")


@pytest.mark.db
async def test_the_reaper_leaves_fresh_pages_alone(db):
    page = await page_crud.page_upsert("https://example.com/a")
    await _claim(page.code)

    reaped = await fetching_crud.page_reap(
        before=utc_now() - timedelta(minutes=15), reason="stale", retry_budget=1
    )
    assert reaped == 0
    assert (await page_crud.page_get(page.code)).status == STATUS_PROCESSING


@pytest.mark.db
async def test_a_result_line_is_kept_once_per_run_and_its_summary_is_cut(db):
    run = await _run()
    page = await page_crud.page_upsert("https://example.com/a")

    await result_crud.result_add(search_code=run.code, page_code=page.code, rank=1, summary="s" * (SUMMARY_MAX + 5))
    await result_crud.result_add(search_code=run.code, page_code=page.code, rank=2, summary="again")

    pairs = await result_crud.result_list_by_search(run.code)
    assert [(r.rank, len(r.summary), p.code) for r, p in pairs] == [(1, SUMMARY_MAX, page.code)]


@pytest.mark.db
async def test_empty_params_and_meta_are_sql_null(db):
    run = await _run()

    async with session_scope() as s:
        is_null = await s.scalar(select(WebSearch.params.is_(None)).where(WebSearch.code == run.code))

    assert is_null is True


@pytest.mark.db
async def test_a_run_moves_only_from_the_status_expected(db):
    run = await _run(params={"max_results": 5})

    assert await search_crud.search_move(run.code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,))
    assert not await search_crud.search_move(run.code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,))
    assert await search_crud.search_move(
        run.code, to=STATUS_ERROR, expected=(STATUS_PROCESSING,), error_status=429, error_text="slow down"
    )
    row = await search_crud.search_get(run.code)
    assert (row.status, row.error_status, row.error_text) == (STATUS_ERROR, 429, "slow down")


@pytest.mark.db
async def test_a_slot_is_a_fresh_processing_run_of_its_engine(db):
    runs = [await _run(engine=engine) for engine in ("tavily", "tavily", "firecrawl")]
    for run in runs:
        await search_crud.search_move(run.code, to=STATUS_PROCESSING, expected=(STATUS_PENDING,))

    now = utc_now()
    assert await search_crud.search_count_busy_by_engine("tavily", since=now - timedelta(minutes=15)) == 2
    # A run older than the term is one the reaper is about to close: it holds no slot
    assert await search_crud.search_count_busy_by_engine("tavily", since=now + timedelta(seconds=1)) == 0


@pytest.mark.db
async def test_the_reaper_closes_a_run_by_how_long_its_status_stands(db):
    waiting = await _run()

    assert await search_crud.search_reap(
        status=STATUS_PENDING, before=utc_now() - timedelta(minutes=60), reason="stale"
    ) == 0
    assert await search_crud.search_reap(
        status=STATUS_PENDING, before=utc_now() + timedelta(seconds=1), reason="stale"
    ) == 1

    row = await search_crud.search_get(waiting.code)
    assert (row.status, row.error_text) == (STATUS_ERROR, "stale")


@pytest.mark.db
async def test_runs_by_codes_skip_the_deleted_unless_asked(db):
    live = await _run("live")
    gone = await _run("gone")
    async with write_scope() as s:
        (await s.get(WebSearch, gone.code)).deleted_at = utc_now()

    assert {r.code for r in await search_crud.search_list_by_codes([live.code, gone.code])} == {live.code}
    every = await search_crud.search_list_by_codes([live.code, gone.code], include_deleted=True)
    assert {r.code for r in every} == {live.code, gone.code}


# ── the text filters: the case folded in Python, the text taken as it is ──────


@pytest.mark.db
async def test_the_list_of_runs_finds_a_cyrillic_query_in_any_case(db):
    upper = await _run("Обзор РЫНКА солнечных панелей")
    await _run("weather in Belgrade")

    found = await search_crud.search_list(query="рынка")

    assert [r.code for r in found] == [upper.code]
    assert await search_crud.search_count(query="ОБЗОР") == 1


@pytest.mark.db
async def test_a_percent_and_an_underscore_in_the_filter_are_text_not_wildcards(db):
    literal = await _run("growth 100% in a_b testing")
    await _run("growth 100 in ab testing")

    assert [r.code for r in await search_crud.search_list(query="100%")] == [literal.code]
    assert [r.code for r in await search_crud.search_list(query="a_b")] == [literal.code]
    assert await search_crud.search_count(query="%") == 1


@pytest.mark.db
async def test_the_text_filter_sorts_and_pages_over_what_it_matched(db):
    runs = [await _run(f"Поиск номер {n}") for n in range(3)]
    await _run("unrelated")

    first = await search_crud.search_list(query="поиск", sort_by="query", sort_dir="asc", limit=2)
    rest = await search_crud.search_list(query="поиск", sort_by="query", sort_dir="asc", offset=2, limit=2)

    assert [r.query for r in first + rest] == [r.query for r in runs]
    assert await search_crud.search_count(query="ПОИСК") == 3


@pytest.mark.db
async def test_the_list_of_runs_with_a_filter_that_matches_nothing_is_empty(db):
    await _run("anything")

    assert await search_crud.search_list(query="ничего") == []
    assert await search_crud.search_count(query="ничего") == 0


@pytest.mark.db
async def test_the_list_of_pages_finds_a_cyrillic_url_in_any_case(db):
    cyrillic = await page_crud.page_upsert("https://example.com/Статья/Обзор")
    await page_crud.page_upsert("https://example.com/other")

    assert [p.code for p in await page_crud.page_list(query="статья/обзор")] == [cyrillic.code]
    assert await page_crud.page_count(query="СТАТЬЯ") == 1
    assert await page_crud.page_count(query="_") == 0


async def _seed_runs() -> None:
    for n in range(30):
        await _run(f"Поиск {n}")
    await _run("unrelated")


async def _seed_pages() -> None:
    for n in range(30):
        await page_crud.page_upsert(f"https://example.test/поиск/{n}")
    await page_crud.page_upsert("https://example.test/unrelated")


# A listing: how to fill it, its list and count, and the text column the filter reads.
_LISTINGS = {
    "runs": (_seed_runs, search_crud.search_list, search_crud.search_count, "query"),
    "pages": (_seed_pages, page_crud.page_list, page_crud.page_count, "url"),
}


@pytest.mark.db
@pytest.mark.parametrize("listing", list(_LISTINGS))
async def test_a_text_filter_sends_sql_one_page_of_codes_however_many_rows_match(db, listing):
    """A ``code IN (…)`` over every match binds a parameter per row, and a filter that matches most
    of the pages would pass the limit of one statement — 32 767 parameters in asyncpg. SQL gets the
    codes of the page shown, and the page keeps the order of the list without the filter."""
    seed, list_rows, count_rows, column = _LISTINGS[listing]
    await seed()
    everything = await list_rows(sort_by=column, sort_dir="asc", limit=100)
    matching = [row.code for row in everything if "поиск" in getattr(row, column).casefold()]
    bound: list[int] = []

    def remember(conn, cursor, statement, parameters, context, executemany):
        bound.append(len(parameters or ()))

    engine = get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", remember)
    try:
        page = await list_rows(query="ПОИСК", sort_by=column, sort_dir="asc", offset=20, limit=5)
        total = await count_rows(query="поиск")
    finally:
        event.remove(engine, "before_cursor_execute", remember)

    assert [row.code for row in page] == matching[20:25]
    assert total == 30
    assert max(bound) <= 5
