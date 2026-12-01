"""ORM ``research_source_document`` — a source: a page a search found, and its review.

**No copy of the page.** url, title and text are read by a join with ``web_search_page`` and
``web_search_page_body`` over ``page_code`` — the ``WEB_PAGE@`` code, a soft reference without a
foreign key: the page belongs to web_search and is shared by every research that found it.
Here — the place in the tree (``research_code`` / ``area_code`` / ``query_code``) and the review:
``status``, ``relevance`` (1–10), ``summary`` (the search engine's snippet as the run gave it) and
``note`` (why it is useful, or why it was filtered out). One source per run and page
(``ux_research_source_document_query_page``): the same url in another research is another row,
reviewed on its own.

States (``DOC_STATUSES``): ``error`` — the material did not come, the reason is the page's last
fetch attempt; ``pending`` — the material is there, the review is not; ``kept`` / ``filtered`` —
the verdict, with ``note`` for the reason.

Coded ``RESEARCH_SOURCE@``. A source is never deleted on its own: it goes with its search, area or
research.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.research.constants import (
    CODE_LEN,
    DOC_PENDING,
    DOC_STATUSES,
    RELEVANCE_MAX,
    RELEVANCE_MIN,
    SOURCE_STATUS_MAX,
    sql_in,
)


class ResearchSourceDocument(SoftDeleteMixin, Base):
    __tablename__ = "research_source_document"
    __table_args__ = (
        CheckConstraint(
            f"status IN ({sql_in(DOC_STATUSES)})", name="ck_research_source_document_status"
        ),
        CheckConstraint(
            f"relevance BETWEEN {RELEVANCE_MIN} AND {RELEVANCE_MAX}",
            name="ck_research_source_document_relevance",
        ),
        # One page once per run; the index also serves reading a run's sources.
        Index("ux_research_source_document_query_page", "query_code", "page_code", unique=True),
        Index("ix_research_source_document_research_code", "research_code"),
        Index("ix_research_source_document_area_code", "area_code"),
        # A page fetched again revives its sources in every research at once.
        Index("ix_research_source_document_page_code", "page_code"),
    )

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    research_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "research_index.code",
            name="fk_research_source_document_research_code",
            ondelete="CASCADE",
        ),
    )
    area_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "research_area.code", name="fk_research_source_document_area_code", ondelete="CASCADE"
        ),
    )
    query_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "research_source_query.code",
            name="fk_research_source_document_query_code",
            ondelete="CASCADE",
        ),
    )
    page_code: Mapped[str] = mapped_column(String(CODE_LEN))
    status: Mapped[str] = mapped_column(
        String(SOURCE_STATUS_MAX), default=DOC_PENDING, server_default=text("'pending'")
    )
    relevance: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    note: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now, onupdate=utc_now)


__all__ = ["ResearchSourceDocument"]
