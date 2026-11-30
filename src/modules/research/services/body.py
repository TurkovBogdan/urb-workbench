"""The body editor — edits of an entity's markdown body, the entity named by its code's prefix.

A body belongs to ``RESEARCH@``, ``RESEARCH_AREA@`` and ``RESEARCH_NOTE@`` — a search holds links
only, a source's material is a page of web_search. The code picks the table, the row is loaded
live, a pure transform is applied to ``body`` and saved — in one transaction.

The transforms are pure functions over a string; an input error (not found, not unique) is a
``ValueError``. Most of them return a pair ``(new body, report)`` and go through ``apply_edit``:
what goes back is not the whole body but a **seam** — the window of the body on either side of
the insertion, the inserted text itself replaced by a placeholder. The caller sent the text; what
it lacks is how the insertion landed. A body has no limit, but the text of an edit is checked like
any text the module writes (``crud.common.clean``): a control character other than a tab or a line
break is refused.

A heading is looked for outside fenced code only: a ``# comment`` line inside a fence is no heading,
and the section holding the fence would otherwise end in its middle.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import NamedTuple, TypeVar

from src.core.database import write_scope
from src.modules.research.codes import code_prefix, strip_prefix
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    RESEARCH_CODE_PREFIX,
)
from src.modules.research.crud.common import clean
from src.modules.research.crud.tree import (
    require_live_area,
    require_live_note,
    require_live_research,
)
from src.modules.research.models import Research, ResearchArea, ResearchNote

_LIVE_OWNER = {
    RESEARCH_CODE_PREFIX: require_live_research,
    AREA_CODE_PREFIX: require_live_area,
    NOTE_CODE_PREFIX: require_live_note,
}


def _owner_loader(code: str):
    loader = _LIVE_OWNER.get(code_prefix(code))
    if loader is None:
        raise ValueError(
            f"Body editing is not supported for {code!r} — pass a "
            f"{RESEARCH_CODE_PREFIX}@ / {AREA_CODE_PREFIX}@ / {NOTE_CODE_PREFIX}@ code."
        )
    return loader


PREVIEW_WINDOW_CHARS = 128
SEAM_TEXT_PLACEHOLDER = "<text>"
SEAM_TRUNCATION_MARK = "…"
PREVIEW_ELISION_MARK = " … "


def _seam(before: str, after: str) -> str:
    """The seam of an edit: ``PREVIEW_WINDOW_CHARS`` characters of the body on either side of the
    inserted text, the text itself as a placeholder (the caller sent it, returning it is waste).

    ``…`` marks only a window cut in the middle of the body: the edge of the body shows by the
    window ending, and the two cases looking alike would leave the reader guessing.
    """
    head = before[-PREVIEW_WINDOW_CHARS:]
    tail = after[:PREVIEW_WINDOW_CHARS]
    opening = SEAM_TRUNCATION_MARK if len(before) > PREVIEW_WINDOW_CHARS else ""
    closing = SEAM_TRUNCATION_MARK if len(after) > PREVIEW_WINDOW_CHARS else ""
    return f"{opening}{head}{SEAM_TEXT_PLACEHOLDER}{tail}{closing}"


def _elided(text: str) -> str:
    """A preview of a fragment: its start and its end, ``PREVIEW_WINDOW_CHARS`` each, around an
    elision mark; a fragment shorter than two windows comes whole — the halves would repeat it."""
    if len(text) <= PREVIEW_WINDOW_CHARS * 2:
        return text
    return f"{text[:PREVIEW_WINDOW_CHARS]}{PREVIEW_ELISION_MARK}{text[-PREVIEW_WINDOW_CHARS:]}"


# ── pure transforms of a body ─────────────────────────────────────────────────
def _written(text: str) -> str:
    """The text an edit puts into the body, or a refusal naming its control character."""
    return clean(text, "Text", prose=True) or ""


def op_set(body: str, *, text: str) -> str:
    return _written(text)


def op_append(body: str, *, text: str, position: str) -> tuple[str, str]:
    text = _written(text)
    if position == "start":
        return text + body, _seam("", body)
    if position == "end":
        return body + text, _seam(body, "")
    raise ValueError("position must be 'start' or 'end'.")


def op_insert(body: str, *, text: str, anchor: str, position: str) -> tuple[str, str]:
    text = _written(text)
    count = body.count(anchor)
    if count == 0:
        raise ValueError(f"Anchor {anchor!r} not found in body.")
    if count > 1:
        raise ValueError(f"Anchor {anchor!r} occurs {count} times — must be unique.")
    index = body.index(anchor)
    if position == "before":
        return body[:index] + text + body[index:], _seam(body[:index], body[index:])
    if position == "after":
        cut = index + len(anchor)
        return body[:cut] + text + body[cut:], _seam(body[:cut], body[cut:])
    raise ValueError("position must be 'before' or 'after'.")


def _replaced(body: str, *, find: str, text: str) -> tuple[str, list[str]]:
    """Every occurrence of ``find`` replaced with ``text``; the new body and the seam of each
    occurrence, in document order.

    A seam is a window over the new body: its own occurrence stands as the placeholder, and a
    neighbouring one inside the window reads as the body reads now — a window over the old body
    would show it in a text the body no longer holds. Occurrences closer than a window share their
    text twice: gluing them would answer «how many were replaced» with a varying number of seams.
    """
    edited = body.replace(find, text)
    shift = len(text) - len(find)
    seams: list[str] = []
    at = body.find(find)
    while at != -1:
        start = at + len(seams) * shift
        seams.append(_seam(edited[:start], edited[start + len(text):]))
        at = body.find(find, at + len(find))
    return edited, seams


def _searchable(find: str) -> str:
    """An empty string occurs everywhere and never ends: ``find`` does not move past it, and the
    walk over the occurrences would run until the memory — and the server — run out."""
    if not find:
        raise ValueError("find must not be empty — pass the text to look for.")
    return find


def op_replace(body: str, *, find: str, text: str) -> tuple[str, list[str]]:
    """Replace the single occurrence of ``find``; the body and the seam of that replacement."""
    text = _written(text)
    count = body.count(_searchable(find))
    if count == 0:
        raise ValueError(f"{find!r} not found in body.")
    if count > 1:
        raise ValueError(f"{find!r} occurs {count} times — must be unique to replace.")
    return _replaced(body, find=find, text=text)


def op_replace_all(body: str, *, find: str, text: str) -> tuple[str, list[str]]:
    """Replace every occurrence of ``find``; the body and the seams of all of them, in order."""
    text = _written(text)
    edited, seams = _replaced(body, find=_searchable(find), text=text)
    if not seams:
        raise ValueError(f"{find!r} not found in body.")
    return edited, seams


HEADING_PATH_SEPARATOR = " > "

_FENCE_LINE = re.compile(r"^\s*(?P<marker>`{3,}|~{3,})(?P<info>.*)$")


def _heading_level(line: str) -> int:
    """The level of a markdown heading (the number of leading ``#``), or 0 when it is none."""
    stripped = line.lstrip()
    hashes = len(stripped) - len(stripped.lstrip("#"))
    if hashes == 0:
        return 0
    if len(stripped) == hashes or stripped[hashes] == " ":
        return hashes
    return 0


def _closes_fence(fence: re.Match[str], opened: str) -> bool:
    """A fence closes the open one: the same character, no shorter, and no language after it."""
    return (
        fence["marker"][0] == opened[0]
        and len(fence["marker"]) >= len(opened)
        and not fence["info"].strip()
    )


def _heading_levels(lines: Sequence[str]) -> list[int]:
    """The heading level of every line; 0 — no heading, a fenced one included."""
    levels = []
    opened = ""
    for line in lines:
        fence = _FENCE_LINE.match(line)
        if opened:
            if fence and _closes_fence(fence, opened):
                opened = ""
            levels.append(0)
        elif fence:
            opened = fence["marker"]
            levels.append(0)
        else:
            levels.append(_heading_level(line))
    return levels


class _Scope(NamedTuple):
    """A half-open range of lines the next segment of a path is looked for in."""

    start: int
    limit: int


def _block_end(levels: Sequence[int], start: int, limit: int) -> int:
    """The line where the block of heading ``start`` ends: the next heading of the same or a
    higher level, otherwise ``limit``."""
    level = levels[start]
    for index in range(start + 1, limit):
        if levels[index] and levels[index] <= level:
            return index
    return limit


def _block_scope(levels: Sequence[int], heading_index: int, outer: _Scope) -> _Scope:
    return _Scope(heading_index + 1, _block_end(levels, heading_index, outer.limit))


def _heading_matches(
    lines: Sequence[str], levels: Sequence[int], segment: str, scope: _Scope
) -> list[int]:
    """The lines inside ``scope`` equal to the segment as a whole (after ``strip``) — level too."""
    return [
        index
        for index in range(scope.start, scope.limit)
        if levels[index] and lines[index].strip() == segment
    ]


def _enclosing_heading(
    lines: Sequence[str], levels: Sequence[int], index: int, scope: _Scope
) -> str | None:
    """The nearest heading of a higher level whose block holds line ``index``."""
    for above in range(index - 1, scope.start - 1, -1):
        if levels[above] and levels[above] < levels[index]:
            return lines[above].strip()
    return None


def _path_example(
    lines: Sequence[str],
    levels: Sequence[int],
    segment: str,
    matches: Sequence[int],
    scope: _Scope,
    resolved: Sequence[str],
) -> str | None:
    """A path made of the body's own headings that would tell the duplicates apart; ``None`` — no
    enclosing heading tells them apart, and a path cannot help at all."""
    for index in matches:
        parent = _enclosing_heading(lines, levels, index, scope)
        if parent is None:
            continue
        parent_matches = _heading_matches(lines, levels, parent, scope)
        if len(parent_matches) != 1:
            continue
        inside_parent = _block_scope(levels, parent_matches[0], scope)
        if len(_heading_matches(lines, levels, segment, inside_parent)) == 1:
            return HEADING_PATH_SEPARATOR.join([*resolved, parent, segment])
    return None


def _segment_index(
    lines: Sequence[str],
    levels: Sequence[int],
    segment: str,
    scope: _Scope,
    resolved: Sequence[str],
) -> int:
    """The single line of a segment inside ``scope``; none and two are refusals.

    An ambiguity is a refusal, not the first match: a section taken silently would rewrite another
    than the one the caller meant, and nothing would tell.
    """
    if _heading_level(segment) == 0:
        raise ValueError(
            f"{segment!r} is not a markdown heading — every segment must carry its own '#', "
            f"e.g. '## Section{HEADING_PATH_SEPARATOR}### Subsection'."
        )
    matches = _heading_matches(lines, levels, segment, scope)
    where = f"inside {resolved[-1]!r}" if resolved else "in the body"
    if not matches:
        raise ValueError(f"Heading {segment!r} not found {where}.")
    if len(matches) > 1:
        example = _path_example(lines, levels, segment, matches, scope, resolved)
        if example is None:
            raise ValueError(
                f"Heading {segment!r} occurs {len(matches)} times {where} — it must name exactly "
                f"one section, and no enclosing heading tells these apart, so a path "
                f"({HEADING_PATH_SEPARATOR.join(('## Section', '### Subsection'))!r}) cannot "
                f"single one out either. Rename one of them, or replace the section holding them."
            )
        raise ValueError(
            f"Heading {segment!r} occurs {len(matches)} times {where} — it must name exactly one "
            f"section. Say which one with a path, segments separated by "
            f"{HEADING_PATH_SEPARATOR!r}: {example!r}."
        )
    return matches[0]


def _heading_index(lines: Sequence[str], levels: Sequence[int], heading: str) -> int:
    """The line of the heading ``heading`` names — a bare heading or a path ``A > B``.

    The first segment must be unique in the body, every next one unique inside the block of the
    previous, at any depth.
    """
    segments = [segment.strip() for segment in heading.split(HEADING_PATH_SEPARATOR)]
    scope = _Scope(0, len(lines))
    index = _segment_index(lines, levels, segments[0], scope, resolved=[])
    for depth, segment in enumerate(segments[1:], start=1):
        scope = _block_scope(levels, index, scope)
        index = _segment_index(lines, levels, segment, scope, resolved=segments[:depth])
    return index


class SectionCut(NamedTuple):
    """What an edit of a section cut out: a preview of the block, its full length and the heading
    that ended it (``None`` — the body did). The block is the section's text, without the blank
    lines that end it.

    The server reckons the boundary by the heading level, so what the caller cannot foresee is the
    reach of the cut: the block's tail and its length answer that directly, while a seam around
    the new text would look just as neat with a cut twice too wide.
    """

    removed: str
    removed_length: int
    stopped_at: str | None


def _text_end(lines: Sequence[str], start: int, end: int) -> int:
    """Where the text of the block ``start``–``end`` ends: right after its last line that is not
    blank. The blank lines past it are the gap before the next heading, or the end of the body."""
    text_end = end
    while text_end > start + 1 and not lines[text_end - 1].strip():
        text_end -= 1
    return text_end


def op_set_section(body: str, *, heading: str, text: str) -> tuple[str, SectionCut]:
    """Replace the section ``heading`` (from its line to the next heading of the same or a higher
    level, subsections included) with ``text``; the body and the block cut out.

    The blank lines that end the section — the gap before the next heading, or the end of the
    body — stay as they were, and the blank lines and spaces ending ``text`` are dropped: a text
    lands the same with them or without, and the same call made twice leaves the same body. An
    empty ``text`` takes the section out together with its gap.
    """
    text = _written(text)
    lines = body.split("\n")
    levels = _heading_levels(lines)
    start = _heading_index(lines, levels, heading)
    end = _block_end(levels, start, len(lines))
    text_end = _text_end(lines, start, end)
    removed = "\n".join(lines[start:text_end])
    cut = SectionCut(
        removed=_elided(removed),
        removed_length=len(removed),
        stopped_at=lines[end].strip() if end < len(lines) else None,
    )
    section = text.rstrip()
    if not section:
        return "\n".join(lines[:start] + lines[end:]), cut
    return "\n".join(lines[:start] + section.split("\n") + lines[text_end:]), cut


Entity = Research | ResearchArea | ResearchNote
Report = TypeVar("Report")


async def apply_edit(code: str, edit: Callable[[str], tuple[str, Report]]) -> tuple[Entity, Report]:
    """Apply ``edit(body) -> (new body, report)`` to the body of the entity ``code`` (prefixed).

    The updated row (its bare ``code``, ``body``, ``updated_at``) and the edit's report. A refusal
    — a prefix without a body, a missing or a deleted entity (``ResearchRuleError``), a failed
    transform — is a ``ValueError``, and nothing is written.
    """
    load_live = _owner_loader(code)
    async with write_scope() as s:
        row = await load_live(s, strip_prefix(code))
        row.body, report = edit(row.body or "")
        await s.flush()
        await s.refresh(row)
    return row, report


async def apply(code: str, mutate: Callable[[str], str]) -> Entity:
    """``apply_edit`` for an edit with nothing to report beyond the new body."""
    row, _ = await apply_edit(code, lambda body: (mutate(body), None))
    return row


__all__ = [
    "HEADING_PATH_SEPARATOR",
    "PREVIEW_ELISION_MARK",
    "PREVIEW_WINDOW_CHARS",
    "SEAM_TEXT_PLACEHOLDER",
    "SEAM_TRUNCATION_MARK",
    "SectionCut",
    "apply",
    "apply_edit",
    "op_append",
    "op_insert",
    "op_replace",
    "op_replace_all",
    "op_set",
    "op_set_section",
]
