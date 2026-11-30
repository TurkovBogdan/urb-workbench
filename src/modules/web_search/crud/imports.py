"""Runs, pages and result lines another installation kept — written as they were: the data
migration's write (``data_migration``).

An import moves data rather than searching: nothing here calls an engine, and what lands is
settled — a run closed in ``done`` or ``error``, a page ``done`` with its material or ``error``
without it, with the one attempt that says how it went. A run waiting in ``pending`` or a page in
``processing`` would wake the reaper and the retry task, and they would fetch again through paid
engines what the other installation fetched already; so any other status is refused.

What is here stays: a run whose code is taken, a page whose canonical url is here, a result line
whose run and page are paired already — none is written over, deleted rows included. A page is
found by its url the way ``page_upsert`` finds it; the code it brings is a wish — a different page
holding that code gives the new one a free code, and the caller learns where every page landed.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import write_scope
from src.core.utils.hashing import text_hash
from src.modules.web_search.constants import (
    ERROR_TEXT_MAX,
    FETCH_ERRORS,
    HOST_MAX,
    STATUS_DONE,
    STATUS_ERROR,
    TITLE_MAX,
)
from src.modules.web_search.crud.writing import cut, free_code
from src.modules.web_search.models import (
    WebSearch,
    WebSearchPage,
    WebSearchPageBody,
    WebSearchPageFetch,
    WebSearchResult,
)
from src.modules.web_search.urls import canonical_url, host_of, page_type, url_hash

SETTLED_STATUSES = (STATUS_DONE, STATUS_ERROR)


@dataclass(frozen=True)
class SearchImport:
    """A run as another installation kept it: its code here, closed."""

    code: str
    search_engine: str
    fetch_route: str | None
    status: str
    status_at: datetime
    query: str
    params: Any
    error_text: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class AttemptImport:
    """The one attempt an imported page carries: its engine and how it ended."""

    fetch_engine: str
    error: str | None
    error_text: str | None
    finished_at: datetime


@dataclass(frozen=True)
class PageImport:
    """A page as another installation kept it. ``code`` is the code it asks for; ``body`` — its
    material, ``None`` when it has none."""

    code: str
    url: str
    title: str | None
    status: str
    status_at: datetime
    body: str | None
    fetched_at: datetime | None
    created_at: datetime
    updated_at: datetime
    attempt: AttemptImport


@dataclass(frozen=True)
class PageLanding:
    """Where an imported page landed: the code of its page here, and whether the import made it.
    ``code`` ``None`` — the url names no page."""

    code: str | None
    created: bool


@dataclass(frozen=True)
class ResultImport:
    """A line of a run's results, with the codes of its run and page here."""

    search_code: str
    page_code: str
    rank: int
    score: float | None
    summary: str | None
    meta: Any
    created_at: datetime


@dataclass(frozen=True)
class ResultsLanded:
    """What became of result lines: written, paired here already, or without their run or page."""

    added: int
    existing: int
    missing: int


def _settled(status: str, what: str) -> None:
    if status not in SETTLED_STATUSES:
        raise ValueError(
            f"{what} is imported in {status!r}; an import lands only {', '.join(SETTLED_STATUSES)} "
            "— a waiting row would wake the reaper and the retry task."
        )


def _whole(page: PageImport) -> None:
    """A page with material is ``done`` and one without is ``error``, and its attempt speaks the
    module's vocabulary — the rest of the module reads a page by these."""
    _settled(page.status, f"Page {page.code}")
    has_material = page.body is not None
    if has_material != (page.status == STATUS_DONE):
        raise ValueError(
            f"Page {page.code} is imported in {page.status!r} "
            f"{'with' if has_material else 'without'} material: material is what makes a page done."
        )
    if page.attempt.error is not None and page.attempt.error not in FETCH_ERRORS:
        raise ValueError(f"Page {page.code}: {page.attempt.error!r} is not a fetch error code.")


async def search_import_many(searches: Sequence[SearchImport]) -> list[str]:
    """Write the runs whose code is free here, deleted rows included; the codes written."""
    for search in searches:
        _settled(search.status, f"Run {search.code}")
    codes = [search.code for search in searches]
    async with write_scope() as s:
        taken = set(await s.scalars(select(WebSearch.code).where(WebSearch.code.in_(codes))))
        fresh: list[dict[str, Any]] = []
        for search in searches:
            if search.code in taken:
                continue
            taken.add(search.code)
            fresh.append(
                {
                    "code": search.code,
                    "search_engine": search.search_engine,
                    "fetch_route": search.fetch_route,
                    "status": search.status,
                    "status_at": search.status_at,
                    "query": search.query,
                    "params": search.params,
                    "error_status": None,
                    "error_text": cut(search.error_text, ERROR_TEXT_MAX),
                    "created_at": search.created_at,
                    "updated_at": search.updated_at,
                }
            )
        if fresh:
            await s.execute(insert(WebSearch), fresh)
    return [row["code"] for row in fresh]


