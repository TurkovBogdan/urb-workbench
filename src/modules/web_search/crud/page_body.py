"""CRUD of ``web_search_page_body`` — the texts of pages, read here. The text is written together
with the page's state and its attempt, in ``crud.fetching``."""

from __future__ import annotations

from sqlalchemy import select

from src.core.database import session_scope
from src.modules.web_search.models.page_body import WebSearchPageBody


async def page_body_get(page_code: str) -> str | None:
    """The text of a page; ``None`` — it has no material."""
    statement = select(WebSearchPageBody.body).where(WebSearchPageBody.page_code == page_code)
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def page_body_get_many(page_codes: list[str]) -> dict[str, str]:
    """The texts of the pages that have material, by page code."""
    if not page_codes:
        return {}
    statement = select(WebSearchPageBody.page_code, WebSearchPageBody.body).where(
        WebSearchPageBody.page_code.in_(page_codes)
    )
    async with session_scope() as s:
        return {code: body for code, body in (await s.execute(statement)).all()}


__all__ = ["page_body_get", "page_body_get_many"]
