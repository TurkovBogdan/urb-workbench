"""CRUD of pages: the page row, its text, its fetch log. Each function owns its session.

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

from sqlalchemy import case, func, insert, or_, select, update
from sqlalchemy.orm import aliased
from sqlalchemy.sql.selectable import Select

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.core.utils.hashing import text_hash
from src.modules.content_search.constants import (
    ABANDONED,
    ERROR_TEXT_MAX,
    STATUS_DONE,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
    TITLE_MAX,
)
from src.modules.content_search.crud.common import cut, free_code, insert_for
from src.modules.content_search.models.page import ContentSearchPage
from src.modules.content_search.models.page_body import ContentSearchPageBody
from src.modules.content_search.models.page_fetch import ContentSearchPageFetch
from src.modules.content_search.urls import canonical_url, host_of, page_type, url_hash

_NO_SYNC = {"synchronize_session": False}


def _settled_status(*, requeue: bool):
    """The status a finished turn leaves the page in. It keeps its material whatever the attempt
    said: ``done`` with a text; without one — ``pending`` to wait for a retry, or ``error``."""
    without_material = STATUS_PENDING if requeue else STATUS_ERROR
    return case((ContentSearchPage.body_hash.is_(None), without_material), else_=STATUS_DONE)


async def page_upsert(url: str, *, title: str | None = None) -> ContentSearchPage | None:
    """The page of ``url`` — found by its canonical form or created in ``pending``; ``None`` — the
    url names no page.

    The title is set on creation only: the first engine to find a page names it. A deleted page
    found again comes back to life.
    """
    canonical = canonical_url(url)
    if canonical is None:
        return None
    key = url_hash(canonical)
    now = utc_now()
    async with write_scope() as s:
        statement = (
            insert_for(s)(ContentSearchPage)
            .values(
                code=await free_code(s, ContentSearchPage),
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
            await s.execute(select(ContentSearchPage).where(ContentSearchPage.url_hash == key))
        ).scalar_one()
        if row.deleted_at is not None:
            row.deleted_at = None
            row.updated_at = now
    return row


async def page_get(code: str, *, include_deleted: bool = False) -> ContentSearchPage | None:
    statement = select(ContentSearchPage).where(ContentSearchPage.code == code)
    if not include_deleted:
        statement = statement.where(ContentSearchPage.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def pages_by_codes(codes: list[str]) -> list[ContentSearchPage]:
    """Live pages by codes; the order is not kept."""
    if not codes:
        return []
    statement = select(ContentSearchPage).where(
        ContentSearchPage.code.in_(codes), ContentSearchPage.deleted_at.is_(None)
    )
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def pages_any(codes: list[str]) -> list[ContentSearchPage]:
    """Pages by codes, deleted ones included — for the previews of their codes."""
    if not codes:
        return []
    statement = select(ContentSearchPage).where(ContentSearchPage.code.in_(codes))
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def _open_attempts(
    session,
    codes: list[str],
    *,
    fetch_engine: str,
    access_id: int | None,
    at: datetime,
    retry_of: Mapping[str, int] | None,
) -> dict[str, int]:
    if not codes:
        return {}
    rounds = retry_of or {}
    statement = (
        insert(ContentSearchPageFetch)
        .values(
            [
                {
                    "page_code": code,
                    "fetch_engine": fetch_engine,
                    "fetch_access_id": access_id,
                    "created_at": at,
                    "retry": rounds.get(code, 0),
                }
                for code in codes
            ]
        )
        .returning(ContentSearchPageFetch.page_code, ContentSearchPageFetch.id)
    )
    return {code: attempt for code, attempt in (await session.execute(statement)).all()}


async def pages_claim(
    codes: list[str],
    *,
    from_statuses: tuple[str, ...],
    fetch_engine: str,
    access_id: int | None,
    retry_of: Mapping[str, int] | None = None,
) -> dict[str, int]:
    """Take the pages that stand in one of ``from_statuses`` into ``processing`` and open an
    attempt on each, in the round ``retry_of`` names (0 when it names none); ``{page code: attempt
    id}`` of the pages taken."""
    if not codes:
        return {}
    now = utc_now()
    async with write_scope() as s:
        claimed = (
            await s.execute(
                update(ContentSearchPage)
                .where(
                    ContentSearchPage.code.in_(codes),
                    ContentSearchPage.status.in_(from_statuses),
                    ContentSearchPage.deleted_at.is_(None),
                )
                .values(status=STATUS_PROCESSING, status_at=now, updated_at=now)
                .returning(ContentSearchPage.code)
                .execution_options(**_NO_SYNC)
            )
        ).scalars().all()
        return await _open_attempts(
            s,
            list(claimed),
            fetch_engine=fetch_engine,
            access_id=access_id,
            at=now,
            retry_of=retry_of,
        )


async def attempts_open(
    codes: list[str],
    *,
    fetch_engine: str,
    access_id: int | None,
    retry_of: Mapping[str, int] | None = None,
) -> dict[str, int]:
    """A new attempt on pages this run already holds in ``processing`` — the fallback's turn, in
    the same round as the primary's."""
    async with write_scope() as s:
        return await _open_attempts(
            s,
            codes,
            fetch_engine=fetch_engine,
            access_id=access_id,
            at=utc_now(),
            retry_of=retry_of,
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
            update(ContentSearchPage)
            .where(ContentSearchPage.code == code, ContentSearchPage.status == STATUS_PROCESSING)
            .values(
                status=STATUS_DONE,
                status_at=now,
                body_hash=body_hash,
                body_size=len(body),
                revision=case(
                    (
                        or_(
                            ContentSearchPage.body_hash.is_(None),
                            ContentSearchPage.body_hash != body_hash,
                        ),
                        ContentSearchPage.revision + 1,
                    ),
                    else_=ContentSearchPage.revision,
                ),
                fetched_at=now,
                updated_at=now,
            )
            .execution_options(**_NO_SYNC)
        )
        if moved.rowcount != 1:
            return False
        stored = insert_for(s)(ContentSearchPageBody).values(page_code=code, body=body)
        await s.execute(
            stored.on_conflict_do_update(
                index_elements=["page_code"], set_={"body": stored.excluded.body}
            )
        )
        await s.execute(
            update(ContentSearchPageFetch)
            .where(ContentSearchPageFetch.id == attempt_id, ContentSearchPageFetch.finished_at.is_(None))
            .values(finished_at=now)
            .execution_options(**_NO_SYNC)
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
                update(ContentSearchPage)
                .where(ContentSearchPage.code == code, ContentSearchPage.status == STATUS_PROCESSING)
                .values(status=_settled_status(requeue=requeue), status_at=now, updated_at=now)
                .execution_options(**_NO_SYNC)
            )
        await s.execute(
            update(ContentSearchPageFetch)
            .where(ContentSearchPageFetch.id == attempt_id, ContentSearchPageFetch.finished_at.is_(None))
            .values(
                error=error,
                error_status=error_status,
                error_text=cut(error_text, ERROR_TEXT_MAX),
                finished_at=now,
            )
            .execution_options(**_NO_SYNC)
        )


