"""ORM ``research_area`` — an area of a research: one direction of it, searched and written up.

Three layers in one row: ``title`` / ``description`` — what it is, for a list of many areas; the
brief before the work — ``objective`` (what to achieve and why), ``scope`` (what is in and what is
out), ``expectations`` (the shape of the result); and ``body`` — the synthesis in markdown. Areas
are ordered by ``created_at``. The title, the description and each field of the brief are cut by
the CRUD, not refused; the body has no limit.

Coded ``RESEARCH_AREA@``. An area holds its searches and their sources; a purged research takes its
areas with it (``ON DELETE CASCADE``), a soft-deleted one marks them with its own deletion.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.research.constants import (
    AREA_BRIEF_MAX,
    AREA_DESCRIPTION_MAX,
    AREA_TITLE_MAX,
    CODE_LEN,
)


class ResearchArea(SoftDeleteMixin, Base):
    __tablename__ = "research_area"
    __table_args__ = (Index("ix_research_area_research_code", "research_code"),)

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    research_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey("research_index.code", name="fk_research_area_research_code", ondelete="CASCADE"),
    )
    title: Mapped[str] = mapped_column(String(AREA_TITLE_MAX))
    description: Mapped[str] = mapped_column(
        String(AREA_DESCRIPTION_MAX), default="", server_default=text("''")
    )
    objective: Mapped[str] = mapped_column(String(AREA_BRIEF_MAX), default="", server_default=text("''"))
    scope: Mapped[str] = mapped_column(String(AREA_BRIEF_MAX), default="", server_default=text("''"))
    expectations: Mapped[str] = mapped_column(
        String(AREA_BRIEF_MAX), default="", server_default=text("''")
    )
    body: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now, onupdate=utc_now)


__all__ = ["ResearchArea"]
