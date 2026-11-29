"""CRUD of ``web_search_page_fetch`` — the fetch log: opening attempts and reading them.

An attempt is closed together with the page's state, in ``crud.fetching``; so is the first
attempt of a claim, which goes in one transaction with taking the page into ``processing``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_scope
from src.core.utils.date import utc_now
from src.modules.web_search.crud.writing import writing
from src.modules.web_search.models.page_fetch import WebSearchPageFetch


async def page_fetch_open_many(
    page_codes: list[str],
    *,
    fetch_engine: str,
    access_id: int | None,
    retry_of: Mapping[str, int] | None = None,
    at: datetime | None = None,
    session: AsyncSession | None = None,
) -> dict[str, int]:
    """Open an attempt on each page, in the round ``retry_of`` names (0 when it names none);
    ``{page code: attempt id}``.

    Without ``session`` — the fallback's turn on pages this run already holds in ``processing``;
    with it — the claim's first attempt, in the claim's transaction.
    """
    if not page_codes:
        return {}
    rounds = retry_of or {}
    opened_at = at or utc_now()
    statement = (
        insert(WebSearchPageFetch)
        .values(
            [
                {
                    "page_code": code,
                    "fetch_engine": fetch_engine,
                    "fetch_access_id": access_id,
                    "retry": rounds.get(code, 0),
                    "created_at": opened_at,
                }
                for code in page_codes
            ]
        )
        .returning(WebSearchPageFetch.page_code, WebSearchPageFetch.id)
    )
    async with writing(session) as s:
        return {code: attempt for code, attempt in (await s.execute(statement)).all()}


async def page_fetch_list_by_page(page_code: str) -> list[WebSearchPageFetch]:
    """Every attempt of a page, the newest first."""
    statement = (
        select(WebSearchPageFetch)
        .where(WebSearchPageFetch.page_code == page_code)
        .order_by(WebSearchPageFetch.id.desc())
    )
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def page_fetch_last_by_page_codes(page_codes: list[str]) -> dict[str, WebSearchPageFetch]:
    """The last attempt of each page that has one, by page code."""
    if not page_codes:
        return {}
    newest = (
        select(func.max(WebSearchPageFetch.id))
        .where(WebSearchPageFetch.page_code.in_(page_codes))
        .group_by(WebSearchPageFetch.page_code)
    )
    statement = select(WebSearchPageFetch).where(WebSearchPageFetch.id.in_(newest))
    async with session_scope() as s:
        return {row.page_code: row for row in (await s.execute(statement)).scalars().all()}


__all__ = ["page_fetch_last_by_page_codes", "page_fetch_list_by_page", "page_fetch_open_many"]
