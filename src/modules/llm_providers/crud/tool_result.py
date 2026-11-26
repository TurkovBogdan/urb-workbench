"""CRUD of ``LlmProvidersBlockToolResult``: the results of tool calls.

A result is written right after its call, in a transaction of its own: the calls of an answer run
one by one, and a tool changes data at the moment of the call. Writing at the end of the answer
would lose, on a crash of the process, the trace of the calls that had already run. A call without
a row is the one the turn broke off on.

The results of a whole session are read at once, in one query through its blocks: both the
history replay and the chat page's timeline take them.
"""

from __future__ import annotations

from sqlalchemy import select

from src.core.database import session_scope, write_scope
from src.modules.llm_providers.models import LlmProvidersBlock, LlmProvidersBlockToolResult
from src.modules.llm_providers.tools.base import ToolResult


async def tool_result_add(block_id: int, result: ToolResult) -> LlmProvidersBlockToolResult:
    row = LlmProvidersBlockToolResult(
        block_id=block_id,
        content=result.content,
        is_error=result.is_error,
        duration_ms=result.duration_ms,
    )
    async with write_scope() as s:
        s.add(row)
        await s.flush()
    return row


async def tool_results_by_session(session_id: int) -> dict[int, LlmProvidersBlockToolResult]:
    """The session's call results by the id of the ``tool_use`` block."""
    stmt = (
        select(LlmProvidersBlockToolResult)
        .join(LlmProvidersBlock, LlmProvidersBlock.id == LlmProvidersBlockToolResult.block_id)
        .where(LlmProvidersBlock.session_id == session_id)
    )
    async with session_scope() as s:
        return {row.block_id: row for row in (await s.execute(stmt)).scalars().all()}


__all__ = ["tool_result_add", "tool_results_by_session"]
