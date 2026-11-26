"""ORM ``research_index`` — a research: the root of the registry.

A research is a knowledge artifact, not a run: ``title`` and ``description`` say what it is in a
list, ``body`` is the synthesis in markdown without a limit. It has no status — the review state
lives on its sources. It holds areas, notes, searches and sources.

``group_code`` is the only nullable reference of the module, and on purpose: NULL — not filed, and
an empty string, the module's usual «not set», would resolve to no row. A purged group lets its
researches go (``ON DELETE SET NULL``); a soft-deleted one has released them before.

Coded ``RESEARCH@``; the code is random — the same topic may be researched again as a new artifact.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.research.constants import CODE_LEN, RESEARCH_DESCRIPTION_MAX, RESEARCH_TITLE_MAX


class Research(SoftDeleteMixin, Base):
    __tablename__ = "research_index"
    __table_args__ = (Index("ix_research_index_group_code", "group_code"),)

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    group_code: Mapped[str | None] = mapped_column(
        String(CODE_LEN),
        ForeignKey("research_group.code", name="fk_research_index_group_code", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(RESEARCH_TITLE_MAX))
    description: Mapped[str] = mapped_column(
        String(RESEARCH_DESCRIPTION_MAX), default="", server_default=text("''")
    )
    body: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now, onupdate=utc_now)


__all__ = ["Research"]
