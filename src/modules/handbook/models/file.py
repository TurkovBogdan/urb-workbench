"""ORM ``handbook_file`` — a file of ``core_storage`` bound to a handbook page.

The bytes, the type and the name the file came under are the storage's; here is what the file is
to the page: its title there, what is inside it, its place in the page's list. A file is in a page
once — ``(page_code, file_code)`` is the PK.

The holder is a page, never the handbook itself: the two share the ``HANDBOOK@`` prefix, and the FK
on ``handbook_page`` is what keeps a handbook code out. Every row has exactly one live owner row in
the storage, ``("HANDBOOK", page_code, "")``. The cascades are a safety net — they take a row with
its page or file, but cannot release the owner; the handbook has no final deletion a person or the
agent can reach, and its CRUD's hard paths release the owners themselves.

``sort`` orders a page's files, **higher sort = higher up**: a new file goes to the end, the person
reorders by hand.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.core_storage import models as storage_models  # noqa: F401 — the FK target in the metadata
from src.modules.handbook.constants import (
    CODE_LEN,
    FILE_DESCRIPTION_MAX,
    FILE_TITLE_MAX,
    SORT_DEFAULT,
)


class HandbookFile(Base):
    __tablename__ = "handbook_file"
    # Where a file is bound — and the child side of the ``file_code`` FK; the ``page_code`` side is
    # the PK's leading column.
    __table_args__ = (Index("ix_handbook_file_file_code", "file_code"),)

    page_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey("handbook_page.code", name="fk_handbook_file_page_code", ondelete="CASCADE"),
        primary_key=True,
    )
    file_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "core_storage_file.code", name="fk_handbook_file_file_code", ondelete="CASCADE"
        ),
        primary_key=True,
    )
    title: Mapped[str] = mapped_column(
        String(FILE_TITLE_MAX), default="", server_default=text("''")
    )
    description: Mapped[str] = mapped_column(
        String(FILE_DESCRIPTION_MAX), default="", server_default=text("''")
    )
    sort: Mapped[int] = mapped_column(
        Integer, default=SORT_DEFAULT, server_default=text(str(SORT_DEFAULT))
    )
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        timestamp(), default=utc_now, onupdate=utc_now
    )


__all__ = ["HandbookFile"]
