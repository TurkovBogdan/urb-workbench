"""CRUD of ``LlmProvidersCompletion`` — reading only.

A call is not written here: a successful call is written together with its blocks in one
transaction (``client.py``), and separate CRUD inserts would lose that atomicity.
"""

from __future__ import annotations

from sqlalchemy import select

from src.core.database import session_scope
from src.modules.llm_providers.models import LlmProvidersCompletion


async def completion_get(completion_id: int) -> LlmProvidersCompletion | None:
    async with session_scope() as s:
        return await s.get(LlmProvidersCompletion, completion_id)


async def completion_list_by_session(session_id: int) -> list[LlmProvidersCompletion]:
    stmt = (
        select(LlmProvidersCompletion)
        .where(LlmProvidersCompletion.session_id == session_id)
        .order_by(LlmProvidersCompletion.created_at, LlmProvidersCompletion.id)
    )
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


__all__ = ["completion_get", "completion_list_by_session"]
