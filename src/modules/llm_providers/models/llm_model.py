"""``llm_providers_models`` — the registry of language models: what each can do, what it costs.

The key is ``provider@model``. Capabilities and prices are nullable on purpose: ``NULL`` means
«nobody said», not «cannot», and a sync with the provider fills in only such blanks — a manual
edit survives any later sync.

Prices are USD per 1M tokens. ``cached_price_input`` is the price of input read from the
provider's cache: xAI bills it at its own rate, and a fixed cache multiplier would be wrong for it.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Float, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now
from src.modules.llm_providers.constants import MODEL_CODE_MAX, MODEL_MAX, PROVIDER_MAX


class LlmProvidersModel(Base):
    __tablename__ = "llm_providers_models"
    __table_args__ = (Index("ix_llm_providers_models_provider", "provider"),)

    code: Mapped[str] = mapped_column(String(MODEL_CODE_MAX), primary_key=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    provider: Mapped[str] = mapped_column(String(PROVIDER_MAX), nullable=False)
    model: Mapped[str] = mapped_column(String(MODEL_MAX), nullable=False)

    input_text: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    input_image: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    input_audio: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    input_video: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    output_text: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    output_image: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    output_audio: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    output_video: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    supports_chat: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_function: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_structured: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_reasoning: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_temperature: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    context_window: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price_input: Mapped[float | None] = mapped_column(Float, nullable=True)
    cached_price_input: Mapped[float | None] = mapped_column(Float, nullable=True)
    price_output: Mapped[float | None] = mapped_column(Float, nullable=True)

    published_at: Mapped[datetime | None] = mapped_column(timestamp(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        timestamp(), nullable=False, default=utc_now, onupdate=utc_now
    )


__all__ = ["LlmProvidersModel"]
