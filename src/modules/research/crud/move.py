"""Moving areas and notes into another research — how an oversized research is split into several,
or two are merged. The function owns its session.

An area moves with its branch: its searches and their sources repeat the research's code
(``research_code``) and follow it, the rows in the trash too — a search restored later must stand
under its area's research, not under the one the area left. A note moves alone. The texts are not
read: a code cited anywhere keeps leading to the same entity.

Everything moves in one transaction or nothing does. A target or a row that is missing or in the
trash writes nothing and comes back in ``Move.missing``; a row already in the target is left as it
is (``Move.unchanged``), so a repeated call succeeds. The target and the rows are read
``FOR UPDATE``: on PostgreSQL a search written while its area moves would otherwise take the old
research, and ``source_query_create`` reads the area the same way. SQLite queues the writers itself.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import write_scope
from src.modules.core_changes import UPDATED, mark_changes
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_ENTITY,
    SOURCE_QUERY_ENTITY,
)
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)

Code = tuple[str, str]
"""A code with its type word apart — ``(prefix, bare)``: a refusal names it in full."""


@dataclass(frozen=True)
class MovedArea:
    code: str
    from_research_code: str
    searches: int
    sources: int


@dataclass(frozen=True)
class MovedNote:
    code: str
    from_research_code: str


@dataclass(frozen=True)
class Move:
    """What a move did. ``missing`` — the target or the rows that are not there or are in the trash,
    and then nothing moved. Otherwise the areas and the notes that moved — an area with the number
    of live searches and sources that went with it — and the rows that were in the target already."""

    missing: tuple[Code, ...] = ()
    areas: tuple[MovedArea, ...] = ()
    notes: tuple[MovedNote, ...] = ()
    unchanged: tuple[Code, ...] = ()


async def move_to_research(
    research_code: str, *, area_codes: Sequence[str] = (), note_codes: Sequence[str] = ()
) -> Move:
    """Move the areas, each with its branch, and the notes into the research ``research_code``."""
    area_codes = list(dict.fromkeys(area_codes))
    note_codes = list(dict.fromkeys(note_codes))
    async with write_scope() as s:
        target = await s.get(Research, research_code, with_for_update=True)
        areas = await _live_locked(s, ResearchArea, area_codes)
        notes = await _live_locked(s, ResearchNote, note_codes)

        missing: list[Code] = []
        if target is None or target.deleted_at is not None:
            missing.append((RESEARCH_CODE_PREFIX, research_code))
        missing += [(AREA_CODE_PREFIX, code) for code in area_codes if code not in areas]
        missing += [(NOTE_CODE_PREFIX, code) for code in note_codes if code not in notes]
        if missing:
            return Move(missing=tuple(missing))

        moved_areas: list[MovedArea] = []
        moved_notes: list[MovedNote] = []
        unchanged: list[Code] = []
        for code in area_codes:
            area = areas[code]
            if area.research_code == research_code:
                unchanged.append((AREA_CODE_PREFIX, code))
                continue
            origin = area.research_code
            # Through the ORM, not a bulk statement: the change feed then names both the research
            # the area left and the one it joined, and both pages re-read themselves.
            area.research_code = research_code
            searches = await _carry(s, ResearchSourceQuery, code, research_code, SOURCE_QUERY_ENTITY)
            sources = await _carry(s, ResearchSourceDocument, code, research_code, SOURCE_DOCUMENT_ENTITY)
            moved_areas.append(MovedArea(code, origin, searches, sources))
        for code in note_codes:
            note = notes[code]
            if note.research_code == research_code:
                unchanged.append((NOTE_CODE_PREFIX, code))
                continue
            moved_notes.append(MovedNote(code, note.research_code))
            note.research_code = research_code
        await s.flush()
    return Move(areas=tuple(moved_areas), notes=tuple(moved_notes), unchanged=tuple(unchanged))


async def _live_locked(s: AsyncSession, model, codes: Sequence[str]) -> dict:
    """The live rows of ``codes`` by code, held until the transaction ends."""
    if not codes:
        return {}
    rows = await s.scalars(
        select(model).where(model.code.in_(codes), model.deleted_at.is_(None)).with_for_update()
    )
    return {row.code: row for row in rows}


async def _carry(s: AsyncSession, model, area_code: str, research_code: str, entity: str) -> int:
    """Give the rows of ``model`` under the area — the trashed ones too — the area's new research;
    the number of live rows among them."""
    rows = (await s.execute(select(model.code, model.deleted_at).where(model.area_code == area_code))).all()
    if not rows:
        return 0
    await s.execute(
        update(model)
        .where(model.area_code == area_code)
        .values(research_code=research_code)
        .execution_options(synchronize_session=False)
    )
    mark_changes(s, entity, UPDATED, [row.code for row in rows])
    return sum(1 for row in rows if row.deleted_at is None)


__all__ = ["Code", "Move", "MovedArea", "MovedNote", "move_to_research"]
