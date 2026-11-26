"""``llm_providers_blocks`` — a content block of a session's timeline.

One row is one block (text / reasoning / tool_use / image). One turn is N rows sharing a
``turn_index``; the history is read as ``ORDER BY turn_index, position``. The blocks of a model's
answer point at their call (``completion_id``), the person's blocks do not.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import json_value, timestamp
from src.core.utils.date import utc_now
from src.modules.llm_providers.constants import (
    KIND_MAX,
    ROLE_MAX,
    TOOL_CALL_ID_MAX,
    TOOL_NAME_MAX,
)


class LlmProvidersBlock(Base):
    __tablename__ = "llm_providers_blocks"
    __table_args__ = (
        Index(
            "ix_llm_providers_blocks_session_turn_position",
            "session_id",
            "turn_index",
            "position",
        ),
        Index("ix_llm_providers_blocks_completion", "completion_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    session_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey(
            "llm_providers_sessions.id",
            name="fk_llm_providers_blocks_session_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    completion_id: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey(
            "llm_providers_completions.id",
            name="fk_llm_providers_blocks_completion_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(ROLE_MAX), nullable=False)
    kind: Mapped[str] = mapped_column(String(KIND_MAX), nullable=False)
    content: Mapped[dict[str, Any]] = mapped_column(json_value(), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tool_call_id: Mapped[str | None] = mapped_column(String(TOOL_CALL_ID_MAX), nullable=True)
    tool_name: Mapped[str | None] = mapped_column(String(TOOL_NAME_MAX), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)


__all__ = ["LlmProvidersBlock"]
