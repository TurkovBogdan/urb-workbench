"""CRUD for ``TasksNote`` — task notes: markdown documents written at a task.

A note is the task's own row: its title, description and text, the task it belongs to and its
place among the task's notes. A task of any type keeps notes — a plan is a ``standard`` thing, a
schema next to a short job is not.

Reads hide logically deleted notes unless ``include_deleted`` is passed; a task's bin is read by
``task_note_list_deleted``, and only a person takes a note out of it (``task_note_restore``).

Over a limit is refused with the numbers, never cut (``text.fit``): the end of a document is where
its point or its file list sits, and a silent cut takes exactly that. Writes go through the ORM,
not bulk ``update()``: the change feed takes its events from the session's objects.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.tasks.codes import new_code, tagged
from src.modules.tasks.constants import (
    NOTE_BODY_MAX,
    NOTE_CODE_PREFIX,
    NOTE_DESCRIPTION_MAX,
    NOTE_TITLE_MAX,
    SORT_DEFAULT,
    SORT_STEP,
    TASK_CODE_PREFIX,
)
from src.modules.tasks.crud.file import task_files_take
from src.modules.tasks.errors import TASK_DELETED, TaskRuleError
from src.modules.tasks.file_owner import release_task_files, task_files_lock
from src.modules.tasks.models.note import TasksNote
from src.modules.tasks.models.task import TasksTask
from src.modules.tasks.rules import task_accepts_edits
from src.modules.tasks.text import fit


def _title(value: str) -> str:
    title = fit(value.strip(), NOTE_TITLE_MAX, "Note title")
    if not title:
        raise ValueError("Note title is empty — a note is found by its title in every list.")
    return title


def _document(*, title: str, description: str | None, body: str | None) -> dict[str, str]:
    """The document's fields, each checked — before any row is touched."""
    return {
        "title": _title(title),
        "description": fit(description, NOTE_DESCRIPTION_MAX, "Note description"),
        "body": fit(body, NOTE_BODY_MAX, "Note body"),
    }


async def _sort_at_end(s, task_code: str) -> int:
    """A position below every note of the task; the first one gets ``SORT_DEFAULT``."""
    stmt = select(func.min(TasksNote.sort)).where(TasksNote.task_code == task_code)
    lowest = (await s.execute(stmt)).scalar_one_or_none()
    return SORT_DEFAULT if lowest is None else lowest - SORT_STEP


