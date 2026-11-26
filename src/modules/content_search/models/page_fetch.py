"""ORM ``content_search_page_fetch`` — the fetch log: a row per attempt to get a page.

An attempt is written before the request to the engine and closed after it: ``finished_at``,
and on failure the code from the vocabulary, the HTTP status of whoever refused and the reason.
An empty ``finished_at`` — the attempt is under way; closed without ``error`` — success. The log
is never cleaned: the page's last attempt is its last word on why it has no material.

``fetch_access_id`` is the ``core_connectors`` connection without a foreign key: a record of
another module may be deleted, and the trace of the attempt stays.

``retry`` is the round the attempt belongs to: 0 — a search run or a manual refetch, k — the k-th
automatic retry. A round is the primary route and, after a miss, the fallback — two attempts with
one number.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.content_search.constants import (
    CODE_LEN,
    ENGINE_MAX,
    ERROR_MAX,
    ERROR_TEXT_MAX,
    FETCH_ERRORS,
    sql_in,
)


class ContentSearchPageFetch(Base):
    __tablename__ = "content_search_page_fetch"
    __table_args__ = (
        CheckConstraint(f"error IN ({sql_in(FETCH_ERRORS)})", name="ck_content_search_page_fetch_error"),
        CheckConstraint(
            "error IS NULL OR finished_at IS NOT NULL",
            name="ck_content_search_page_fetch_error_finished",
        ),
        # A page's last attempt is one lookup; the last attempts of a list — ``max(id)`` per page.
        Index("ix_content_search_page_fetch_page", "page_code", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    page_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "content_search_page.code",
            name="fk_content_search_page_fetch_page_code",
            ondelete="CASCADE",
        ),
    )
    fetch_engine: Mapped[str] = mapped_column(String(ENGINE_MAX))
    fetch_access_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(String(ERROR_MAX), nullable=True)
    error_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_text: Mapped[str | None] = mapped_column(String(ERROR_TEXT_MAX), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(timestamp(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    retry: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))


__all__ = ["ContentSearchPageFetch"]
