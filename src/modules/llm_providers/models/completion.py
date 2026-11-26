"""``llm_providers_completions`` — one provider call, successful or not.

A row is written for a refusal too: a call that never reached an answer still happened, and the
question «why did this dialogue break off» is asked about exactly that call. ``usage`` holds the
normalised token counters plus the provider's raw object under ``raw``.

``turn_index`` is the call's turn: for a success, the turn of its blocks; for a refusal, the turn
an answer would have taken (the next free one at the moment of the refusal). The timeline places
every call by it, a refusal too: the tool loop makes several calls per message. Rows older than
this column hold ``NULL``; then a message had exactly one call, and the timeline places them by
that rule.

``system_prompt`` is the library code of the system prompt the call ran under: ``''`` — no
prompt, ``NULL`` — not recorded (calls older than this column, and a turn with its own
``system``). The timeline marks by it where the chat's prompt changed; renaming the code in the
library carries these records over too.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import json_value, timestamp
from src.core.utils.date import utc_now
from src.modules.llm_providers.constants import (
    ERROR_TYPE_MAX,
    FINISH_REASON_MAX,
    MODEL_MAX,
    PROMPT_CODE_MAX,
    PROVIDER_MAX,
    RESPONSE_ID_MAX,
    STATUS_MAX,
)


class LlmProvidersCompletion(Base):
    __tablename__ = "llm_providers_completions"
    __table_args__ = (
        Index("ix_llm_providers_completions_session_created", "session_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    session_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey(
            "llm_providers_sessions.id",
            name="fk_llm_providers_completions_session_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    turn_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(PROVIDER_MAX), nullable=False)
    model: Mapped[str] = mapped_column(String(MODEL_MAX), nullable=False)
    system_prompt: Mapped[str | None] = mapped_column(String(PROMPT_CODE_MAX), nullable=True)
    status: Mapped[str] = mapped_column(String(STATUS_MAX), nullable=False)
    finish_reason: Mapped[str | None] = mapped_column(String(FINISH_REASON_MAX), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_type: Mapped[str | None] = mapped_column(String(ERROR_TYPE_MAX), nullable=True)
    provider_response_id: Mapped[str | None] = mapped_column(
        String(RESPONSE_ID_MAX), nullable=True
    )
    usage: Mapped[dict[str, Any]] = mapped_column(json_value(), nullable=False, default=dict)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)


__all__ = ["LlmProvidersCompletion"]
