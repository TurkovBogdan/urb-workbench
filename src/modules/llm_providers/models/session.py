"""``llm_providers_sessions`` — the root of a dialogue: its calls and timeline blocks hang off it."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import json_value, timestamp
from src.core.utils.date import utc_now
from src.modules.llm_providers.constants import STATUS_MAX, TITLE_MAX


class LlmProvidersSession(Base):
    __tablename__ = "llm_providers_sessions"
    __table_args__ = (Index("ix_llm_providers_sessions_created", "created_at"),)

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    type: Mapped[str] = mapped_column(String(STATUS_MAX), nullable=False)
    title: Mapped[str | None] = mapped_column(String(TITLE_MAX), nullable=True)
    status: Mapped[str] = mapped_column(String(STATUS_MAX), nullable=False)
    meta: Mapped[dict[str, Any]] = mapped_column(json_value(), nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        timestamp(), nullable=False, default=utc_now, onupdate=utc_now
    )


__all__ = ["LlmProvidersSession"]
