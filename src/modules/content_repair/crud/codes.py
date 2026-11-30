"""Every code a table holds — the map of codes is built of them (``code_map``)."""

from __future__ import annotations

from sqlalchemy import select

from src.core.database import session_scope


async def code_list_by_model(model: type) -> list[str]:
    """The codes of every row of ``model`` — deleted rows too."""
    async with session_scope() as s:
        return list((await s.execute(select(model.code))).scalars().all())


__all__ = ["code_list_by_model"]