async def pages_reap(*, before: datetime, reason: str, retry_budget: int) -> int:
    """Close the pages standing in ``processing`` since before ``before``: their open attempts —
    ``abandoned``; the pages — ``done`` with material, back to ``pending`` when the abandoned round
    is below ``retry_budget`` (a dead process is no fault of the page), ``error`` otherwise. How
    many pages."""
    now = utc_now()
    async with write_scope() as s:
        stale = list(
            (
                await s.execute(
                    select(ContentSearchPage.code).where(
                        ContentSearchPage.status == STATUS_PROCESSING,
                        ContentSearchPage.status_at < before,
                    )
                )
            ).scalars()
        )
        if not stale:
            return 0
        abandoned_round = dict(
            (
                await s.execute(
                    select(ContentSearchPageFetch.page_code, func.max(ContentSearchPageFetch.retry))
                    .where(
                        ContentSearchPageFetch.page_code.in_(stale),
                        ContentSearchPageFetch.finished_at.is_(None),
                    )
                    .group_by(ContentSearchPageFetch.page_code)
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
                update(ContentSearchPage)
                .where(ContentSearchPage.code.in_(codes), ContentSearchPage.status == STATUS_PROCESSING)
                .values(status=_settled_status(requeue=requeue), status_at=now, updated_at=now)
                .execution_options(**_NO_SYNC)
            )
        await s.execute(
            update(ContentSearchPageFetch)
            .where(
                ContentSearchPageFetch.page_code.in_(stale),
                ContentSearchPageFetch.finished_at.is_(None),
            )
            .values(error=ABANDONED, error_text=cut(reason, ERROR_TEXT_MAX), finished_at=now)
            .execution_options(**_NO_SYNC)
        )
    return len(stale)


async def pages_awaiting_retry(
    *, failed_before: datetime
) -> list[tuple[ContentSearchPage, ContentSearchPageFetch]]:
    """The retry queue: live pages in ``pending`` whose last attempt failed before
    ``failed_before``, each with that attempt — the oldest failure first. A page in ``pending``
    without attempts has never been fetched and waits for a run, not for a retry."""
    newer = aliased(ContentSearchPageFetch)
    last_attempt_id = (
        select(func.max(newer.id)).where(newer.page_code == ContentSearchPage.code).scalar_subquery()
    )
    statement = (
        select(ContentSearchPage, ContentSearchPageFetch)
        .join(ContentSearchPageFetch, ContentSearchPageFetch.page_code == ContentSearchPage.code)
        .where(
            ContentSearchPage.status == STATUS_PENDING,
            ContentSearchPage.deleted_at.is_(None),
            ContentSearchPage.status_at < failed_before,
            ContentSearchPageFetch.id == last_attempt_id,
            ContentSearchPageFetch.error.is_not(None),
        )
        .order_by(ContentSearchPage.status_at.asc(), ContentSearchPage.code.asc())
    )
    async with session_scope() as s:
        return [(page, attempt) for page, attempt in (await s.execute(statement)).all()]


async def pages_stop_waiting(codes: list[str]) -> int:
    """Close waiting pages that get no more retries: out of ``pending`` by their material, as a
    finished turn leaves them; the last attempt already says why. How many pages moved."""
    if not codes:
        return 0
    now = utc_now()
    async with write_scope() as s:
        moved = await s.execute(
            update(ContentSearchPage)
            .where(ContentSearchPage.code.in_(codes), ContentSearchPage.status == STATUS_PENDING)
            .values(status=_settled_status(requeue=False), status_at=now, updated_at=now)
            .execution_options(**_NO_SYNC)
        )
    return moved.rowcount


async def page_body(code: str) -> str | None:
    """The text of a page; ``None`` — it has no material."""
    statement = select(ContentSearchPageBody.body).where(ContentSearchPageBody.page_code == code)
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def page_bodies(codes: list[str]) -> dict[str, str]:
    """The texts of the pages that have material, by page code."""
    if not codes:
        return {}
    statement = select(ContentSearchPageBody.page_code, ContentSearchPageBody.body).where(
        ContentSearchPageBody.page_code.in_(codes)
    )
    async with session_scope() as s:
        return {code: body for code, body in (await s.execute(statement)).all()}


async def page_fetches(code: str) -> list[ContentSearchPageFetch]:
    """Every attempt of a page, the newest first."""
    statement = (
        select(ContentSearchPageFetch)
        .where(ContentSearchPageFetch.page_code == code)
        .order_by(ContentSearchPageFetch.id.desc())
    )
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def last_fetches(codes: list[str]) -> dict[str, ContentSearchPageFetch]:
    """The last attempt of each page that has one."""
    if not codes:
        return {}
    newest = (
        select(func.max(ContentSearchPageFetch.id))
        .where(ContentSearchPageFetch.page_code.in_(codes))
        .group_by(ContentSearchPageFetch.page_code)
    )
    statement = select(ContentSearchPageFetch).where(ContentSearchPageFetch.id.in_(newest))
    async with session_scope() as s:
        return {row.page_code: row for row in (await s.execute(statement)).scalars().all()}


def _filtered(*, query: str | None, status: str | None, host: str | None) -> Select:
    statement = select(ContentSearchPage).where(ContentSearchPage.deleted_at.is_(None))
    if query:
        statement = statement.where(ContentSearchPage.url.ilike(f"%{query}%"))
    if status:
        statement = statement.where(ContentSearchPage.status == status)
    if host:
        statement = statement.where(ContentSearchPage.host == host)
    return statement


# The columns a list may be sorted by — a whitelist: an unknown key falls back to ``created_at``.
PAGE_SORT_COLUMNS = {
    "created_at": ContentSearchPage.created_at,
    "status_at": ContentSearchPage.status_at,
    "fetched_at": ContentSearchPage.fetched_at,
    "status": ContentSearchPage.status,
    "host": ContentSearchPage.host,
    "url": ContentSearchPage.url,
}


async def page_list(
    *,
    query: str | None = None,
    status: str | None = None,
    host: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    offset: int = 0,
    limit: int = 50,
) -> list[ContentSearchPage]:
    """Live pages by the filters (text in the url, status, host); ``code`` breaks ties."""
    column = PAGE_SORT_COLUMNS.get(sort_by, ContentSearchPage.created_at)
    if sort_dir == "asc":
        order = (column.asc(), ContentSearchPage.code.asc())
    else:
        order = (column.desc(), ContentSearchPage.code.desc())
    statement = (
        _filtered(query=query, status=status, host=host).order_by(*order).offset(offset).limit(limit)
    )
    async with session_scope() as s:
        return list((await s.execute(statement)).scalars().all())


async def page_count(
    *, query: str | None = None, status: str | None = None, host: str | None = None
) -> int:
    statement = _filtered(query=query, status=status, host=host)
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(statement.subquery()))).scalar_one()


__all__ = [
    "PAGE_SORT_COLUMNS",
    "attempts_open",
    "last_fetches",
    "page_bodies",
    "page_body",
    "page_close_failure",
    "page_count",
    "page_fetches",
    "page_get",
    "page_list",
    "page_store_material",
    "page_upsert",
    "pages_any",
    "pages_awaiting_retry",
    "pages_by_codes",
    "pages_claim",
    "pages_reap",
    "pages_stop_waiting",
]
