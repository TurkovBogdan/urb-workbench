"""``llm_providers_system_prompt`` — a system prompt. It always lies in a group.

``code`` is the key the project's code takes the prompt by; it is unique across the whole table,
not within a group: moving a prompt to another group must not change how it is found.

A group is deleted only when empty (``RESTRICT``): a cascade would wipe all its prompts with one
click, and a prompt without a group does not exist by meaning.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, Text, UniqueConstraint
# Under its own name: the ``text`` column in the class body would shadow the function for the
# lines below it.
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.llm_providers.constants import (
    PROMPT_CODE_MAX,
    PROMPT_DESCRIPTION_MAX,
    PROMPT_TITLE_MAX,
    SORT_DEFAULT,
)


class LlmProvidersSystemPrompt(Base):
    __tablename__ = "llm_providers_system_prompt"
    __table_args__ = (
        UniqueConstraint("code", name="uq_llm_providers_system_prompt_code"),
        # Not ``…_group_sort``: that is already the name of the groups table's index, and an index
        # name in PostgreSQL is one per schema.
        Index("ix_llm_providers_system_prompt_by_group", "group_id", "sort"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    group_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey(
            "llm_providers_system_prompt_group.id",
            name="fk_llm_providers_system_prompt_group_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(PROMPT_CODE_MAX), nullable=False)
    title: Mapped[str] = mapped_column(String(PROMPT_TITLE_MAX), nullable=False)
    description: Mapped[str] = mapped_column(
        String(PROMPT_DESCRIPTION_MAX), nullable=False, default="", server_default=sql_text("''")
    )
    text: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default=sql_text("''"))
    sort: Mapped[int] = mapped_column(
        Integer, nullable=False, default=SORT_DEFAULT, server_default=sql_text(str(SORT_DEFAULT))
    )
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        timestamp(), nullable=False, default=utc_now, onupdate=utc_now
    )


__all__ = ["LlmProvidersSystemPrompt"]
