"""CRUD of ``web_search_result`` — the results of a run: the link between a run and a page."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_scope
from src.core.utils.date import utc_now
from src.modules.web_search.constants import SUMMARY_MAX
from src.modules.web_search.crud.writing import cut, insert_for, writing
from src.modules.web_search.models.page import WebSearchPage
from src.modules.web_search.models.result import WebSearchResult


async def result_add(
    *,
    search_code: str,
    page_code: str,
    rank: int,
    score: float | None = None,
    summary: str | None = None,
    meta: dict[str, Any] | None = None,
    session: AsyncSession | None = None,
) -> None:
    """A line of the run's results; a page met twice in one run keeps its first line.
    ``session`` — the caller's write transaction, shared with the line's page."""
    async with writing(session) as s:
        statement = (
            insert_for(s)(WebSearchResult)
            .values(
                search_code=search_code,
                page_code=page_code,
                rank=rank,
                score=score,
                summary=cut(summary, SUMMARY_MAX),
                meta=meta,
                created_at=utc_now(),
            )
            .on_conflict_do_nothing(index_elements=["search_code", "page_code"])
        )
        await s.execute(statement)


async def result_list_by_search(search_code: str) -> list[tuple[WebSearchResult, WebSearchPage]]:
    """A run's results with the page of each line, by rank."""
    statement = (
        select(WebSearchResult, WebSearchPage)
        .join(WebSearchPage, WebSearchResult.page_code == WebSearchPage.code)
        .where(WebSearchResult.search_code == search_code)
        .order_by(WebSearchResult.rank, WebSearchResult.id)
    )
    async with session_scope() as s:
        return [(result, page) for result, page in (await s.execute(statement)).all()]


async def result_page_list_by_search(
    search_code: str, *, statuses: tuple[str, ...]
) -> list[WebSearchPage]:
    """The live pages of a run's results that stand in one of ``statuses``, by rank."""
    statement = (
        select(WebSearchPage)
        .join(WebSearchResult, WebSearchResult.page_code == WebSearchPage.code)
        .where(
            WebSearchResult.search_code == search_code,
            WebSearchPage.status.in_(statuses),
            WebSearchPage.deleted_at.is_(None),
        )
        .order_by(WebSearchResult.rank, WebSearchResult.id)
    )
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


__all__ = ["result_add", "result_list_by_search", "result_page_list_by_search"]
