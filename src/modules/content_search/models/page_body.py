"""ORM ``content_search_page_body`` — the text of a page, one row per page that has material.

One table for every page type: research and the interface read one body, and a new type renders
itself into the same markdown. No ceiling by default. The row goes with its page on a hard
delete; a soft delete leaves it until then.
"""

from __future__ import annotations

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.modules.content_search.constants import CODE_LEN


class ContentSearchPageBody(Base):
    __tablename__ = "content_search_page_body"

    page_code: Mapped[str] = mapped_column(
        String(CODE_LEN),
        ForeignKey(
            "content_search_page.code",
            name="fk_content_search_page_body_page_code",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )
    body: Mapped[str] = mapped_column(Text)


__all__ = ["ContentSearchPageBody"]
