"""Fetching a page — the writes that touch the page, its text and its fetch log together.

A page is claimed into ``processing`` together with a fresh attempt in one transaction, so a page
in ``processing`` always has an attempt under way; only pages in one of the expected statuses are
claimed, so two runs never fetch one page at once. The outcome of an attempt is written over
``processing`` only — a page the reaper has closed is not rewritten by a late answer. A write that
touches several tables goes in one order everywhere: the page, then its text, then its attempt —
on PostgreSQL two transactions taking them the other way round would deadlock.

An attempt carries the round it belongs to (``retry``). A page whose round failed for a temporary
reason, within the retry budget, goes back to ``pending`` with its last attempt closed — that is
the retry queue, ordered by ``status_at``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.orm import aliased

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.core.utils.hashing import text_hash
from src.modules.web_search.constants import (
    ABANDONED,
    ERROR_TEXT_MAX,
    STATUS_DONE,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.web_search.crud.page import NO_SYNC, settled_status
from src.modules.web_search.crud.page_fetch import page_fetch_open_many
from src.modules.web_search.crud.writing import cut, insert_for
from src.modules.web_search.models.page import WebSearchPage
from src.modules.web_search.models.page_body import WebSearchPageBody
from src.modules.web_search.models.page_fetch import WebSearchPageFetch


async def page_claim_many(
    page_codes: list[str],
    *,
    from_statuses: tuple[str, ...],
    fetch_engine: str,
    access_id: int | None,
    retry_of: Mapping[str, int] | None = None,
) -> dict[str, int]:
    """Take the pages that stand in one of ``from_statuses`` into ``processing`` and open an
    attempt on each, in the round ``retry_of`` names (0 when it names none); ``{page code: attempt
    id}`` of the pages taken."""
    if not page_codes:
        return {}
    now = utc_now()
    async with write_scope() as s:
        claimed = (
            await s.execute(
                update(WebSearchPage)
                .where(
                    WebSearchPage.code.in_(page_codes),
                    WebSearchPage.status.in_(from_statuses),
                    WebSearchPage.deleted_at.is_(None),
                )
                .values(status=STATUS_PROCESSING, status_at=now, updated_at=now)
                .returning(WebSearchPage.code)
                .execution_options(**NO_SYNC)
            )
        ).scalars().all()
        return await page_fetch_open_many(
            list(claimed),
            fetch_engine=fetch_engine,
            access_id=access_id,
            retry_of=retry_of,
            at=now,
            session=s,
        )


async def page_store_material(code: str, *, attempt_id: int, body: str) -> bool:
    """The attempt brought a text: the page becomes ``done``, the text is kept, the attempt is
    closed as a success. ``False`` — the page is no longer in ``processing``, nothing written.

    ``revision`` grows when the text differs from the one the page had.
    """
    body_hash = text_hash(body)
    now = utc_now()
    async with write_scope() as s:
        moved = await s.execute(
            update(WebSearchPage)
            .where(WebSearchPage.code == code, WebSearchPage.status == STATUS_PROCESSING)
            .values(
                status=STATUS_DONE,
                status_at=now,
                body_hash=body_hash,
                body_size=len(body),
                revision=case(
                    (
                        or_(
                            WebSearchPage.body_hash.is_(None),
                            WebSearchPage.body_hash != body_hash,
                        ),
                        WebSearchPage.revision + 1,
                    ),
                    else_=WebSearchPage.revision,
                ),
                fetched_at=now,
                updated_at=now,
            )
            .execution_options(**NO_SYNC)
        )
        if moved.rowcount != 1:
            return False
        stored = insert_for(s)(WebSearchPageBody).values(page_code=code, body=body)
        await s.execute(
            stored.on_conflict_do_update(
                index_elements=["page_code"], set_={"body": stored.excluded.body}
            )
        )
        await s.execute(
            update(WebSearchPageFetch)
            .where(WebSearchPageFetch.id == attempt_id, WebSearchPageFetch.finished_at.is_(None))
            .values(finished_at=now)
            .execution_options(**NO_SYNC)
        )
    return True


async def page_close_failure(
    code: str,
    *,
    attempt_id: int,
    error: str,
    error_status: int | None,
    error_text: str | None,
    settle: bool,
    requeue: bool = False,
) -> None:
    """The attempt brought no material: it is closed with the reason. ``settle`` — the page's turn
    is over too: ``done`` if it has a text from before; without one — ``pending`` when ``requeue``
    (it waits for a retry), ``error`` if not. Without ``settle`` the page stays in ``processing``
    for the fallback route."""
    now = utc_now()
    async with write_scope() as s:
        if settle:
            await s.execute(
                update(WebSearchPage)
                .where(WebSearchPage.code == code, WebSearchPage.status == STATUS_PROCESSING)
                .values(status=settled_status(requeue=requeue), status_at=now, updated_at=now)
                .execution_options(**NO_SYNC)
            )
        await s.execute(
            update(WebSearchPageFetch)
            .where(WebSearchPageFetch.id == attempt_id, WebSearchPageFetch.finished_at.is_(None))
            .values(
                error=error,
                error_status=error_status,
                error_text=cut(error_text, ERROR_TEXT_MAX),
                finished_at=now,
            )
            .execution_options(**NO_SYNC)
        )


async def page_reap(*, before: datetime, reason: str, retry_budget: int) -> int:
    """Close the pages standing in ``processing`` since before ``before``: their open attempts —
    ``abandoned``; the pages — ``done`` with material, back to ``pending`` when the abandoned round
    is below ``retry_budget`` (a dead process is no fault of the page), ``error`` otherwise. How
    many pages."""
    now = utc_now()
    async with write_scope() as s:
        stale = list(
            (
                await s.execute(
                    select(WebSearchPage.code).where(
                        WebSearchPage.status == STATUS_PROCESSING,
                        WebSearchPage.status_at < before,
                    )
                )
            ).scalars()
        )
        if not stale:
            return 0
        abandoned_round = dict(
            (
                await s.execute(
                    select(WebSearchPageFetch.page_code, func.max(WebSearchPageFetch.retry))
                    .where(
                        WebSearchPageFetch.page_code.in_(stale),
                        WebSearchPageFetch.finished_at.is_(None),
                    )
                    .group_by(WebSearchPageFetch.page_code)
                )
            ).all()
        )
        waiting = {code for code in stale if abandoned_round.get(code, 0) < retry_budget}
        for codes, requeue in (
            (sorted(waiting), True),
            ([code for code in stale if code not in waiting], False),
        ):
            if not codes:
                continue
            await s.execute(
                update(WebSearchPage)
                .where(WebSearchPage.code.in_(codes), WebSearchPage.status == STATUS_PROCESSING)
                .values(status=settled_status(requeue=requeue), status_at=now, updated_at=now)
                .execution_options(**NO_SYNC)
            )
        await s.execute(
            update(WebSearchPageFetch)
            .where(
                WebSearchPageFetch.page_code.in_(stale),
                WebSearchPageFetch.finished_at.is_(None),
            )
            .values(error=ABANDONED, error_text=cut(reason, ERROR_TEXT_MAX), finished_at=now)
            .execution_options(**NO_SYNC)
        )
    return len(stale)


async def page_list_awaiting_retry(
    *, failed_before: datetime
) -> list[tuple[WebSearchPage, WebSearchPageFetch]]:
    """The retry queue: live pages in ``pending`` whose last attempt failed before
    ``failed_before``, each with that attempt — the oldest failure first. A page in ``pending``
    without attempts has never been fetched and waits for a run, not for a retry."""
    newer = aliased(WebSearchPageFetch)
    last_attempt_id = (
        select(func.max(newer.id)).where(newer.page_code == WebSearchPage.code).scalar_subquery()
    )
    statement = (
        select(WebSearchPage, WebSearchPageFetch)
        .join(WebSearchPageFetch, WebSearchPageFetch.page_code == WebSearchPage.code)
        .where(
            WebSearchPage.status == STATUS_PENDING,
            WebSearchPage.deleted_at.is_(None),
            WebSearchPage.status_at < failed_before,
            WebSearchPageFetch.id == last_attempt_id,
            WebSearchPageFetch.error.is_not(None),
        )
        .order_by(WebSearchPage.status_at.asc(), WebSearchPage.code.asc())
    )
    async with session_scope() as s:
        return [(page, attempt) for page, attempt in (await s.execute(statement)).all()]


__all__ = [
    "page_claim_many",
    "page_close_failure",
    "page_list_awaiting_retry",
    "page_reap",
    "page_store_material",
]
