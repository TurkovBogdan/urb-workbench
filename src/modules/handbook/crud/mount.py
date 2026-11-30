"""CRUD for ``HandbookMount`` — a handbook's entry in a workspace: whether it is switched on there,
its place in the workspace's order, and whether the agent may write. Only the person mounts; the
agent reads the switched-on ones as its canvas.

**The order is the workspace's, over every handbook.** The person arranges all handbooks in a
workspace, the ones in use and the ones set aside, and switching one on or off must not move it:
so switching off keeps the row (``enabled = false``) with its place, and switching on again finds
it there. A handbook never placed in the workspace has no row; it stands after the placed ones, by
title, and gets a row the first time it is switched on or moved.

A mount of a soft-deleted handbook stays in the table and is not part of the canvas: restoring the
handbook puts it back in every workspace it was mounted into, with the same rights.
"""

from __future__ import annotations

from sqlalchemy import func, select

from src.core.database import session_scope, write_scope
from src.modules.handbook.constants import SORT_DEFAULT, SORT_STEP
from src.modules.handbook.models import Handbook, HandbookMount
from src.modules.workspace.models import Workspace


def _live_mounts(workspace_code: str):
    """The canvas: switched-on rows of live handbooks, in the workspace's order."""
    return (
        select(HandbookMount, Handbook)
        .join(Handbook, Handbook.code == HandbookMount.handbook_code)
        .where(
            HandbookMount.workspace_code == workspace_code,
            HandbookMount.enabled.is_(True),
            Handbook.deleted_at.is_(None),
        )
        .order_by(HandbookMount.sort.desc(), HandbookMount.handbook_code.asc())
    )


async def _bottom_sort(s, workspace_code: str) -> int:
    lowest = await s.scalar(
        select(func.min(HandbookMount.sort)).where(HandbookMount.workspace_code == workspace_code)
    )
    return SORT_DEFAULT if lowest is None else lowest - SORT_STEP


async def _ordered(
    s, workspace_code: str, *, include_deleted: bool = False
) -> list[tuple[Handbook, HandbookMount | None]]:
    """Every handbook in the workspace's order: placed ones by their row, then the never-placed."""
    handbook_stmt = select(Handbook)
    if not include_deleted:
        handbook_stmt = handbook_stmt.where(Handbook.deleted_at.is_(None))
    handbooks = {handbook.code: handbook for handbook in (await s.scalars(handbook_stmt)).all()}
    rows = (
        await s.scalars(
            select(HandbookMount)
            .where(HandbookMount.workspace_code == workspace_code)
            .order_by(HandbookMount.sort.desc(), HandbookMount.handbook_code.asc())
        )
    ).all()
    placed = [
        (handbooks[row.handbook_code], row) for row in rows if row.handbook_code in handbooks
    ]
    seen = {row.handbook_code for row in rows}
    rest = sorted(
        (handbook for code, handbook in handbooks.items() if code not in seen),
        key=lambda handbook: (handbook.title.casefold(), handbook.code),
    )
    return [*placed, *((handbook, None) for handbook in rest)]


async def mount_add(
    handbook_code: str, workspace_code: str, *, agent_can_edit: bool = True
) -> HandbookMount:
    """Switch a live handbook on in a live workspace — where it stood, or at the bottom if it never
    stood there."""
    async with write_scope() as s:
        handbook = await s.get(Handbook, handbook_code)
        if handbook is None or handbook.deleted_at is not None:
            raise ValueError(
                f"HANDBOOK@{handbook_code} is not a live handbook — nothing to mount."
            )
        workspace = await s.get(Workspace, workspace_code)
        if workspace is None or workspace.deleted_at is not None:
            raise ValueError(f"WORKSPACE@{workspace_code} is not a live workspace.")
        row = await s.get(HandbookMount, (handbook_code, workspace_code))
        if row is not None and row.enabled:
            raise ValueError(
                f"The handbook {handbook.title!r} is already mounted into {workspace.title!r}."
            )
        if row is None:
            row = HandbookMount(
                handbook_code=handbook_code,
                workspace_code=workspace_code,
                agent_can_edit=agent_can_edit,
                sort=await _bottom_sort(s, workspace_code),
            )
            s.add(row)
        row.enabled = True
        await s.flush()
        await s.refresh(row)
    return row


