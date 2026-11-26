"""The order of a row and its renumbering — one rule for the groups and for the prompts inside a
group.

A bigger ``sort`` stands higher, equal ones by title, then by id. The order is computed here, in
Python, never by ``ORDER BY title``: SQLite compares bytes — capitals before small letters, Latin
before Cyrillic — and PostgreSQL by its collation, while the screen compares lower-cased titles
(``prompts.ts::byDisplayOrder``). New rows all take ``SORT_DEFAULT``, so ties are the usual case,
and a tie broken one way here and another way on the screen sends a move named by its on-screen
neighbour to the wrong place.

After an insert the whole row is rewritten from the top down in steps of ``SORT_STEP`` from
``SORT_DEFAULT + (n-1)·SORT_STEP``, and only the rows whose value really changed are written.
Groups and prompts in a group number in units and tens, so the cheap arithmetic of «split the gap
in half» does not pay off: it adds a second branch for a gap that ran out, and that branch lives
untested until the day it breaks.
"""

from __future__ import annotations

from typing import Protocol, Sequence

from src.modules.llm_providers.constants import SORT_DEFAULT, SORT_STEP


class _Sorted(Protocol):
    sort: int


class _Displayed(_Sorted, Protocol):
    title: str
    id: int


def title_key(title: str | None) -> bytes:
    """A title the way the screen compares it: lower-cased, then UTF-16 unit by unit — what
    JavaScript's ``<`` does on ``toLowerCase()`` strings."""
    return (title or "").lower().encode("utf-16-be")


def display_key(row: _Displayed) -> tuple[int, bytes, int]:
    """The place of a group, or of a prompt in its group, in the display order."""
    return (-row.sort, title_key(row.title), row.id)


def renumber(ordered: Sequence[_Sorted]) -> None:
    """Give the row its ``sort`` in the order it stands: the first one is the highest."""
    top = SORT_DEFAULT + (len(ordered) - 1) * SORT_STEP
    for position, item in enumerate(ordered):
        place = top - position * SORT_STEP
        if item.sort != place:
            item.sort = place


__all__ = ["display_key", "renumber", "title_key"]
