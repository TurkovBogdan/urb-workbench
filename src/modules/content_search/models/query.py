"""ORM ``content_search_query`` — one search run: a query to a search engine and the fetching of
what it found.

A run has no natural key and no dedup: every launch is its own row, coded ``SEARCH@``.
``fetch_route`` is the route a launch named explicitly (``<engine>[:<connection id>]``); NULL —
the module settings decide: the primary route, the fallback and their domain zones. Which route
actually brought a page lies in that page's fetch log, not here.

``status_at`` is when the current status was set — the reaper's clock and, for ``done`` and
``error``, the end of the run. A run has no error code: nothing branches on it; ``error_status``
keeps the engine's HTTP status and ``error_text`` the reason.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import json_value, timestamp
from src.core.utils.date import utc_now
from src.modules.content_search.constants import (
    CODE_LEN,
    ENGINE_MAX,
    ERROR_TEXT_MAX,
    ROUTE_MAX,
    STATUS_MAX,
    STATUS_PENDING,
    STATUSES,
    sql_in,
)


class ContentSearchQuery(SoftDeleteMixin, Base):
    __tablename__ = "content_search_query"
    __table_args__ = (
        CheckConstraint(f"status IN ({sql_in(STATUSES)})", name="ck_content_search_query_status"),
        # A slot is a run in ``processing`` of its engine; the reaper looks for both live statuses.
        Index("ix_content_search_query_status_engine", "status", "search_engine"),
        # The list of runs: live ones, newest first.
        Index("ix_content_search_query_deleted_created", "deleted_at", "created_at"),
    )

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    search_engine: Mapped[str] = mapped_column(String(ENGINE_MAX))
    fetch_route: Mapped[str | None] = mapped_column(String(ROUTE_MAX), nullable=True)
    status: Mapped[str] = mapped_column(
        String(STATUS_MAX), default=STATUS_PENDING, server_default=text("'pending'")
    )
    status_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    query: Mapped[str] = mapped_column(Text)
    params: Mapped[Any | None] = mapped_column(json_value(none_as_null=True), nullable=True)
    error_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_text: Mapped[str | None] = mapped_column(String(ERROR_TEXT_MAX), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now, onupdate=utc_now)


__all__ = ["ContentSearchQuery"]
