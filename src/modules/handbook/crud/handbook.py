"""CRUD for ``Handbook`` — the interface creates, deletes and restores a handbook; its title,
description, segment and rules are edited by the interface and, where a mount allows, by the agent.

Each function owns its session. Reads hide soft-deleted rows unless ``include_deleted`` is passed.
``None`` / ``False`` means there is no such row; a broken rule is a ``ValueError`` that names the
rule and the numbers, raised before anything is written.

A soft-deleted handbook keeps its pages and mounts as they were: it simply disappears from every
canvas, and a restore brings it back where it stood. Its segment is freed meanwhile — so a restore
is refused while another live handbook holds it.
"""

from __future__ import annotations

from sqlalchemy import select

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.handbook.constants import (
    BODY_MAX,
    COLOR_MAX,
    DESCRIPTION_MAX,
    ICON_MAX,
    TITLE_MAX,
)
from src.modules.handbook.crud.code import handbook_new_code
from src.modules.handbook.crud.file import handbook_files_take
from src.modules.handbook.file_owner import release_pages_everywhere
from src.modules.handbook.models import Handbook, HandbookPage
from src.modules.handbook.rules import segment_problem
from src.modules.handbook.text import fit


def _segment(value: str) -> str:
    problem = segment_problem(value)
    if problem:
        raise ValueError(f"Handbook segment refused: {problem}.")
    return value


def _title(value: str) -> str:
    title = fit(value.strip(), TITLE_MAX, "Handbook title")
    if not title:
        raise ValueError(
            "Handbook title is empty — a handbook is found by its title in every list."
        )
    return title


async def _require_segment_free(s, segment: str, *, own_code: str | None = None) -> None:
    holder = await s.scalar(
        select(Handbook).where(Handbook.segment == segment, Handbook.deleted_at.is_(None))
    )
    if holder is not None and holder.code != own_code:
        raise ValueError(
            f"Handbook segment {segment!r} is taken by the handbook {holder.title!r} "
            f"(HANDBOOK@{holder.code}) — two handbooks with one segment could not be mounted "
            "side by side. Pick another segment."
        )


async def handbook_create(
    *,
    segment: str,
    title: str,
    description: str | None = None,
    body: str | None = None,
    color: str | None = None,
    icon: str | None = None,
) -> Handbook:
    """A new handbook, mounted nowhere yet."""
    values = {
        "segment": _segment(segment),
        "title": _title(title),
        "description": fit(description, DESCRIPTION_MAX, "Handbook description"),
        "body": fit(body, BODY_MAX, "Handbook rules"),
        "color": fit(color, COLOR_MAX, "Handbook color"),
        "icon": fit(icon, ICON_MAX, "Handbook icon"),
    }
    async with write_scope() as s:
        await _require_segment_free(s, values["segment"])
        row = Handbook(code=await handbook_new_code(s), **values)
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def handbook_get(code: str, *, include_deleted: bool = False) -> Handbook | None:
    stmt = select(Handbook).where(Handbook.code == code)
    if not include_deleted:
        stmt = stmt.where(Handbook.deleted_at.is_(None))
    async with session_scope() as s:
        return await s.scalar(stmt)


async def handbook_get_by_segment(segment: str) -> Handbook | None:
    """The live handbook with this segment — the first segment of a path."""
    async with session_scope() as s:
        return await s.scalar(
            select(Handbook).where(Handbook.segment == segment, Handbook.deleted_at.is_(None))
        )


async def handbook_list(*, include_deleted: bool = False) -> list[Handbook]:
    """Every handbook, in the person's order (higher ``sort`` first)."""
    stmt = select(Handbook).order_by(Handbook.sort.desc(), Handbook.code.asc())
    if not include_deleted:
        stmt = stmt.where(Handbook.deleted_at.is_(None))
    async with session_scope() as s:
        return list((await s.scalars(stmt)).all())


async def handbook_update(
    code: str,
    *,
    segment: str | None = None,
    title: str | None = None,
    description: str | None = None,
    body: str | None = None,
    color: str | None = None,
    icon: str | None = None,
) -> Handbook | None:
    """Update the given fields (``None`` = leave alone). ``None`` — no such live handbook.

    A new segment renames the first segment of every path inside the handbook at once: paths are
    not stored, codes do not change, and every reference by code keeps working.
    """
    values: dict[str, str] = {}
    if segment is not None:
        values["segment"] = _segment(segment)
    if title is not None:
        values["title"] = _title(title)
    if description is not None:
        values["description"] = fit(description, DESCRIPTION_MAX, "Handbook description")
    if body is not None:
        values["body"] = fit(body, BODY_MAX, "Handbook rules")
    if color is not None:
        values["color"] = fit(color, COLOR_MAX, "Handbook color")
    if icon is not None:
        values["icon"] = fit(icon, ICON_MAX, "Handbook icon")
    async with write_scope() as s:
        row = await s.get(Handbook, code)
        if row is None or row.deleted_at is not None:
            return None
        if "segment" in values:
            await _require_segment_free(s, values["segment"], own_code=code)
        for field, value in values.items():
            setattr(row, field, value)
        await s.flush()
        await s.refresh(row)
    return row


async def handbook_delete(code: str, *, hard: bool = False) -> bool:
    """Delete a handbook: softly (the default) or with its pages and mounts. ``True`` — it
    existed.

    The hard path is no surface's, but it lets the pages' files go properly: their binding rows
    leave with the handbook, and every page is released from the storage after the commit.
    """
    gone: list[str] = []
    async with write_scope() as s:
        row = await s.get(Handbook, code)
        if row is None:
            return False
        if hard:
            gone = list(
                (
                    await s.scalars(
                        select(HandbookPage.code).where(HandbookPage.handbook_code == code)
                    )
                ).all()
            )
            await handbook_files_take(s, gone)
            await s.delete(row)
        elif row.deleted_at is None:
            row.deleted_at = utc_now()
    await release_pages_everywhere(gone)
    return True


async def handbook_restore(code: str) -> bool:
    """Bring a deleted handbook back. ``True`` — it is back; a taken segment refuses the restore."""
    async with write_scope() as s:
        row = await s.get(Handbook, code)
        if row is None or row.deleted_at is None:
            return False
        await _require_segment_free(s, row.segment)
        row.deleted_at = None
    return True


__all__ = [
    "handbook_create",
    "handbook_delete",
    "handbook_get",
    "handbook_get_by_segment",
    "handbook_list",
    "handbook_restore",
    "handbook_update",
]
