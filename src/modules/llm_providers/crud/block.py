"""CRUD of ``LlmProvidersBlock``.

Here live the person's blocks and the reading of the timeline. The blocks of a model's answer are
written together with their call in ``client.py``, in one transaction.

🔴 ``turn_index`` is issued as ``max + 1`` inside the writing transaction. On SQLite that is safe
(``BEGIN IMMEDIATE`` serialises the writers); on PostgreSQL two simultaneous turns of one session
may get the same number. A session is a dialogue with one interlocutor, so this is an accepted
limitation, not a defended invariant.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from src.core.database import session_scope, write_scope
from src.modules.llm_providers.constants import KIND_TEXT, ROLE_USER
from src.modules.llm_providers.models import LlmProvidersBlock


async def next_turn_index(s: Any, session_id: int) -> int:
    """The session's next free ``turn_index`` — inside an already open transaction."""
    current = (
        await s.execute(
            select(func.max(LlmProvidersBlock.turn_index)).where(
                LlmProvidersBlock.session_id == session_id
            )
        )
    ).scalar()
    return 0 if current is None else int(current) + 1


async def block_list_by_session(session_id: int) -> list[LlmProvidersBlock]:
    """All the session's blocks in timeline order."""
    stmt = (
        select(LlmProvidersBlock)
        .where(LlmProvidersBlock.session_id == session_id)
        .order_by(LlmProvidersBlock.turn_index, LlmProvidersBlock.position)
    )
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


async def block_append_user_turn(
    session_id: int, text: str, images: list[dict[str, Any]]
) -> list[LlmProvidersBlock]:
    """The person's message as one turn: the text (if any), then the pictures in order.

    ``images`` is the ready content of the ``image`` blocks: a link to the storage file and its
    particulars, no bytes.
    """
    contents = ([{"type": KIND_TEXT, "text": text}] if text else []) + images
    async with write_scope() as s:
        turn_index = await next_turn_index(s, session_id)
        rows = [
            LlmProvidersBlock(
                session_id=session_id,
                completion_id=None,
                turn_index=turn_index,
                role=ROLE_USER,
                kind=content["type"],
                content=content,
                position=position,
            )
            for position, content in enumerate(contents)
        ]
        s.add_all(rows)
        await s.flush()
    return rows


__all__ = ["next_turn_index", "block_list_by_session", "block_append_user_turn"]
