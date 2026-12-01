"""ORM ``research_source_query`` — a search of an area: the link between an area and a search run.

Made when an area is searched (``services.search_run``): it ties the area, and through it the
research, to a run of web_search — ``search_code`` is the run's ``WEB_SEARCH@`` code, a soft
reference without a foreign key: the run belongs to web_search, and its own trash and purge are
its business. ``query`` copies the text of the run so a list reads without a join. A search
holds links only — no body, no status; it holds the sources found by its run. One run lands in an
area once (``ux_research_source_query_area_search``).

Coded ``RESEARCH_QUERY@``. It has no ``updated_at``: nothing about it changes after it is made.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.research.constants import CODE_LEN


class ResearchSourceQuery(SoftDeleteMixin, Base):
    __tablename__ = "research_source_query"
    __table_args__ = (
        # One run per area once; the index also serves reading an area's searches.
        Index("ux_research_source_query_area_search", "area_code", "search_code", unique=True),
        Index("ix_research_source_query_research_code", "research_code"),
    )

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    research_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "research_index.code", name="fk_research_source_query_research_code", ondelete="CASCADE"
        ),
    )
    area_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey("research_area.code", name="fk_research_source_query_area_code", ondelete="CASCADE"),
    )
    search_code: Mapped[str] = mapped_column(String(CODE_LEN))
    query: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)


__all__ = ["ResearchSourceQuery"]