async def page_import_many(pages: Sequence[PageImport]) -> list[PageLanding]:
    """Write the pages whose canonical url is not here yet — each with its material and its
    attempt, all in one transaction; where every page landed, in their order."""
    for page in pages:
        _whole(page)
    canonicals = [_page_url(page.url) for page in pages]
    keys = [url_hash(canonical) if canonical else None for canonical in canonicals]
    wanted = [page.code for page in pages]
    async with write_scope() as s:
        found = await s.execute(
            select(WebSearchPage.url_hash, WebSearchPage.code).where(
                WebSearchPage.url_hash.in_({key for key in keys if key})
            )
        )
        here: dict[str, str] = dict(found.all())
        taken = set(
            await s.scalars(select(WebSearchPage.code).where(WebSearchPage.code.in_(wanted)))
        )
        landings: list[PageLanding] = []
        rows: list[dict[str, Any]] = []
        bodies: list[dict[str, Any]] = []
        attempts: list[dict[str, Any]] = []
        for page, canonical, key in zip(pages, canonicals, keys, strict=True):
            if canonical is None or key is None:
                landings.append(PageLanding(code=None, created=False))
                continue
            if key in here:
                landings.append(PageLanding(code=here[key], created=False))
                continue
            code = page.code if page.code not in taken else await _code_free_of(s, taken)
            taken.add(code)
            here[key] = code
            rows.append(_page_row(page, code, canonical, key))
            if page.body is not None:
                bodies.append({"page_code": code, "body": page.body})
            attempts.append(_attempt_row(page.attempt, code))
            landings.append(PageLanding(code=code, created=True))
        # The page, its text, its attempt — the order every write over the three keeps
        # (``crud.fetching``): on PostgreSQL two transactions taking them the other way round
        # would deadlock.
        if rows:
            await s.execute(insert(WebSearchPage), rows)
        if bodies:
            await s.execute(insert(WebSearchPageBody), bodies)
        if attempts:
            await s.execute(insert(WebSearchPageFetch), attempts)
    return landings


async def result_import_many(lines: Sequence[ResultImport]) -> ResultsLanded:
    """Write the result lines whose run and page are here and not paired yet."""
    named_runs = {line.search_code for line in lines}
    named_pages = {line.page_code for line in lines}
    async with write_scope() as s:
        runs = set(await s.scalars(select(WebSearch.code).where(WebSearch.code.in_(named_runs))))
        pages = set(
            await s.scalars(select(WebSearchPage.code).where(WebSearchPage.code.in_(named_pages)))
        )
        found = await s.execute(
            select(WebSearchResult.search_code, WebSearchResult.page_code).where(
                WebSearchResult.search_code.in_(runs)
            )
        )
        paired = {(search, page) for search, page in found.all()}
        fresh: list[dict[str, Any]] = []
        missing = 0
        for line in lines:
            if line.search_code not in runs or line.page_code not in pages:
                missing += 1
                continue
            pair = (line.search_code, line.page_code)
            if pair in paired:
                continue
            paired.add(pair)
            fresh.append(
                {
                    "search_code": line.search_code,
                    "page_code": line.page_code,
                    "rank": line.rank,
                    "score": line.score,
                    "summary": line.summary,
                    "meta": line.meta,
                    "created_at": line.created_at,
                }
            )
        if fresh:
            await s.execute(insert(WebSearchResult), fresh)
    paired_already = len(lines) - missing - len(fresh)
    return ResultsLanded(added=len(fresh), existing=paired_already, missing=missing)


def _page_url(url: str) -> str | None:
    """The canonical url a page here is kept under; ``None`` — the url names no page here: it has
    no canonical form, or its host is longer than the column takes, as no DNS name is."""
    canonical = canonical_url(url)
    if canonical is None or len(host_of(canonical)) > HOST_MAX:
        return None
    return canonical


async def _code_free_of(s: AsyncSession, chosen: set[str]) -> str:
    """A code free in the table and among the codes this batch has chosen but not written yet."""
    while True:
        code = await free_code(s, WebSearchPage)
        if code not in chosen:
            return code


def _page_row(page: PageImport, code: str, canonical: str, key: str) -> dict[str, Any]:
    body = page.body
    return {
        "code": code,
        "type": page_type(canonical),
        "url_hash": key,
        "url": canonical,
        "host": host_of(canonical),
        "status": page.status,
        "status_at": page.status_at,
        "title": cut(page.title, TITLE_MAX),
        "body_hash": None if body is None else text_hash(body),
        "body_size": None if body is None else len(body),
        # A fetch that brought a text counts it as the first revision (``page_store_material``).
        "revision": 0 if body is None else 1,
        "fetched_at": page.fetched_at,
        "created_at": page.created_at,
        "updated_at": page.updated_at,
    }


def _attempt_row(attempt: AttemptImport, page_code: str) -> dict[str, Any]:
    return {
        "page_code": page_code,
        "fetch_engine": attempt.fetch_engine,
        "fetch_access_id": None,
        "retry": 0,
        "error": attempt.error,
        "error_status": None,
        "error_text": cut(attempt.error_text, ERROR_TEXT_MAX),
        "finished_at": attempt.finished_at,
        "created_at": attempt.finished_at,
    }


__all__ = [
    "SETTLED_STATUSES",
    "AttemptImport",
    "PageImport",
    "PageLanding",
    "ResultImport",
    "ResultsLanded",
    "SearchImport",
    "page_import_many",
    "result_import_many",
    "search_import_many",
]
