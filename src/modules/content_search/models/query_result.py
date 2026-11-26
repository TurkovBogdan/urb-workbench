"""ORM ``content_search_query_result`` — a line of a run's results: which page, at what place.

A link between a run and a page with what the engine said about the page in the context of the
query: ``rank`` from 1, ``score``, ``summary`` (cut at ``SUMMARY_MAX``) and the engine's other
fields in ``meta``. A repeated pair is skipped silently; the line lives as long as its run and
its page.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import json_value, timestamp
from src.core.utils.date import utc_now
from src.modules.content_search.constants import CODE_LEN


class ContentSearchQueryResult(Base):
    __tablename__ = "content_search_query_result"
    __table_args__ = (
        # One page once per run; the index also serves reading a run's results.
        Index("ux_content_search_query_result_query_page", "query_code", "page_code", unique=True),
        Index("ix_content_search_query_result_page_code", "page_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "content_search_query.code",
            name="fk_content_search_query_result_query_code",
            ondelete="CASCADE",
        ),
    )
    page_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "content_search_page.code",
            name="fk_content_search_query_result_page_code",
            ondelete="CASCADE",
        ),
    )
    rank: Mapped[int] = mapped_column(Integer)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta: Mapped[Any | None] = mapped_column(json_value(none_as_null=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)


__all__ = ["ContentSearchQueryResult"]
