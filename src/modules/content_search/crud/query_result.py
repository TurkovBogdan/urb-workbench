"""CRUD of the results of a run: the link between a run and a page."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.content_search.constants import SUMMARY_MAX
from src.modules.content_search.crud.common import cut, insert_for
from src.modules.content_search.models.page import ContentSearchPage
from src.modules.content_search.models.query_result import ContentSearchQueryResult


async def result_add(
    *,
    query_code: str,
    page_code: str,
    rank: int,
    score: float | None = None,
    summary: str | None = None,
    meta: dict[str, Any] | None = None,
) -> None:
    """A line of the run's results; a page met twice in one run keeps its first line."""
    async with write_scope() as s:
        statement = (
            insert_for(s)(ContentSearchQueryResult)
            .values(
                query_code=query_code,
                page_code=page_code,
                rank=rank,
                score=score,
                summary=cut(summary, SUMMARY_MAX),
                meta=meta,
                created_at=utc_now(),
            )
            .on_conflict_do_nothing(index_elements=["query_code", "page_code"])
        )
        await s.execute(statement)


async def results_with_pages(
    query_code: str,
) -> list[tuple[ContentSearchQueryResult, ContentSearchPage]]:
    """A run's results with the page of each line, by rank."""
    statement = (
        select(ContentSearchQueryResult, ContentSearchPage)
        .join(ContentSearchPage, ContentSearchQueryResult.page_code == ContentSearchPage.code)
        .where(ContentSearchQueryResult.query_code == query_code)
        .order_by(ContentSearchQueryResult.rank, ContentSearchQueryResult.id)
    )
    async with session_scope() as s:
        return [(result, page) for result, page in (await s.execute(statement)).all()]


async def result_pages(query_code: str, *, statuses: tuple[str, ...]) -> list[ContentSearchPage]:
    """The live pages of a run's results that stand in one of ``statuses``, by rank."""
    statement = (
        select(ContentSearchPage)
        .join(ContentSearchQueryResult, ContentSearchQueryResult.page_code == ContentSearchPage.code)
        .where(
            ContentSearchQueryResult.query_code == query_code,
            ContentSearchPage.status.in_(statuses),
            ContentSearchPage.deleted_at.is_(None),
        )
        .order_by(ContentSearchQueryResult.rank, ContentSearchQueryResult.id)
    )
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


__all__ = ["result_add", "result_pages", "results_with_pages"]
