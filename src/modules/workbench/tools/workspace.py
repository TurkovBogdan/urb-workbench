"""Workspace MCP tools — two of them: see what exists, and pick what to work in.

Creating, editing and deleting workspaces is not handed to the agent: a workspace is the human's
layout, not a work product, and it lives in the interface (see ``workspace/MODULE.md``). Hence a
surface of two tools instead of seven.

These two are the only tools **not** confined to the active workspace: one has to show them all,
the other is what sets it. Everything else on the server passes through the fence (``scope.py``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.handbook.crud import mount as mount_crud
from src.modules.workbench import session
from src.modules.workbench.codes import known_code
from src.modules.workbench.dto import AgentWorkspaceBound, AgentWorkspaceRow
from src.modules.workspace import stats
from src.modules.workspace.codes import bare_code, tagged
from src.modules.workspace.constants import WORKSPACE_CODE_PREFIX
from src.modules.workspace.crud import workspace as workspace_crud

if TYPE_CHECKING:  # the fastmcp fork — backend only (via mcp_server(ctx))
    from fastmcp import FastMCP

_BIND_NOTE = (
    "Bound for this connection only — a fresh connection starts unbound and you pick again. "
    "To make a project always open in this workspace, set MCP_WORKSPACE to this code in the "
    "env block of its MCP client config."
)
# The answer to the binding is read fresh, which a description or the server instructions are not
# guaranteed to be — so the way to the handbooks is named here, and only where there are some.
_HANDBOOK_NOTE = (
    " Handbooks mounted here: {count} — the development rules you work by. Read handbook_index "
    "before the work, then open the root of each handbook the work touches with handbook_get."
)


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def workspaces_list() -> list[AgentWorkspaceRow]:
        """List the workspaces and show which one this session works in.

        A workspace is the top-level boundary of everything else here: groups and tasks live
        inside one, and nothing on this server reads across them. Call this first when you do not
        know where you are — the row with `active: true` is the one your other calls will hit,
        and if no row has it, nothing is bound yet.

        Counters say what is inside each one, so you can tell the working space from the empty
        one without opening it.
        """
        rows = await workspace_crud.workspace_list()
        counted = await stats.counts_for([row.code for row in rows])
        active = await session.active_code()
        return [
            AgentWorkspaceRow(
                code=row.code,
                title=row.title,
                description=row.description,
                counters=counted.get(row.code, {}),
                active=row.code == active,
            )
            for row in rows
        ]

    @mcp.tool()
    async def workspace_use(workspace_code: str) -> AgentWorkspaceBound:
        """Bind this session to a workspace — after this, no tool takes a workspace argument.

        This is the first call of a session unless the connection was configured with one. Every
        workspace-scoped tool then works inside what you picked, and a code from any other
        workspace is refused by name rather than silently acted on.

        The binding belongs to this connection: a second agent working in another workspace does
        not move yours, and yours does not move theirs.

        The answer's `note` says what comes next — among it, whether handbooks (development
        rules) are mounted here and how to read them.

        Args:
            workspace_code: The workspace to work in — a WORKSPACE@ code from workspaces_list.
        """
        bare = bare_code(known_code(workspace_code), WORKSPACE_CODE_PREFIX) or ""
        row = await workspace_crud.workspace_get(bare)
        if row is None:
            raise ValueError(
                f"Workspace {workspace_code} does not exist (or was deleted). "
                "workspaces_list() shows the ones you can pick."
            )
        await session.bind(row.code)
        # Cleanup of abandoned bindings happens here: it is needed once a month, and hanging a
        # scheduler job on it would mean growing an organ with nothing to feed it.
        await session.prune()
        counted = await stats.counts_for([row.code])
        note = _BIND_NOTE.replace("this code", str(tagged(WORKSPACE_CODE_PREFIX, row.code)))
        if mounted := len(await mount_crud.mount_list(row.code)):
            note += _HANDBOOK_NOTE.format(count=mounted)
        return AgentWorkspaceBound(
            code=row.code,
            title=row.title,
            description=row.description,
            counters=counted.get(row.code, {}),
            active=True,
            note=note,
        )


__all__ = ["register"]
