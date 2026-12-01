"""Area tools — the directions, or sections, inside a research.

A thin adapter over the CRUD. An area has three layers: the scan (title, description) to find it in a
list, the brief (objective, scope, expectations — the goal, the bounds, the form of the result), and
the result (body, the section's synthesis). A title, a description or a brief field over its limit
is refused by the CRUD, never cut.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.research.constants import AREA_CODE_PREFIX
from src.modules.research.crud import area as area_crud
from src.modules.workbench.research.codes import bare_code
from src.modules.workbench.research.dto import AgentAreaCreated, AgentAreaDetail, AgentAreaScan
from src.modules.workbench.research.refusals import not_found
from src.modules.workbench.research.tools.parents import live_research

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def area_create(
        research_code: str,
        title: str,
        description: str | None = None,
        objective: str | None = None,
        scope: str | None = None,
        expectations: str | None = None,
    ) -> AgentAreaCreated:
        """Add a research area (a thematic direction / report section) under a research.

        An area is the mid level: research → area → query. title/description are the scan
        layer; the brief (objective/scope/expectations) is stored in its own fields and
        decided before you research the area; body (written later) is the section synthesis.
        A field over its limit is refused, naming its length — nothing is cut.

        Args:
            research_code: The research this area belongs to.
            title: Short area name (≤96 chars, one line).
            description: One-line "what this area is" for scanning the list (≤512).
            objective: What to achieve in this area and why (≤1024).
            scope: The boundaries — what is covered and what is explicitly excluded (≤1024).
            expectations: The expected form of the result (≤1024).
        """
        research = await live_research(research_code)
        row = await area_crud.area_create(
            research_code=research,
            title=title,
            description=description,
            objective=objective,
            scope=scope,
            expectations=expectations,
        )
        return AgentAreaCreated.model_validate(row)

    @mcp.tool()
    async def areas_list(research_code: str) -> list[AgentAreaScan]:
        """List a research's areas (scan layer: code, title, description), oldest first.

        Args:
            research_code: The research whose areas to return.
        """
        research = await live_research(research_code)
        rows = await area_crud.area_list_by_research(research)
        return [AgentAreaScan.model_validate(row) for row in rows]

    @mcp.tool()
    async def area_get(area_code: str) -> AgentAreaDetail:
        """Return one area in full — title/description, the brief, and the body.

        The brief is what the area is for: `objective` (the question it answers), `scope`
        (what is in and out) and `expectations` (what a finished area looks like).

        Args:
            area_code: The area code returned by area_create.
        """
        bare = bare_code(area_code, AREA_CODE_PREFIX) or ""
        row = await area_crud.area_get(bare)
        if row is None:
            raise not_found(AREA_CODE_PREFIX, bare)
        return AgentAreaDetail.model_validate(row)

    @mcp.tool()
    async def area_update(
        area_code: str,
        title: str | None = None,
        description: str | None = None,
        objective: str | None = None,
        scope: str | None = None,
        expectations: str | None = None,
        body: str | None = None,
    ) -> AgentAreaScan:
        """Update an area's fields (omit a field to keep it). Write the section synthesis into body.

        title/description/brief over their limits are refused; body is unlimited markdown.

        Args:
            area_code: The area to update.
            title: New title (≤96, one line), or omit to keep.
            description: New one-line description (≤512), or omit.
            objective: New objective (≤1024), or omit.
            scope: New scope / boundaries (≤1024), or omit.
            expectations: New expected form of the result (≤1024), or omit.
            body: New section synthesis in markdown (unlimited), or omit.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
        """
        bare = bare_code(area_code, AREA_CODE_PREFIX) or ""
        row = await area_crud.area_update(
            bare,
            title=title,
            description=description,
            objective=objective,
            scope=scope,
            expectations=expectations,
            body=body,
        )
        if row is None:
            raise not_found(AREA_CODE_PREFIX, bare)
        return AgentAreaScan.model_validate(row)


__all__ = ["register"]
