"""Reads for moving a handbook between installations — whole rows, deleted ones included.

A code in the bin is still a taken code, and one code space covers two tables: a handbook and a
page. Writes are not here — the import writes its rows in one transaction of its own
(``transfer/apply.py``).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select

from src.core.database import session_scope
from src.modules.handbook.models import Handbook, HandbookFile, HandbookMount, HandbookPage


def _codes(codes: Iterable[str]) -> list[str]:
    return sorted(set(codes))


async def rows_by_codes(model: Any, codes: Iterable[str]) -> dict[str, Any]:
    wanted = _codes(codes)
    if not wanted:
        return {}
    async with session_scope() as s:
        rows = (await s.execute(select(model).where(model.code.in_(wanted)))).scalars().all()
    return {row.code: row for row in rows}


async def pages_of(handbook_code: str) -> list[HandbookPage]:
    """Every page of the handbook, deleted ones too, parents before children, each row in order."""
    async with session_scope() as s:
        rows = (
            await s.execute(
                select(HandbookPage).where(HandbookPage.handbook_code == handbook_code)
            )
        ).scalars().all()
    children: dict[str | None, list[HandbookPage]] = {}
    for row in rows:
        children.setdefault(row.parent_code, []).append(row)
    for row_list in children.values():
        row_list.sort(key=lambda row: (-row.sort, row.created_at, row.code))
    ordered: list[HandbookPage] = []
    level = children.get(None, [])
    while level:
        ordered.extend(level)
        level = [child for row in level for child in children.get(row.code, [])]
    return ordered


async def bindings_of(page_codes: Iterable[str]) -> dict[tuple[str, str], HandbookFile]:
    wanted = _codes(page_codes)
    if not wanted:
        return {}
    async with session_scope() as s:
        rows = (
            await s.execute(select(HandbookFile).where(HandbookFile.page_code.in_(wanted)))
        ).scalars().all()
    return {(row.page_code, row.file_code): row for row in rows}


async def code_holders(
    codes: Iterable[str],
) -> tuple[dict[str, Handbook], dict[str, HandbookPage]]:
    """Which of the codes a handbook holds and which a page holds — one code space, two tables."""
    return await rows_by_codes(Handbook, codes), await rows_by_codes(HandbookPage, codes)


async def live_handbook_segments() -> dict[str, str]:
    """``segment → code`` of every live handbook."""
    async with session_scope() as s:
        rows = (
            await s.execute(select(Handbook).where(Handbook.deleted_at.is_(None)))
        ).scalars().all()
    return {row.segment: row.code for row in rows}


async def mount_of(handbook_code: str, workspace_code: str) -> HandbookMount | None:
    async with session_scope() as s:
        return await s.get(HandbookMount, (handbook_code, workspace_code))


__all__ = [
    "bindings_of",
    "code_holders",
    "live_handbook_segments",
    "mount_of",
    "pages_of",
    "rows_by_codes",
]
