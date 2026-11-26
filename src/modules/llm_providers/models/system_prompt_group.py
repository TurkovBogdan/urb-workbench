"""``llm_providers_system_prompt_group`` — a group of system prompts: a shelf with a name and a sign.

The look is stored by names, not as a picture or a hex: ``icon`` is the kebab name of a Tabler
icon from the frontend registry (``web/src/shared/icons.ts``), ``color`` the name of a palette
colour (``web/src/shared/colors.ts``). An empty string means «not set»: the frontend draws a
fallback sign in the accent colour.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.llm_providers.constants import (
    GROUP_COLOR_MAX,
    GROUP_ICON_MAX,
    PROMPT_DESCRIPTION_MAX,
    PROMPT_TITLE_MAX,
    SORT_DEFAULT,
)


class LlmProvidersSystemPromptGroup(Base):
    __tablename__ = "llm_providers_system_prompt_group"
    __table_args__ = (Index("ix_llm_providers_system_prompt_group_sort", "sort"),)

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    title: Mapped[str] = mapped_column(String(PROMPT_TITLE_MAX), nullable=False)
    description: Mapped[str] = mapped_column(
        String(PROMPT_DESCRIPTION_MAX), nullable=False, default="", server_default=text("''")
    )
    icon: Mapped[str] = mapped_column(
        String(GROUP_ICON_MAX), nullable=False, default="", server_default=text("''")
    )
    color: Mapped[str] = mapped_column(
        String(GROUP_COLOR_MAX), nullable=False, default="", server_default=text("''")
    )
    sort: Mapped[int] = mapped_column(
        Integer, nullable=False, default=SORT_DEFAULT, server_default=text(str(SORT_DEFAULT))
    )
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        timestamp(), nullable=False, default=utc_now, onupdate=utc_now
    )


__all__ = ["LlmProvidersSystemPromptGroup"]
