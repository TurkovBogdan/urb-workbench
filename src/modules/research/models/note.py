"""ORM ``research_note`` — a typed note of a research: the working memory of the agent.

A note is not a part of the write-up (that is an area) but what the agent records on the way and
what belongs to no source and no section. ``kind`` is mandatory (``NOTE_KINDS``): the kind makes a
conclusion, a guess, an open question and a decision distinct — the schema works as a prompt.
``title`` / ``description`` are cut by the CRUD, ``body`` has no limit. A note belongs to its
research only; the order is chronological (``created_at``).

Coded ``RESEARCH_NOTE@`` and kept in a table of its own: a task note (``TASK_NOTE@``) is a
document of its task, which has no kind and refuses what is longer than its limits.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.research.constants import (
    CODE_LEN,
    NOTE_DESCRIPTION_MAX,
    NOTE_KIND_MAX,
    NOTE_KINDS,
    NOTE_TITLE_MAX,
    sql_in,
)


class ResearchNote(SoftDeleteMixin, Base):
    __tablename__ = "research_note"
    __table_args__ = (
        CheckConstraint(f"kind IN ({sql_in(NOTE_KINDS)})", name="ck_research_note_kind"),
        Index("ix_research_note_research_code", "research_code"),
    )

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    research_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey("research_index.code", name="fk_research_note_research_code", ondelete="CASCADE"),
    )
    kind: Mapped[str] = mapped_column(String(NOTE_KIND_MAX))
    title: Mapped[str] = mapped_column(String(NOTE_TITLE_MAX))
    description: Mapped[str] = mapped_column(
        String(NOTE_DESCRIPTION_MAX), default="", server_default=text("''")
    )
    body: Mapped[str] = mapped_column(Text, default="", server_default=text("''"))
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now, onupdate=utc_now)


__all__ = ["ResearchNote"]
