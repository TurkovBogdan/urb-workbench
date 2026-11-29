"""ORM ``web_search_page`` — a page: a resource named by its canonical url, and its state.

A page is shared by every search that found it: the table belongs to the module, not to a run.
The page holds only its own state: the status and the fingerprint of its material
(``body_hash``, ``body_size``, ``revision``, ``fetched_at``). The text itself lies in
``web_search_page_body`` — on SQLite a change of any column rewrites the whole row, and a
rebuild of the table copies every row, so the state row is kept light. Everything about the
attempts to fetch it — engine, connection, why it failed — lies in ``web_search_page_fetch``.

The code ``WEB_PAGE@`` is random; dedup is held by ``url_hash`` (``text_hash`` of the canonical
url), unique across deleted rows too: a repeated url finds its row and brings it back.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.web_search.constants import (
    CODE_LEN,
    HASH_LEN,
    HOST_MAX,
    PAGE_TYPE_WEB,
    PAGE_TYPES,
    STATUS_MAX,
    STATUS_PENDING,
    STATUSES,
    TITLE_MAX,
    TYPE_MAX,
    sql_in,
)


class WebSearchPage(SoftDeleteMixin, Base):
    __tablename__ = "web_search_page"
    __table_args__ = (
        CheckConstraint(f"status IN ({sql_in(STATUSES)})", name="ck_web_search_page_status"),
        CheckConstraint(f"type IN ({sql_in(PAGE_TYPES)})", name="ck_web_search_page_type"),
        CheckConstraint(
            "status <> 'done' OR body_hash IS NOT NULL", name="ck_web_search_page_done_body"
        ),
        Index("ux_web_search_page_url_hash", "url_hash", unique=True),
        Index("ix_web_search_page_host", "host"),
        # The list filter by status, the reaper's pages in ``processing``, the retry queue.
        Index("ix_web_search_page_status", "status"),
        # The list of pages: live ones, newest first.
        Index("ix_web_search_page_deleted_created", "deleted_at", "created_at"),
    )

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    type: Mapped[str] = mapped_column(
        String(TYPE_MAX), default=PAGE_TYPE_WEB, server_default=text("'web'")
    )
    url_hash: Mapped[str] = mapped_column(String(HASH_LEN))
    url: Mapped[str] = mapped_column(Text)
    host: Mapped[str] = mapped_column(String(HOST_MAX))
    status: Mapped[str] = mapped_column(
        String(STATUS_MAX), default=STATUS_PENDING, server_default=text("'pending'")
    )
    status_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    title: Mapped[str | None] = mapped_column(String(TITLE_MAX), nullable=True)
    body_hash: Mapped[str | None] = mapped_column(String(HASH_LEN), nullable=True)
    body_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    fetched_at: Mapped[datetime | None] = mapped_column(timestamp(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now, onupdate=utc_now)


__all__ = ["WebSearchPage"]
