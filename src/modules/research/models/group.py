"""ORM ``research_group`` — a group of researches: the person's layout of the registry.

A group answers «where does it lie», not «what was found»: it takes no part in searching or
reviewing. A research refers to it by ``research_index.group_code``; NULL — not filed anywhere.
``icon`` (a tabler name in kebab form) and ``color`` (a tone of the palette) only the interface
can draw, so an empty value means «not chosen» and the database checks neither: a check on write
would turn a new icon into an edit in two languages. A bigger ``sort`` stands higher; the title
breaks a tie, since every new group starts at ``GROUP_SORT_DEFAULT``.

Coded ``RESEARCH_GROUP@``. Deletion is logical (``deleted_at``); what becomes of the researches
the deletion itself says (``crud.group.group_delete``).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database import SoftDeleteMixin
from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.research.constants import (
    CODE_LEN,
    GROUP_COLOR_MAX,
    GROUP_DESCRIPTION_MAX,
    GROUP_ICON_MAX,
    GROUP_SORT_DEFAULT,
    GROUP_TITLE_MAX,
)


class ResearchGroup(SoftDeleteMixin, Base):
    __tablename__ = "research_group"

    code: Mapped[str] = mapped_column(String(CODE_LEN), primary_key=True)
    title: Mapped[str] = mapped_column(String(GROUP_TITLE_MAX))
    description: Mapped[str] = mapped_column(
        String(GROUP_DESCRIPTION_MAX), default="", server_default=text("''")
    )
    icon: Mapped[str] = mapped_column(String(GROUP_ICON_MAX), default="", server_default=text("''"))
    color: Mapped[str] = mapped_column(String(GROUP_COLOR_MAX), default="", server_default=text("''"))
    sort: Mapped[int] = mapped_column(
        Integer, default=GROUP_SORT_DEFAULT, server_default=text(str(GROUP_SORT_DEFAULT))
    )
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now, onupdate=utc_now)


__all__ = ["ResearchGroup"]