async def task_note_add(
    *, task_code: str, title: str, description: str | None = None, body: str | None = None
) -> TasksNote:
    """Create a note of a live task, at the end of its notes. A refusal writes nothing."""
    async with write_scope() as s:
        task = await s.get(TasksTask, task_code)
        if task is None or task.deleted_at is not None:
            raise ValueError(
                f"Task {tagged(TASK_CODE_PREFIX, task_code)} does not exist (or is deleted) — a "
                "task note always belongs to a live task."
            )
        document = _document(title=title, description=description, body=body)
        row = TasksNote(
            code=new_code(), task_code=task_code, sort=await _sort_at_end(s, task_code), **document
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def task_note_put(
    code: str,
    *,
    task_code: str,
    sort: int,
    title: str,
    description: str = "",
    body: str = "",
    created_at: datetime | None = None,
    session: AsyncSession,
) -> TasksNote:
    """Write a note under a code it already has — created, or overwritten and taken out of the bin.

    For a note coming back from another installation with the code its texts quote: it lands in
    the task the import puts it into, at the archive's place. The limits are ``task_note_add``'s,
    checked before the row is touched; ``session`` is the import's open write transaction.
    """
    document = _document(title=title, description=description, body=body)
    row = await session.get(TasksNote, code)
    if row is None:
        row = TasksNote(code=code, task_code=task_code, sort=sort, **document)
        if created_at is not None:
            row.created_at = created_at
        session.add(row)
    else:
        for field, value in document.items():
            setattr(row, field, value)
        row.task_code = task_code
        row.sort = sort
        row.deleted_at = None
    await session.flush()
    return row


async def task_note_get(code: str, *, include_deleted: bool = False) -> TasksNote | None:
    """One note, whole, of whichever task: a caller on a task's route checks ``task_code``."""
    stmt = select(TasksNote).where(TasksNote.code == code)
    if not include_deleted:
        stmt = stmt.where(TasksNote.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(stmt)).scalar_one_or_none()


async def _notes_in_order(task_code: str, *, in_bin: bool) -> list[TasksNote]:
    """The task's notes on one side of the bin, top to bottom, without ``body``.

    The body stays unloaded and raises on access: a list that quietly pulled every 64K text would
    cost exactly what a list exists to avoid.
    """
    on_that_side = TasksNote.deleted_at.is_not(None) if in_bin else TasksNote.deleted_at.is_(None)
    stmt = (
        select(TasksNote)
        .where(TasksNote.task_code == task_code, on_that_side)
        .order_by(TasksNote.sort.desc(), TasksNote.created_at.asc(), TasksNote.code.asc())
        .options(defer(TasksNote.body, raiseload=True))
    )
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


async def task_note_list(task_code: str) -> list[TasksNote]:
    """The task's live notes, top to bottom, without ``body`` — the list a task shows."""
    return await _notes_in_order(task_code, in_bin=False)


async def task_note_list_deleted(task_code: str) -> list[TasksNote]:
    """The task's notes in the bin, in the list's order and without ``body``.

    The order is the one they come back in: a restore keeps a note's ``sort``, so each one shows
    where it stood among the live notes.
    """
    return await _notes_in_order(task_code, in_bin=True)


async def task_note_update(
    code: str,
    *,
    title: str | None = None,
    description: str | None = None,
    body: str | None = None,
) -> TasksNote | None:
    """Update the given fields (``None`` = leave alone, ``""`` = clear); ``body`` is whole.

    ``None`` — no such live note: a deleted one is not editable, ``task_note_restore`` first.
    Every value is checked before the row is touched, so a refusal leaves the note as it was.
    """
    values: dict[str, str] = {}
    if title is not None:
        values["title"] = _title(title)
    if description is not None:
        values["description"] = fit(description, NOTE_DESCRIPTION_MAX, "Note description")
    if body is not None:
        values["body"] = fit(body, NOTE_BODY_MAX, "Note body")
    async with write_scope() as s:
        row = await s.get(TasksNote, code)
        if row is None or row.deleted_at is not None:
            return None
        for field, value in values.items():
            setattr(row, field, value)
        await s.flush()
        await s.refresh(row)
    return row


async def task_note_delete(code: str) -> bool:
    """Put a note in the bin; ``True`` — the row existed. A second delete keeps the first mark.

    The files attached at the note stay in the task, for a restore. The final deletion is
    ``task_note_purge``.
    """
    async with write_scope() as s:
        row = await s.get(TasksNote, code)
        if row is None:
            return False
        if row.deleted_at is None:
            row.deleted_at = utc_now()
    return True


async def task_note_restore(code: str) -> bool:
    """Take a note out of the bin; ``True`` — it was deleted and has been brought back.

    It comes back as it left: its text, its place (``sort``) and its files, which never left the
    task. A deleted task's note waits for the task — ``TaskRuleError`` ``TASK_DELETED``. The task is
    read in this transaction: one deleted between a caller's check and this write is caught here.
    """
    async with write_scope() as s:
        row = await s.get(TasksNote, code)
        if row is None or row.deleted_at is None:
            return False
        task = await s.get(TasksTask, row.task_code)
        if task is None or not task_accepts_edits(task):
            raise TaskRuleError(
                TASK_DELETED,
                f"Task {tagged(TASK_CODE_PREFIX, row.task_code)} is deleted — restore it first; "
                "its note comes back after it.",
            )
        row.deleted_at = None
    return True


async def task_note_task(code: str) -> str | None:
    """The task a note belongs to; ``None`` — no such note."""
    async with session_scope() as s:
        row = await s.get(TasksNote, code)
    return row.task_code if row else None


async def task_note_reorder(task_code: str, codes: list[str]) -> None:
    """Put the named notes of a task in this order, top to bottom.

    The order comes whole, as the person sees it after a drag: the cards are a grid, and naming a
    position by one neighbour does not say where a card in the next row went. Notes left out —
    deleted ones the page does not show — keep their place below. A code that is not this task's
    is refused, and nothing moves.
    """
    wanted = list(dict.fromkeys(codes))
    async with write_scope() as s:
        stmt = select(TasksNote).where(TasksNote.task_code == task_code)
        notes = {row.code: row for row in (await s.execute(stmt)).scalars().all()}
        foreign = [code for code in wanted if code not in notes]
        if foreign:
            raise ValueError(
                f"Not notes of {tagged(TASK_CODE_PREFIX, task_code)}: "
                f"{', '.join(tagged(NOTE_CODE_PREFIX, code) or '' for code in foreign)}."
            )
        top = SORT_DEFAULT + (len(wanted) - 1) * SORT_STEP
        for position, code in enumerate(wanted):
            notes[code].sort = top - position * SORT_STEP
        rest = [row for code, row in notes.items() if code not in wanted]
        for position, row in enumerate(sorted(rest, key=lambda row: -row.sort), start=len(wanted)):
            row.sort = top - position * SORT_STEP


async def task_note_purge(code: str) -> bool:
    """Delete a task note for good, with the files attached at it. ``True`` — the note was there.

    The only final deletion of a task note: the page and the agent delete a note softly, and a
    soft-deleted note keeps its files for a restore. The binding rows go in the same transaction,
    and the task's storage owner of each file is released after the commit — as in
    ``stage_delete``, whose file lock this holds from taking the rows to the release.
    """
    async with session_scope() as s:
        task_code = await s.scalar(select(TasksNote.task_code).where(TasksNote.code == code))
    if task_code is None:
        return False
    async with task_files_lock(task_code):
        async with write_scope() as s:
            row = await s.get(TasksNote, code)
            if row is None:
                return False
            taken = await task_files_take(s, note_code=code)
            await s.delete(row)
        await release_task_files(taken)
    return True


__all__ = [
    "task_note_add",
    "task_note_delete",
    "task_note_get",
    "task_note_list",
    "task_note_list_deleted",
    "task_note_purge",
    "task_note_put",
    "task_note_reorder",
    "task_note_restore",
    "task_note_task",
    "task_note_update",
]
