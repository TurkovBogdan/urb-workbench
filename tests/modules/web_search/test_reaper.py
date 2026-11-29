"""The reaper closes what a stopped process left half-way, by status and its age alone."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import update

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.web_search import settings
from src.modules.web_search.constants import (
    ABANDONED,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.web_search.crud import fetching as fetching_crud
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import page_fetch as page_fetch_crud
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.models import WebSearch, WebSearchPage
from src.modules.web_search.services.reaper import reap


async def _age(model, code: str, minutes: int) -> None:
    async with write_scope() as s:
        await s.execute(
            update(model)
            .where(model.code == code)
            .values(status_at=utc_now() - timedelta(minutes=minutes))
            .execution_options(synchronize_session=False)
        )


async def _run(status: str, minutes: int) -> str:
    run = await search_crud.search_create(search_engine="tavily", fetch_route=None, query="q", params=None)
    if status != STATUS_PENDING:
        await search_crud.search_move(run.code, to=status, expected=(STATUS_PENDING,))
    await _age(WebSearch, run.code, minutes)
    return run.code


@pytest.mark.db
async def test_runs_are_closed_by_how_long_their_status_stands(db):
    waiting_long = await _run(STATUS_PENDING, 61)
    waiting_in_a_queue = await _run(STATUS_PENDING, 30)
    working_long = await _run(STATUS_PROCESSING, 16)
    working = await _run(STATUS_PROCESSING, 5)

    report = await reap()

    assert (report.pending_runs, report.processing_runs) == (1, 1)
    statuses = {code: (await search_crud.search_get(code)).status for code in (
        waiting_long, waiting_in_a_queue, working_long, working
    )}
    # A run in a long queue for a slot is alive: the pending term is longer
    assert statuses == {
        waiting_long: STATUS_ERROR,
        waiting_in_a_queue: STATUS_PENDING,
        working_long: STATUS_ERROR,
        working: STATUS_PROCESSING,
    }
    assert "60 minutes" in (await search_crud.search_get(waiting_long)).error_text


async def _abandoned(url: str, *, retry: int) -> str:
    """A page left in ``processing`` by a dead process, in round ``retry``, past the term."""
    page = await page_crud.page_upsert(url)
    await fetching_crud.page_claim_many(
        [page.code],
        from_statuses=(STATUS_PENDING, STATUS_DONE),
        fetch_engine="tavily",
        access_id=None,
        retry_of={page.code: retry},
    )
    await _age(WebSearchPage, page.code, 16)
    return page.code


@pytest.mark.db
async def test_an_abandoned_page_keeps_its_material_and_gets_its_reason(db, monkeypatch):
    monkeypatch.setattr(settings, "fetch_retries", lambda: 1)
    known = await page_crud.page_upsert("https://example.com/known")
    claimed = await fetching_crud.page_claim_many(
        [known.code], from_statuses=(STATUS_PENDING,), fetch_engine="tavily", access_id=None
    )
    await fetching_crud.page_store_material(known.code, attempt_id=claimed[known.code], body="text")
    await _abandoned("https://example.com/known", retry=0)
    in_budget = await _abandoned("https://example.com/fresh", retry=0)
    last_round = await _abandoned("https://example.com/last", retry=1)

    report = await reap()

    assert report.pages == 3
    statuses = {
        code: (await page_crud.page_get(code)).status for code in (known.code, in_budget, last_round)
    }
    # A dead process is no fault of the page: within the budget it waits for a retry
    assert statuses == {known.code: STATUS_DONE, in_budget: STATUS_PENDING, last_round: STATUS_ERROR}
    last = await page_fetch_crud.page_fetch_last_by_page_codes([known.code, in_budget, last_round])
    assert {attempt.error for attempt in last.values()} == {ABANDONED}


@pytest.mark.pure
def test_the_module_registers_its_tasks_once():
    from fastapi import FastAPI

    from src.core.config import Config
    from src.core.scheduler.registry import get_registry
    from src.modules.web_search.module import WebSearchModule

    registry = get_registry()
    registry.clear()
    module = WebSearchModule()
    try:
        module.configure(FastAPI(), Config())
        module.configure(FastAPI(), Config())

        for code in ("reaper", "retry"):
            entry = registry.get("web_search", code)
            assert entry is not None and entry.schedule == "* * * * *"
        assert [e.code for e in registry.all() if e.module == "web_search"] == ["reaper", "retry"]
    finally:
        registry.clear()