async def mount_remove(handbook_code: str, workspace_code: str) -> bool:
    """Switch off, keeping the place and dropping the agent's right to write — switching back on
    does not hand it back. ``True`` — the handbook was switched on there."""
    async with write_scope() as s:
        row = await s.get(HandbookMount, (handbook_code, workspace_code))
        if row is None or not row.enabled:
            return False
        row.enabled = False
        row.agent_can_edit = False
    return True


async def mount_set_agent_can_edit(
    handbook_code: str, workspace_code: str, value: bool
) -> HandbookMount | None:
    """The agent's right — on a switched-on handbook only; ``None`` — not mounted there."""
    async with write_scope() as s:
        row = await s.get(HandbookMount, (handbook_code, workspace_code))
        if row is None or not row.enabled:
            return None
        row.agent_can_edit = value
        await s.flush()
        await s.refresh(row)
    return row


async def mount_get(handbook_code: str, workspace_code: str) -> HandbookMount | None:
    """The mount through which a workspace sees a handbook; ``None`` — not visible there.

    A switched-off or deleted handbook is not visible: this is the check both surfaces ask before
    showing or writing anything of a handbook.
    """
    async with session_scope() as s:
        row = await s.execute(
            _live_mounts(workspace_code).where(HandbookMount.handbook_code == handbook_code)
        )
        found = row.first()
    return found[0] if found else None


async def mount_list(workspace_code: str) -> list[tuple[HandbookMount, Handbook]]:
    """The canvas of a workspace: its switched-on live handbooks, in the workspace's order."""
    async with session_scope() as s:
        return [tuple(row) for row in (await s.execute(_live_mounts(workspace_code))).all()]


async def workspace_handbooks(
    workspace_code: str, *, include_deleted: bool = False
) -> list[tuple[Handbook, HandbookMount | None]]:
    """Every handbook as this workspace orders it, with its row — switched on or off — or ``None``
    when it was never placed here."""
    async with session_scope() as s:
        return await _ordered(s, workspace_code, include_deleted=include_deleted)


async def mount_counts() -> dict[str, int]:
    """How many live workspaces each handbook is switched on in."""
    async with session_scope() as s:
        rows = await s.execute(
            select(HandbookMount.handbook_code, func.count())
            .join(Workspace, Workspace.code == HandbookMount.workspace_code)
            .where(Workspace.deleted_at.is_(None), HandbookMount.enabled.is_(True))
            .group_by(HandbookMount.handbook_code)
        )
        return {code: count for code, count in rows.all()}


async def mount_reorder(
    handbook_code: str, workspace_code: str, *, after_code: str | None
) -> list[tuple[Handbook, HandbookMount | None]] | None:
    """Place a handbook right after ``after_code`` in the workspace's order (``None`` — at the top),
    switched on or not, and renumber the whole order.

    Every handbook the order reaches gets a row (switched off if it had none) — a place is a row.
    The row is renumbered in ``SORT_STEP`` steps, as ``tasks`` does with siblings: an integer gap
    runs out after a dozen moves, an even row never does. ``None`` — no such live handbook.
    """
    async with write_scope() as s:
        if (await s.get(Workspace, workspace_code)) is None:
            return None
        order = await _ordered(s, workspace_code, include_deleted=True)
        moved = next((entry for entry in order if entry[0].code == handbook_code), None)
        if moved is None or moved[0].deleted_at is not None:
            return None
        if after_code is not None and all(handbook.code != after_code for handbook, _ in order):
            raise ValueError(
                f"HANDBOOK@{after_code} is not a handbook of this workspace's order."
            )
        order = [entry for entry in order if entry[0].code != handbook_code]
        at = (
            0
            if after_code is None
            else next(i for i, (handbook, _) in enumerate(order) if handbook.code == after_code)
            + 1
        )
        order.insert(at, moved)
        top = len(order) * SORT_STEP
        placed: list[tuple[Handbook, HandbookMount | None]] = []
        for index, (handbook, row) in enumerate(order):
            if row is None:
                row = HandbookMount(
                    handbook_code=handbook.code, workspace_code=workspace_code, enabled=False
                )
                s.add(row)
            row.sort = top - index * SORT_STEP
            placed.append((handbook, row))
        await s.flush()
    return await workspace_handbooks(workspace_code)


__all__ = [
    "mount_add",
    "mount_counts",
    "mount_get",
    "mount_list",
    "mount_remove",
    "mount_reorder",
    "mount_set_agent_can_edit",
    "workspace_handbooks",
]
