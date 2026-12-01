"""Note tools — the typed working memory of a research.

A thin adapter over the CRUD. A note is a small artifact of its own (title, description, body) with
a mandatory kind, holding what belongs to no single source or area: a finding, a guess, a question,
an observation, a decision. The kind makes the agent classify what it records — the schema works as
a prompt; an unknown kind is refused, naming the six. A title or a description over its limit is
refused by the CRUD, never cut.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.research.constants import NOTE_CODE_PREFIX
from src.modules.research.crud import note as note_crud
from src.modules.workbench.research.codes import bare_code
from src.modules.workbench.research.dto import AgentNoteCreated, AgentNoteDetail, AgentNoteScan
from src.modules.workbench.research.refusals import not_found
from src.modules.workbench.research.tools.parents import live_research

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def note_create(
        research_code: str,
        kind: str,
        title: str,
        description: str | None = None,
        body: str | None = None,
    ) -> AgentNoteCreated:
        """Add a typed working-memory note to a research (a self-contained mini-artifact).

        A note captures what does not belong to a single document or area — a finding, a
        hypothesis, an open question, a raw observation or a methodological decision. The kind
        is required: it forces you to classify what you are recording.

        Kinds: `result` (an established finding/conclusion, a synthesis candidate), `idea` (a
        hypothesis / direction to dig into), `question` (an open gap, what is still unclear),
        `memory` (a raw observation / context to keep between sessions), `decision` (a choice
        made along the way — methodology, what was included/excluded — so it is not re-litigated),
        `clarification` (a clarification or constraint the user gave that steers or narrows the
        research — scope, priorities, definitions; use this for what the user told you, as opposed
        to `decision` which is your own methodological choice).

        A field over its limit is refused, naming its length — nothing is cut.

        Args:
            research_code: The research this note belongs to.
            kind: One of result / idea / question / memory / decision / clarification.
            title: Short note name (≤96 chars, one line).
            description: One-line "what this is" for scanning the list (≤512).
            body: The note itself in markdown (unlimited), or omit.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
        """
        note_crud.checked_kind(kind)
        research = await live_research(research_code)
        row = await note_crud.note_create(
            research_code=research, kind=kind, title=title, description=description, body=body
        )
        return AgentNoteCreated.model_validate(row)

    @mcp.tool()
    async def notes_list(research_code: str, kind: str | None = None) -> list[AgentNoteScan]:
        """List a research's notes (scan layer: code, kind, title, description), oldest first.

        Args:
            research_code: The research whose notes to return.
            kind: Optional filter — result / idea / question / memory / decision / clarification.
        """
        if kind is not None:
            note_crud.checked_kind(kind)
        research = await live_research(research_code)
        rows = await note_crud.note_list_by_research(research, kind=kind)
        return [AgentNoteScan.model_validate(row) for row in rows]

    @mcp.tool()
    async def note_get(note_code: str) -> AgentNoteDetail:
        """Return one note in full — scan layer + body.

        Args:
            note_code: The note code returned by note_create.
        """
        bare = bare_code(note_code, NOTE_CODE_PREFIX) or ""
        row = await note_crud.note_get(bare)
        if row is None:
            raise not_found(NOTE_CODE_PREFIX, bare)
        return AgentNoteDetail.model_validate(row)

    @mcp.tool()
    async def note_update(
        note_code: str,
        kind: str | None = None,
        title: str | None = None,
        description: str | None = None,
        body: str | None = None,
    ) -> AgentNoteScan:
        """Update a note's fields (omit a field to keep it).

        title/description over their limits are refused; body is unlimited markdown.

        Args:
            note_code: The note to update.
            kind: New kind (result/idea/question/memory/decision/clarification), or omit to keep.
            title: New title (≤96, one line), or omit.
            description: New one-line description (≤512), or omit.
            body: New body in markdown (unlimited), or omit.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
        """
        bare = bare_code(note_code, NOTE_CODE_PREFIX) or ""
        row = await note_crud.note_update(
            bare, kind=kind, title=title, description=description, body=body
        )
        if row is None:
            raise not_found(NOTE_CODE_PREFIX, bare)
        return AgentNoteScan.model_validate(row)


__all__ = ["register"]
