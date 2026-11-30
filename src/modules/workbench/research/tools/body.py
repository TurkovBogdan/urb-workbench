"""Body editor tools — edits of an entity's body, the entity named by its code's type word.

The dispatch and the transforms are ``research.services.body``'s; a body belongs to ``RESEARCH@``,
``RESEARCH_AREA@`` and ``RESEARCH_NOTE@``. What a tool returns follows one rule: what the agent
does not know yet. The text it sent does not come back in place of itself; instead comes the
**seam** — the window of the body on either side of the insertion, a placeholder where the text
went. A window of ``body_replace(mode='all')`` shows the body as it now reads, so a neighbouring
replacement inside it carries the new text. Two exceptions: ``body_set`` answers with a receipt
(the body is the sent text, there is no seam), and ``body_set_section`` with a preview of what it
cut — there the unpredictable part is the reach of the cut, not the joint.

The code in an answer is the canonical form of the one sent. An entity in the trash is refused by
the editor in words for the person («restore it first»); the agent reads the server's one «not
found» instead.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, TypeVar

from src.modules.research.errors import (
    AREA_DELETED,
    NOTE_DELETED,
    RESEARCH_DELETED,
    ResearchRuleError,
)
from src.modules.research.services import body as body_service
from src.modules.workbench.research.codes import code_prefix, strip_prefix, tagged
from src.modules.workbench.research.dto import (
    AgentBodyAdded,
    AgentBodyReplaced,
    AgentBodySectionSet,
    AgentBodySet,
)
from src.modules.workbench.research.refusals import not_found

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP

Report = TypeVar("Report")

_IN_THE_TRASH = (RESEARCH_DELETED, AREA_DELETED, NOTE_DELETED)


async def _edit(code: str, edit: Callable[[str], tuple[str, Report]]) -> tuple[str, Report]:
    """Apply ``edit`` to the body of ``code``; the canonical code of the entity and the report.

    The type word is read first: a code under a word no module hands out is refused before the
    editor reads anything."""
    prefix = code_prefix(code)
    try:
        row, report = await body_service.apply_edit(code, edit)
    except ResearchRuleError as error:
        if error.code in _IN_THE_TRASH:
            raise not_found(prefix, strip_prefix(code)) from error
        raise
    return tagged(prefix, row.code), report


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def body_set(code: str, text: str) -> AgentBodySet:
        """Replace the whole body of a RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@ entity with `text`.

        Markup — skill_get('body-markup'); a diagram in it — skill_get('mermaid').

        Returns a receipt only — the new length in characters, since the body is the text you
        just sent. To amend part of a body, use body_replace / body_set_section / body_add
        instead of rewriting it whole.

        Args:
            code: The entity whose body to replace (RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@;
                searches and sources have no editable body).
            text: The new body in markdown — everything there now is discarded.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
        """
        edited, length = await _edit(code, lambda body: (body_service.op_set(body, text=text), len(text)))
        return AgentBodySet(code=edited, length=length)

    @mcp.tool()
    async def body_replace(
        code: str, find: str, text: str, mode: str = "single"
    ) -> AgentBodyReplaced:
        """Replace the exact string `find` with `text` in the body of a RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@.

        Markup — skill_get('body-markup'); a diagram in it — skill_get('mermaid').

        - `single` (default) — `find` must occur exactly once, or the call fails naming how many
          times it occurs.
        - `all` — replaces every occurrence. `find` occurring nowhere is an error in both modes.

        Returns `edits`: one seam per occurrence, in document order — 128 characters of the body
        as it now reads either side of the edit, with `<text>` standing in for what you sent
        there (`…` at an end marks a window cut short mid-body). With `all`, another replaced
        occurrence inside a window shows its new text. `replaced` is how many, and matches the
        length of `edits`.

        Args:
            code: The entity whose body to edit (RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@).
            find: The exact substring to replace, as it stands in the body.
            text: The replacement.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
            mode: `single` (exactly one occurrence) or `all` (every occurrence).
        """
        if mode == "single":
            replace = body_service.op_replace
        elif mode == "all":
            replace = body_service.op_replace_all
        else:
            raise ValueError("mode must be 'single' or 'all'.")
        edited, seams = await _edit(code, lambda body: replace(body, find=find, text=text))
        return AgentBodyReplaced(code=edited, replaced=len(seams), edits=seams)

    @mcp.tool()
    async def body_set_section(code: str, heading: str, text: str) -> AgentBodySectionSet:
        """Replace one heading section of a RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@ body with `text`.

        Markup — skill_get('body-markup'); a diagram in it — skill_get('mermaid').

        The section runs from its heading line down to the next heading of equal or higher
        level, so it takes its own subsections with it. A `#` line inside a ``` or ~~~ fence is
        code, not a heading, and never ends a section.

        `heading` matches the heading line as a whole, level included, and must occur exactly
        once in the body; a heading that repeats is refused, naming the count. Say which one you
        mean with a path — `## Findings > ### Limits`: every segment carries its own `#`, ` > `
        between them, the first unique in the body and each later one unique anywhere inside the
        previous one's section.

        The blank lines between the section and the next heading (or the end of the body) stay
        as they were; blank lines and spaces at the end of `text` are dropped, so the same call
        made twice leaves the same body. An empty `text` removes the section together with those
        blank lines.

        Returns what was cut, not what you wrote: the boundary is computed here, so the reach of
        the cut is the one thing you cannot predict. `removed` — a preview of the block without
        its closing blank lines (first and last 128 characters joined by ` … `; a short block
        comes whole), `removed_length` — its true length, `stopped_at` — the heading that ended it
        (null = end of body). A section you thought was 500 characters coming back as 4000 is a
        cut that ran past it. The preview is all there is — the cut text is stored nowhere, so
        notice it here or not at all.

        Args:
            code: The entity whose body to edit (RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@).
            heading: The heading line, or the path to it (above) when it repeats.
            text: The whole new section, normally starting with the heading again — leave it out
                and the heading goes too. It goes in as you send it, except for the blank lines
                and spaces at its end.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
        """
        edited, cut = await _edit(
            code, lambda body: body_service.op_set_section(body, heading=heading, text=text)
        )
        return AgentBodySectionSet(
            code=edited,
            removed=cut.removed,
            removed_length=cut.removed_length,
            stopped_at=cut.stopped_at,
        )

    @mcp.tool()
    async def body_add(
        code: str, text: str, position: str, anchor: str | None = None
    ) -> AgentBodyAdded:
        """Add text to the body of a RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@ entity.

        Markup — skill_get('body-markup'); a diagram in it — skill_get('mermaid').

        Positions:
        - `start` / `end` — prepend / append to the whole body.
        - `before` / `after` — insert relative to `anchor` (a heading or a unique string).

        Your text is spliced in verbatim: no newline and no blank line is added around it, at
        any position. Put the blank line you want at the start or the end of `text` yourself,
        or the addition runs into the neighbouring paragraph.

        Returns `edit`, the seam — 128 characters of the body either side of the insertion, with
        `<text>` standing in for what you sent (`…` marks a window cut short mid-body). Read it:
        it shows exactly what your text ran into.

        Args:
            code: The entity whose body to add to (RESEARCH@ / RESEARCH_AREA@ / RESEARCH_NOTE@).
            text: The text to add, carrying its own leading/trailing blank lines.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
            position: One of start / end / before / after.
            anchor: The unique anchor string (required for before / after).
        """
        if position in ("start", "end"):

            def edit(body: str) -> tuple[str, str]:
                return body_service.op_append(body, text=text, position=position)

        elif position in ("before", "after"):
            if anchor is None:
                raise ValueError("position 'before'/'after' requires 'anchor'.")

            def edit(body: str) -> tuple[str, str]:
                return body_service.op_insert(body, text=text, anchor=anchor, position=position)

        else:
            raise ValueError("position must be 'start', 'end', 'before' or 'after'.")
        edited, seam = await _edit(code, edit)
        return AgentBodyAdded(code=edited, edit=seam)


__all__ = ["register"]
