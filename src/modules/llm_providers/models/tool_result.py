"""``llm_providers_blocks_tool_results`` — the result of a tool call.

The call is a ``tool_use`` block of a model turn, the result is what the model gets back in the
loop's next request. One result per call (a unique ``block_id``); deleting a session takes its
blocks, and the blocks take their results. When the history is replayed, a turn's results become
a message of ``tool_result`` blocks in the order of the calls
(``services/sessions.py::history_messages``): that message has no rows of its own in
``llm_providers_blocks``.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, ForeignKey, Integer, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import timestamp
from src.core.utils.date import utc_now


class LlmProvidersBlockToolResult(Base):
    __tablename__ = "llm_providers_blocks_tool_results"
    # The uniqueness on block_id also serves as the index of the foreign key's child side.
    __table_args__ = (
        UniqueConstraint("block_id", name="uq_llm_providers_blocks_tool_results_block_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    block_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey(
            "llm_providers_blocks.id",
            name="fk_llm_providers_blocks_tool_results_block_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    is_error: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), nullable=False, default=utc_now)


__all__ = ["LlmProvidersBlockToolResult"]
