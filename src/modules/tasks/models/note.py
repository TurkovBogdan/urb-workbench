"""ORM ``tasks_note`` — a task note: a markdown document written at a task, and its place there.

The note is the task's own: its title, what it is about and its text lie in this row next to the
task it belongs to and its position among the task's notes. The code is the one texts quote as
``NOTE@`` — the documents of the former ``notes`` module moved here keeping theirs.

``sort`` orders a task's notes, **higher sort = higher up**, with the module's step. Deletion is
logical (``deleted_at``); deleting the task hard takes its notes with it.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.tasks.constants import (
    CODE_LEN,
    NOTE_BODY_MAX,
    NOTE_DESCRIPTION_MAX,
    NOTE_TITLE_MAX,
    SORT_DEFAULT,
)


class TasksNote(SoftDeleteMixin, Base):
    __tablename__ = "tasks_note"
    # A task's notes in order; also the child side of the ``task_code`` FK.
    __table_args__ = (Index("ix_tasks_note_task_sort", "task_code", "sort"),)

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    task_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey("tasks.code", name="fk_tasks_note_task_code", ondelete="CASCADE"),
    )
    title: Mapped[str] = mapped_column(
        String(NOTE_TITLE_MAX), default="", server_default=text("''")
    )
    description: Mapped[str] = mapped_column(
        String(NOTE_DESCRIPTION_MAX), default="", server_default=text("''")
    )
    body: Mapped[str] = mapped_column(String(NOTE_BODY_MAX), default="", server_default=text("''"))
    sort: Mapped[int] = mapped_column(
        Integer, default=SORT_DEFAULT, server_default=text(str(SORT_DEFAULT))
    )
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        timestamp(), default=utc_now, onupdate=utc_now
    )


__all__ = ["TasksNote"]
