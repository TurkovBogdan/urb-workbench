"""The refusal the research tools share — one wording for an entity the agent cannot reach.

A deleted entity waits in the trash until the person restores or purges it, and for the agent it is
as gone as a missing one: every tool answers both «not found», as urb-research did once a delete had
run. The noun leads and the code follows in its canonical form, so a refusal names exactly what to
look up again.
"""

from __future__ import annotations

from src.modules.research.codes import tagged
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    GROUP_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_QUERY_CODE_PREFIX,
)

_NOUNS = {
    GROUP_CODE_PREFIX: "Group",
    RESEARCH_CODE_PREFIX: "Research",
    AREA_CODE_PREFIX: "Area",
    NOTE_CODE_PREFIX: "Note",
    SOURCE_QUERY_CODE_PREFIX: "Search",
    SOURCE_DOCUMENT_CODE_PREFIX: "Source",
}


def not_found(prefix: str, bare: str | None) -> ValueError:
    """«<Noun> <CODE> not found.» — the entity is missing, or in the trash."""
    return ValueError(f"{_NOUNS[prefix]} {tagged(prefix, bare or '')} not found.")


__all__ = ["not_found"]
