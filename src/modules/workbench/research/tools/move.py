"""The move tool — areas and notes carried into another research: how an oversized research is split
into several, or two are merged.

A thin adapter over ``crud.move``: one call, one transaction, everything or nothing. The type word
of each code picks what moves, as it picks what goes for ``delete``: an area with its searches and
sources, a note alone. A search or a source does not move apart from its area, a research is the
target rather than a code to move, and a bare code meets the same refusal naming the forms that
move. The list is checked before the database — 1 to ``MOVE_MAX`` codes, repeats folded — and the
target and every code that is missing or in the trash come back «not found» in one refusal.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.research.codes import tagged
from src.modules.research.constants import AREA_CODE_PREFIX, NOTE_CODE_PREFIX, RESEARCH_CODE_PREFIX
from src.modules.research.crud import move as move_crud
from src.modules.workbench.research.codes import bare_code, code_prefix, strip_prefix
from src.modules.workbench.research.dto import AgentMoved, AgentMovedArea, AgentMovedNote
from src.modules.workbench.research.refusals import not_found

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP

MOVE_MAX = 50


def _not_movable(code: str) -> str:
    return (
        f"move takes {AREA_CODE_PREFIX}@ and {NOTE_CODE_PREFIX}@ codes; {code} is neither. A search or "
        "a source moves with its area; the research to move into goes in research_code."
    )


def _split(codes: list[str]) -> tuple[list[str], list[str]]:
    """The bare codes of the areas and of the notes, in the order sent, each once; a code of any
    other form is refused."""
    areas: list[str] = []
    notes: list[str] = []
    by_prefix = {AREA_CODE_PREFIX: areas, NOTE_CODE_PREFIX: notes}
    for code in codes:
        bucket = by_prefix.get(code_prefix(code))
        if bucket is None:
            raise ValueError(_not_movable(code))
        bucket.append(strip_prefix(code) or "")
    return list(dict.fromkeys(areas)), list(dict.fromkeys(notes))


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def move(codes: list[str], research_code: str) -> AgentMoved:
        """Move areas and notes to another research — to split an oversized research into several,
        or to merge two.

        An area moves with everything under it: its searches and their sources, reviews included. A
        note moves alone. All the codes move in one transaction: if any of them is not found,
        nothing moves. A code already in the target research stays as it is and comes back as
        unchanged.

        Texts are not touched: a body that cites a moved area, note or source keeps its codes, and
        they keep leading to the same entities. To split a research, research_create each part,
        move its areas and notes into it, then write its body from its areas.

        Searches and sources do not move on their own — move their area. Web search runs and pages
        are shared by all researches and stay as they are.

        Args:
            codes: RESEARCH_AREA@ and RESEARCH_NOTE@ codes, mixed, 1 to 50.
            research_code: The research to move them to.
        """
        if not 1 <= len(codes) <= MOVE_MAX:
            raise ValueError(f"Pass 1 to {MOVE_MAX} codes, got {len(codes)}.")
        area_codes, note_codes = _split(codes)
        target = bare_code(research_code, RESEARCH_CODE_PREFIX) or ""
        outcome = await move_crud.move_to_research(target, area_codes=area_codes, note_codes=note_codes)
        if outcome.missing:
            refusals = " ".join(str(not_found(prefix, bare)) for prefix, bare in outcome.missing)
            raise ValueError(f"{refusals} Nothing was moved.")
        return AgentMoved(
            areas=[AgentMovedArea.model_validate(area) for area in outcome.areas],
            notes=[AgentMovedNote.model_validate(note) for note in outcome.notes],
            unchanged=[tagged(prefix, bare) for prefix, bare in outcome.unchanged],
        )


__all__ = ["MOVE_MAX", "register"]
