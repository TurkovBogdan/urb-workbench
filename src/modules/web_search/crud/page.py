"""CRUD of ``web_search_page`` — pages. Each function owns its session unless the caller passes
its transaction.

A page is found by its canonical url and created in ``pending``. What happens to it while it is
fetched — the claim, the outcome of an attempt, the reaper, the retry queue — touches its text and
its fetch log too, and lies in ``crud.fetching``.

The list filters the url text in Python, as the list of runs does (``crud.listing``).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.core.utils.hashing import text_hash
from src.modules.web_search.constants import STATUS_DONE, STATUS_ERROR, STATUS_PENDING, TITLE_MAX
from src.modules.web_search.crud.listing import codes_holding_text, rows_by_codes_in_order
from src.modules.web_search.crud.writing import cut, free_code, insert_for, writing
from src.modules.web_search.models.page import WebSearchPage
from src.modules.web_search.models.page_body import WebSearchPageBody
from src.modules.web_search.urls import canonical_url, host_of, page_type, url_hash

# The columns a list may be sorted by — a whitelist: an unknown key falls back to ``created_at``.
PAGE_SORT_COLUMNS = {
    "created_at": WebSearchPage.created_at,
    "status_at": WebSearchPage.status_at,
    "fetched_at": WebSearchPage.fetched_at,
    "status": WebSearchPage.status,
    "host": WebSearchPage.host,
    "url": WebSearchPage.url,
}

NO_SYNC = {"synchronize_session": False}


def settled_status(*, requeue: bool):
    """The status a finished turn leaves the page in. It keeps its material whatever the attempt
    said: ``done`` with a text; without one — ``pending`` to wait for a retry, or ``error``."""
    without_material = STATUS_PENDING if requeue else STATUS_ERROR
    return case((WebSearchPage.body_hash.is_(None), without_material), else_=STATUS_DONE)


async def page_upsert(
    url: str, *, title: str | None = None, session: AsyncSession | None = None
) -> WebSearchPage | None:
    """The page of ``url`` — found by its canonical form or created in ``pending``; ``None`` — the
    url names no page.

    The title is set on creation only: the first engine to find a page names it. A deleted page
    found again comes back to life. ``session`` — the caller's write transaction: the pages of a
    run's results are written together with the result lines.
    """
    canonical = canonical_url(url)
    if canonical is None:
        return None
    key = url_hash(canonical)
    now = utc_now()
    async with writing(session) as s:
        statement = (
            insert_for(s)(WebSearchPage)
            .values(
                code=await free_code(s, WebSearchPage),
                type=page_type(canonical),
                url_hash=key,
                url=canonical,
                host=host_of(canonical),
                status=STATUS_PENDING,
                status_at=now,
                title=cut(title, TITLE_MAX),
                revision=0,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing(index_elements=["url_hash"])
        )
        await s.execute(statement)
        row = (
            await s.execute(select(WebSearchPage).where(WebSearchPage.url_hash == key))
        ).scalar_one()
        if row.deleted_at is not None:
            row.deleted_at = None
            row.updated_at = now
            await s.flush()
    return row


async def page_get(code: str, *, include_deleted: bool = False) -> WebSearchPage | None:
    statement = select(WebSearchPage).where(WebSearchPage.code == code)
    if not include_deleted:
        statement = statement.where(WebSearchPage.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def page_list_by_codes(
    codes: list[str], *, include_deleted: bool = False
) -> list[WebSearchPage]:
    """Pages by codes; the order is not kept. Deleted ones too with ``include_deleted`` — the
    previews of their codes answer for them."""
    if not codes:
        return []
    statement = select(WebSearchPage).where(WebSearchPage.code.in_(codes))
    if not include_deleted:
        statement = statement.where(WebSearchPage.deleted_at.is_(None))
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def page_close_waiting(codes: list[str]) -> int:
    """Close waiting pages that get no more retries: out of ``pending`` by their material, as a
    finished turn leaves them; the last attempt already says why. How many pages moved."""
    if not codes:
        return 0
    now = utc_now()
    async with write_scope() as s:
        moved = await s.execute(
            update(WebSearchPage)
            .where(WebSearchPage.code.in_(codes), WebSearchPage.status == STATUS_PENDING)
            .values(status=settled_status(requeue=False), status_at=now, updated_at=now)
            .execution_options(**NO_SYNC)
        )
    return moved.rowcount


async def page_texts_put(code: str, *, title: str | None = None, body: str | None = None) -> bool:
    """Write a page's title and text as given — a deleted page too; ``False`` — no such page, or a
    text for a page that has none (nothing is written then).

    The content repair's write (``content_repair``): rewriting the codes a text quotes moves data.
    A new text keeps the page whole the way a fetch does — its hash and size follow it, and
    ``revision`` grows, since the text differs. A title longer than its column is refused:
    PostgreSQL would refuse the row, SQLite would keep it silently.
    """
    if title is not None and len(title) > TITLE_MAX:
        raise ValueError(
            f"web_search_page.title takes {TITLE_MAX} characters, the text has {len(title)}."
        )
    async with write_scope() as s:
        row = await s.get(WebSearchPage, code)
        stored = await s.get(WebSearchPageBody, code) if body is not None else None
        if row is None or (body is not None and stored is None):
            return False
        if title is not None:
            row.title = title
        if stored is not None and body != stored.body:
            stored.body = body
            row.body_hash = text_hash(body)
            row.body_size = len(body)
            row.revision = row.revision + 1
    return True


def _conditions(*, status: str | None, host: str | None) -> list[Any]:
    """The filters SQL applies: live pages, the status and the host asked."""
    conditions = [WebSearchPage.deleted_at.is_(None)]
    if status:
        conditions.append(WebSearchPage.status == status)
    if host:
        conditions.append(WebSearchPage.host == host)
    return conditions


async def page_list(
    *,
    query: str | None = None,
    status: str | None = None,
    host: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    offset: int = 0,
    limit: int = 50,
) -> list[WebSearchPage]:
    """Live pages by the filters (text in the url, status, host); ``code`` breaks ties in the
    same direction."""
    column = PAGE_SORT_COLUMNS.get(sort_by, WebSearchPage.created_at)
    if sort_dir == "asc":
        order = (column.asc(), WebSearchPage.code.asc())
    else:
        order = (column.desc(), WebSearchPage.code.desc())
    conditions = _conditions(status=status, host=host)
    async with session_scope() as s:
        if not query:
            rows = await s.execute(
                select(WebSearchPage).where(*conditions).order_by(*order).offset(offset).limit(limit)
            )
            return list(rows.scalars().all())
        matched = await codes_holding_text(
            s, select(WebSearchPage.code, WebSearchPage.url).where(*conditions).order_by(*order), query
        )
        return await rows_by_codes_in_order(s, WebSearchPage, matched[offset : offset + limit])


async def page_count(
    *, query: str | None = None, status: str | None = None, host: str | None = None
) -> int:
    conditions = _conditions(status=status, host=host)
    async with session_scope() as s:
        if query:
            statement = select(WebSearchPage.code, WebSearchPage.url).where(*conditions)
            return len(await codes_holding_text(s, statement, query))
        statement = select(func.count()).select_from(WebSearchPage).where(*conditions)
        return (await s.execute(statement)).scalar_one()


__all__ = [
    "NO_SYNC",
    "PAGE_SORT_COLUMNS",
    "page_close_waiting",
    "page_count",
    "page_get",
    "page_list",
    "page_list_by_codes",
    "page_texts_put",
    "page_upsert",
    "settled_status",
]
