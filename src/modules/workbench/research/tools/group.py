"""Group tools — the folders the registry of researches is filed in.

A thin adapter over the CRUD. A group stands ABOVE a research and takes no part in the pipeline: it
has no body, no sources, no states — the agent sees one card, a title and a description. How a group
looks and where it stands in the list (icon, colour, ``sort``) is not on this surface at all: that is
the person's choice in the interface. A title or a description over its limit is refused by the
CRUD, never cut.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.research.constants import GROUP_CODE_PREFIX
from src.modules.research.crud import group as group_crud
from src.modules.workbench.research.codes import bare_code
from src.modules.workbench.research.dto import AgentGroupCreated, AgentGroupScan
from src.modules.workbench.research.refusals import not_found

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def group_create(title: str, description: str | None = None) -> AgentGroupCreated:
        """Create a group — a folder that researches are filed in.

        A group carries no research content of its own: it only names a folder. A field over
        its limit is refused, naming its length — nothing is cut.

        Args:
            title: Short group name (≤96 chars, one line).
            description: One-line "what lives here" for scanning the list (≤512).
        """
        row = await group_crud.group_create(title=title, description=description)
        return AgentGroupCreated.model_validate(row)

    @mcp.tool()
    async def group_list() -> list[AgentGroupScan]:
        """List all groups in the order the user arranged them."""
        # The key is explicit: the agent and the interface ask the order different questions. The
        # interface sorts by what the person picked on the page (by default, where work happened
        # last); here comes the arrangement they set by hand (``sort``), which the agent sees and
        # does not change.
        rows = await group_crud.group_list(sort_by="sort", sort_dir="desc")
        return [AgentGroupScan.model_validate(row) for row in rows]

    @mcp.tool()
    async def group_get(group_code: str) -> AgentGroupScan:
        """Return one group. A group has no body — this is every field it has.

        Args:
            group_code: The group code returned by group_create / group_list.
        """
        bare = bare_code(group_code, GROUP_CODE_PREFIX)
        row = await group_crud.group_get(bare or "")
        if row is None:
            raise not_found(GROUP_CODE_PREFIX, bare)
        return AgentGroupScan.model_validate(row)

    @mcp.tool()
    async def group_update(
        group_code: str,
        title: str | None = None,
        description: str | None = None,
    ) -> AgentGroupScan:
        """Update a group's fields (omit a field to keep it). A field over its limit is refused.

        Args:
            group_code: The group to update.
            title: New title (≤96, one line), or omit to keep.
            description: New one-line description (≤512), or omit.
        """
        bare = bare_code(group_code, GROUP_CODE_PREFIX)
        row = await group_crud.group_update(bare or "", title=title, description=description)
        if row is None:
            raise not_found(GROUP_CODE_PREFIX, bare)
        return AgentGroupScan.model_validate(row)


__all__ = ["register"]
