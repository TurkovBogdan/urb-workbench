"""CRUD of ``ResearchNote`` — the typed notes of a research. Each function owns its session.

A note is a small artifact of the working memory: a mandatory ``kind`` plus a title, a
description and a body. The kind is checked here, before the row — the ``CHECK`` in the database
is the safety net, not the answer. A title or a description longer than its column, or a field
holding a control character, is refused (``fit``, ``clean``); the body has no limit. A note is made
under a live research only; it holds nothing, so its deletion takes nothing
with it, and its restore under a deleted research is refused.
"""

from __future__ import annotations

from sqlalchemy import select

from src.core.database import session_scope, write_scope
from src.modules.research.constants import NOTE_DESCRIPTION_MAX, NOTE_KINDS, NOTE_TITLE_MAX
from src.modules.research.crud.common import clean, fit, free_code
from src.modules.research.crud.tree import fresh_stamp, require_live_research, shown_with_research
from src.modules.research.models import Research, ResearchNote


def checked_kind(kind: str) -> str:
    """``kind`` when it is one of ``NOTE_KINDS``; otherwise a refusal listing them."""
    if kind not in NOTE_KINDS:
        allowed = ", ".join(repr(value) for value in NOTE_KINDS)
        raise ValueError(f"Unknown note kind {kind!r}. Allowed: {allowed}.")
    return kind


async def note_create(
    *,
    research_code: str,
    kind: str,
    title: str,
    description: str | None = None,
    body: str | None = None,
) -> ResearchNote:
    """A new note of a live research."""
    checked_kind(kind)
    async with write_scope() as s:
        await require_live_research(s, research_code)
        row = ResearchNote(
            code=await free_code(s, ResearchNote),
            research_code=research_code,
            kind=kind,
            title=fit(title, NOTE_TITLE_MAX, "Note title"),
            description=fit(description, NOTE_DESCRIPTION_MAX, "Note description", prose=True),
            body=clean(body, "Note body", prose=True) or "",
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def note_get(code: str, *, include_deleted: bool = False) -> ResearchNote | None:
    statement = select(ResearchNote).where(ResearchNote.code == code)
    if not include_deleted:
        statement = statement.where(ResearchNote.deleted_at.is_(None))
    async with session_scope() as s:
        return (await s.execute(statement)).scalar_one_or_none()


async def notes_any(codes: list[str]) -> list[ResearchNote]:
    """Notes by codes, deleted ones included — for the previews of their codes."""
    if not codes:
        return []
    async with session_scope() as s:
        return list(await s.scalars(select(ResearchNote).where(ResearchNote.code.in_(codes))))


async def note_list_by_research(
    research_code: str, *, kind: str | None = None, include_deleted: bool = False
) -> list[ResearchNote]:
    """The notes of a research in the order they were made, of one kind when ``kind`` is given."""
    statement = select(ResearchNote).where(ResearchNote.research_code == research_code)
    if kind is not None:
        statement = statement.where(ResearchNote.kind == checked_kind(kind))
    if not include_deleted:
        statement = statement.where(ResearchNote.deleted_at.is_(None))
    statement = statement.order_by(ResearchNote.created_at.asc(), ResearchNote.code.asc())
    async with session_scope() as s:
        return list(await s.scalars(statement))


async def note_update(
    code: str,
    *,
    kind: str | None = None,
    title: str | None = None,
    description: str | None = None,
    body: str | None = None,
) -> ResearchNote | None:
    """Change the fields passed (``None`` — keep; the body without a limit); ``None`` — no live
    note."""
    if kind is not None:
        checked_kind(kind)
    async with write_scope() as s:
        row = await s.get(ResearchNote, code)
        if row is None or row.deleted_at is not None:
            return None
        if kind is not None:
            row.kind = kind
        if title is not None:
            row.title = fit(title, NOTE_TITLE_MAX, "Note title")
        if description is not None:
            row.description = fit(description, NOTE_DESCRIPTION_MAX, "Note description", prose=True)
        if body is not None:
            row.body = clean(body, "Note body", prose=True)
        await s.flush()
        await s.refresh(row)
    return row


async def note_delete(code: str, *, hard: bool = False) -> bool:
    """Delete a note — soft by default. ``True`` — it existed."""
    async with write_scope() as s:
        row = await s.get(ResearchNote, code)
        if row is None:
            return False
        if hard:
            await s.delete(row)
        elif row.deleted_at is None:
            row.deleted_at = await fresh_stamp(s, ())
    return True


async def note_restore(code: str) -> bool:
    """Clear the deletion mark. ``True`` — the note was deleted and is back; under a deleted
    research — a refusal naming the research."""
    async with write_scope() as s:
        row = await s.get(ResearchNote, code)
        if row is None or row.deleted_at is None:
            return False
        await require_live_research(s, row.research_code)
        row.deleted_at = None
    return True


async def note_bodies_by_research(
    research_code: str, *, include_deleted: bool = False
) -> list[tuple[str, str]]:
    """``(code, body)`` of a research's notes — the corpus of the deep search."""
    statement = select(ResearchNote.code, ResearchNote.body).where(
        ResearchNote.research_code == research_code
    )
    if not include_deleted:
        statement = statement.where(ResearchNote.deleted_at.is_(None))
    async with session_scope() as s:
        return [(code, body) for code, body in (await s.execute(statement)).all()]


async def note_search_texts() -> list[tuple[str, str]]:
    """``(research_code, the note's whole text in one string)`` for every note its research's page
    shows. What a note consists of for the search its CRUD knows: a column added here is searched
    at once."""
    statement = (
        select(ResearchNote.research_code, ResearchNote.title, ResearchNote.description, ResearchNote.body)
        .join(Research, Research.code == ResearchNote.research_code)
        .where(shown_with_research(ResearchNote))
    )
    async with session_scope() as s:
        rows = (await s.execute(statement)).all()
    return [(research_code, "\n".join(filter(None, texts))) for research_code, *texts in rows]


__all__ = [
    "checked_kind",
    "note_bodies_by_research",
    "note_create",
    "note_delete",
    "note_get",
    "note_list_by_research",
    "note_restore",
    "note_search_texts",
    "note_update",
    "notes_any",
]
