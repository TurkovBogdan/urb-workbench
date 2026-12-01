"""Handbook MCP tools — the development rules mounted into the active workspace, read and kept.

For the agent the mounted handbooks are ONE canvas: their segments are the first segments of
every path (``/python/test/fixtures``), and nothing outside the canvas exists here. Which
handbooks are mounted, and whether the agent may write in each, is the person's choice — no tool
here mounts, creates or deletes a handbook. Where a mount lets it write, the agent writes the
pages and edits the handbook's root page: its title, description, segment and rules.

The agent sees one kind of node: a handbook is the root page of its tree, a page with children is
still a page. A target is a ``HANDBOOK@`` code (a handbook or a page — one prefix for both) or a
path. The code is for references that survive moves and renames; the path is for finding your
way. The services hold every rule (``handbook/crud``); this file only words them for the agent and
names the way out.

The agent's way through the canvas is one: ``handbook_index`` → the root of each handbook the work
touches (``handbook_get`` — a handbook's ``body`` is its rules of working in its area) → the pages
that bear on the work. Every description here leads along it.

``handbook_rules`` is registered apart (``register_rules``) and the server does not call it: the
rules of keeping a handbook are meant to grow into fields of their own, and until they do the
root's ``body`` is read by ``handbook_get`` — a second door to the same text only blurs which one
to take.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from src.modules.handbook.codes import bare_code
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import mount as mount_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.handbook.crud import read
from src.modules.workbench.codes import known_code
from src.modules.workbench.dto import (
    AgentHandbookChild,
    AgentHandbookHit,
    AgentHandbookIndex,
    AgentHandbookNode,
    AgentHandbookNodeList,
    AgentHandbookPageWritten,
    AgentHandbookRow,
    AgentHandbookRules,
    AgentHandbookRulesList,
    AgentHandbookSearch,
    AgentHandbookTree,
    AgentHandbookTreeNode,
)
from src.modules.workbench.entities.handbook import (
    code_of,
    handbook_of,
    not_mounted,
    require_writable_handbook,
)
from src.modules.workbench.files.rows import handbook_page_file_rows
from src.modules.workbench.scope import require_active
from src.modules.workspace.models.workspace import Workspace

if TYPE_CHECKING:  # fastmcp fork — backend only (via mcp_server(ctx))
    from fastmcp import FastMCP

_ROOT_READ = (
    "The canvas root is not a handbook or a page — handbook_index lists the mounted handbooks, "
    "handbook_tree('/') shows them all at once."
)
_ROOT_WRITE = (
    "The canvas root holds the handbooks themselves, and a handbook is created and mounted by the "
    "person. Add your page under a handbook or a page, or change one — handbook_index lists them."
)
# ``after`` — the word that puts a page first among its siblings.
_FIRST = "start"


async def _node(active: Workspace, target: str) -> read.Node:
    """The node a code or path names in the canvas, or a refusal that says why it is not there."""
    # A word no module hands out is not a foreign type to the handbook's own parser: it names
    # nothing.
    known_code(target.strip())
    node = await read.resolve(active.code, target)
    if node is not None:
        return node
    if "@" in target:
        bare = bare_code(target.strip(), HANDBOOK_CODE_PREFIX) or ""
        if await handbook_of(bare) is not None:
            raise ValueError(not_mounted(bare, active))
        raise ValueError(f"{code_of(bare)} does not exist (or is deleted).")
    raise ValueError(
        f"Nothing at the path {_shown(target.strip().strip('/'))!r} in the handbooks mounted into "
        f"{active.title!r} — handbook_tree shows what is there."
    )


def _shown(path: str) -> str:
    """A canvas path as the agent reads it back — from the root, with a leading slash."""
    return "/" + path


def _segment(node: read.Node) -> str:
    return (node.page or node.handbook).segment


async def _rules_target(active: Workspace, item: str) -> read.Node:
    """The handbook one item of handbook_rules names, or the refusal for that item alone."""
    if read.is_root(item):
        raise ValueError(f"{item!r} is the canvas root, not a handbook")
    if "/" in item.strip().strip("/"):
        raise ValueError(
            f"{item!r} is a path into a handbook — give the handbook itself: its path (the first "
            "segment) or its HANDBOOK@ code"
        )
    node = await _node(active, item)
    if not node.is_handbook:
        handbook_path = _shown(node.handbook.segment)
        raise ValueError(
            f"{code_of(node.code)} is a page of the handbook {handbook_path!r} — ask for "
            f"{handbook_path!r}; the page itself is handbook_get"
        )
    return node


async def _get_target(active: Workspace, item: str) -> read.Node:
    """The handbook or page one item of handbook_get names, or the refusal for that item alone."""
    if read.is_root(item):
        raise ValueError(_ROOT_READ)
    return await _node(active, item)


async def _every(
    active: Workspace,
    items: list[str],
    resolve: Callable[[Workspace, str], Awaitable[read.Node]],
    nothing: str,
) -> list[read.Node]:
    """Every node the items name, in their order, each once — or one refusal naming every item
    at fault: a batch half-answered reads like a batch answered."""
    found: dict[str, read.Node] = {}
    faults: list[str] = []
    for item in items:
        try:
            node = await resolve(active, item)
        except ValueError as fault:
            faults.append(str(fault).rstrip("."))
            continue
        found.setdefault(node.code, node)
    if faults:
        raise ValueError(f"{nothing} — {'; '.join(faults)}. Call again with the list corrected.")
    return list(found.values())


async def _read_node(active: Workspace, node: read.Node) -> AgentHandbookNode:
    children = await read.children_of(active.code, node.path) or []
    page = node.page
    row = page or node.handbook
    return AgentHandbookNode(
        code=node.code,
        path=_shown(node.path),
        segment=row.segment,
        parent_code=None if page is None else (page.parent_code or page.handbook_code),
        title=row.title,
        description=row.description,
        body=row.body,
        children=[
            AgentHandbookChild(
                code=child.node.code,
                path=_shown(child.node.path),
                segment=_segment(child.node),
                title=child.node.page.title,
                description=child.node.page.description,
                children=child.child_count,
            )
            for child in children
        ],
        files=[] if page is None else await handbook_page_file_rows(page.code),
    )


def _tree(branch: read.Branch, *, with_description: bool) -> AgentHandbookTreeNode:
    row = branch.node.page or branch.node.handbook
    return AgentHandbookTreeNode(
        code=branch.node.code,
        path=_shown(branch.node.path),
        segment=row.segment,
        title=row.title,
        description=row.description if with_description else None,
        children=[
            _tree(child, with_description=with_description) for child in branch.children
        ],
    )


def _records(branch: read.Branch) -> int:
    return sum(1 + _records(child) for child in branch.children)


def _written(active: Workspace, node: read.Node) -> AgentHandbookPageWritten:
    return AgentHandbookPageWritten(
        workspace=active.code,
        workspace_title=active.title,
        code=node.code,
        path=_shown(node.path),
        segment=_segment(node),
    )


async def _require_no_unseen_holder(active: Workspace, own_code: str, segment: str) -> None:
    """A segment held by a handbook mounted elsewhere is refused without naming that handbook:
    outside the canvas it does not exist for the agent, not even in a refusal. A holder mounted
    here is named by the service's own refusal."""
    holder = await handbook_crud.handbook_get_by_segment(segment)
    if holder is None or holder.code == own_code:
        return
    if await mount_crud.mount_get(holder.code, active.code) is None:
        raise ValueError(
            f"The segment {segment!r} is taken by a handbook not mounted into {active.title!r} "
            "— a handbook's segment is unique across every workspace. Pick another segment."
        )


async def _update_root(
    active: Workspace,
    node: read.Node,
    *,
    title: str | None,
    description: str | None,
    segment: str | None,
    placed: bool,
) -> AgentHandbookPageWritten:
    """The root page of a handbook: its title, description and segment. It has no parent and no
    place among siblings to change — the order of a workspace's handbooks is the person's."""
    if placed:
        raise ValueError(
            f"{code_of(node.code)} is the root page of the handbook {_shown(node.path)!r} — it "
            "has no parent and no place among siblings: the person orders the handbooks of a "
            "workspace. Leave out `parent` and `after`."
        )
    await require_writable_handbook(node.code, active)
    if segment is not None:
        await _require_no_unseen_holder(active, node.code, segment)
    row = await handbook_crud.handbook_update(
        node.code, title=title, description=description, segment=segment
    )
    if row is None:
        raise ValueError(f"{code_of(node.code)} does not exist (or is deleted).")
    return _written(active, await _node(active, code_of(row.code)))


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def handbook_index() -> AgentHandbookIndex:
        """List the handbooks mounted into this workspace — read it first, before any work.

        A handbook is a set of development rules on one theme that does not depend on the project
        («Python backend», «Vue frontend»): its root page holds the rules of working in that
        area, a tree of pages below it the details. The person mounts handbooks into a workspace;
        together they are your canvas, and every path starts with a handbook (`/python`).

        Each row: `description` — when to turn to the handbook, the line to decide by; `records`
        — how many pages it holds at every depth; `editable` — whether you may write in it here:
        its pages and its root page. Next, for each handbook the work in front of you touches,
        open its root with handbook_get — its `body` is the rules you follow — and handbook_tree
        for its layout.

        An empty list means nothing is mounted here: there are no rules to read, the call did
        not fail.
        """
        active = await require_active()
        records = {
            branch.node.handbook.code: _records(branch)
            for branch in await read.subtree(active.code) or []
        }
        return AgentHandbookIndex(
            handbooks=[
                AgentHandbookRow(
                    code=handbook.code,
                    path=_shown(handbook.segment),
                    segment=handbook.segment,
                    title=handbook.title,
                    description=handbook.description,
                    records=records.get(handbook.code, 0),
                    editable=mount.agent_can_edit,
                )
                for mount, handbook in await mount_crud.mount_list(active.code)
            ],
        )

    @mcp.tool()
    async def handbook_get(targets: list[str]) -> AgentHandbookNodeList:
        """Read handbooks and pages whole, and see what lies directly under each.

        A handbook's `body` is its rules of working in its area: read it before the work the
        handbook covers, then go down to the pages that bear on that work. A page's `body` is its
        text; a page with children sums up in its text what lies below.

        Each node comes with its path and parent (a handbook has none) and its children as a list
        to choose from — code, path, segment, title, description and how many children each has
        — without their text. Open the ones the work needs with the next handbook_get, all of
        them in one call: the description says whether a child bears on your work, and a body
        runs up to 65 536 characters, so not every child. No `children` key means no children,
        not a cut answer. A page's `files` — FILE@ code, title, description — likewise come only
        when it has some; file_get reads one.

        Always answers with a list, in the order asked, each node once. Either every item is
        found or the call refuses and names every item at fault.

        Args:
            targets: Handbooks and pages, mixed as you like — each a HANDBOOK@ code or a path
                from the canvas root (`/python`, `/python/test`).
        """
        active = await require_active()
        if not targets:
            raise ValueError(
                "Name at least one handbook or page — a HANDBOOK@ code or a path (`/python/test`)."
            )
        found = await _every(active, targets, _get_target, "Nothing returned")
        return AgentHandbookNodeList(nodes=[await _read_node(active, node) for node in found])

    @mcp.tool()
    async def handbook_tree(target: str = "", with_description: bool = False) -> AgentHandbookTree:
        """Show the tree down from a point — the quick way to find your bearings in the handbooks.

        By default the short structure: codes, paths, segments and titles, no text — enough to
        see what a handbook holds and where. `with_description=true` adds every node's
        `description`, the «when to read» line, for choosing what to open; the text itself is
        handbook_get's. From the root (`/` or empty) — every mounted handbook. The tree is never
        cut: a handbook is at most four levels deep (handbook / page / page / page). A node
        without `children` has none.

        Args:
            target: A HANDBOOK@ code or a path; `/` or empty for the whole canvas.
            with_description: False (default) — the structure only; true — with every node's
                description.
        """
        active = await require_active()
        root = "/" if read.is_root(target) else (await _node(active, target)).path
        forest = await read.subtree(active.code, None if root == "/" else root) or []
        return AgentHandbookTree(
            root="/" if root == "/" else _shown(root),
            nodes=[_tree(branch, with_description=with_description) for branch in forest],
        )

    @mcp.tool()
    async def handbook_search(query: list[str], within: str | None = None) -> AgentHandbookSearch:
        """Find handbooks and pages whose title, description or text holds any of the variants —
        when you know the words but not the place.

        A variant is matched as a substring, case aside, with no morphology — so pass the forms
        you expect yourself: `["сессия", "сессию", "сессии", "session"]`. Each record comes once,
        in tree order, with its code, path, segment, title, description and a fragment around
        the earliest variant in the first field that matched. Read a hit whole with handbook_get.

        Args:
            query: The variants — words or phrases; a record matches if any of them occurs.
                Blank items are dropped; at least one must remain.
            within: Search only this node's branch — the node itself and everything below it; a
                HANDBOOK@ code or a path. Omit it (or `/`) for the whole canvas.
        """
        active = await require_active()
        if not any(variant.strip() for variant in query):
            raise ValueError(
                "`query` needs at least one non-blank variant — e.g. [\"сессия\", \"сессии\"]."
            )
        under = None if read.is_root(within) else (await _node(active, within or "")).path
        hits = await read.search(active.code, query, under) or []
        return AgentHandbookSearch(
            workspace=active.code,
            workspace_title=active.title,
            hits=[
                AgentHandbookHit(
                    code=hit.node.code,
                    path=_shown(hit.node.path),
                    segment=_segment(hit.node),
                    title=(hit.node.page or hit.node.handbook).title,
                    description=(hit.node.page or hit.node.handbook).description,
                    fragment=hit.fragment,
                )
                for hit in hits
            ],
        )

    @mcp.tool()
    async def handbook_add(
        parent: str,
        segment: str,
        title: str,
        description: str | None = None,
        body: str | None = None,
    ) -> AgentHandbookPageWritten:
        """Add a page to a handbook — a page only: a handbook itself is created by the person.
        Only in a handbook handbook_index shows `editable`.

        Before writing, read the handbook's root with handbook_get: its rules say what belongs in
        it and where. A page is for what holds beyond the task at hand — a rule, a convention, a
        pitfall worth knowing next time; the course of the work and facts of one project belong
        in the task.

        A page with children sums up in its text what lies below (`/python/test` — the testing
        standard in brief; its children — the details). The tree is at most four levels deep:
        handbook / page / page / page. The page goes last among its siblings; handbook_update
        `after` moves it.

        The answer carries the page's code and path. Refer to the page by its code: the code
        survives moves and renames, the path does not.

        Args:
            parent: The handbook or page to add under — a HANDBOOK@ code or a path
                (`/python/test`).
            segment: The page's path segment, up to 64 characters — a-z, 0-9, '_' and '-',
                starting with a letter or a digit, free among its siblings.
            title: What the page is — one line, up to 128 characters.
            description: When to read it, up to 512 characters — the line a reader decides by
                whether to open the page; the lists and the tree show it instead of the text.
                Without it the page is found only by search.
            body: The text, markdown — skill_get('markdown'), up to 65 536 characters; write it
                now or later with content_set(code, "body", …).
        """
        active = await require_active()
        if read.is_root(parent):
            raise ValueError(_ROOT_WRITE)
        node = await _node(active, parent)
        await require_writable_handbook(node.handbook.code, active)
        row = await page_crud.page_create(
            parent_code=node.code,
            segment=segment,
            title=title,
            description=description,
            body=body,
        )
        return _written(active, await _node(active, code_of(row.code)))

    @mcp.tool()
    async def handbook_update(
        target: str,
        title: str | None = None,
        description: str | None = None,
        segment: str | None = None,
        parent: str | None = None,
        after: str | None = None,
    ) -> AgentHandbookPageWritten:
        """Change a page — its title, description, segment or place — or the handbook's root
        page: its title, description and segment. Only what you pass changes. Only in a handbook
        handbook_index shows `editable`.

        The text is not here: it is content — content_set / content_replace /
        content_set_section / content_add with the field "body", the root page's rules included.

        `segment` renames the path of the page and of everything below it — on the root page,
        the first segment of every path in the handbook; the code stays, so a reference by code
        still holds. `parent` moves a page with its whole branch, within its handbook, and the
        tree stays within four levels. `after` places it among its siblings — the new ones, when
        it moves too. The root page has neither: the person orders the handbooks of a workspace.

        Args:
            target: The page or the handbook — a HANDBOOK@ code or a path.
            title: New one-line name, up to 128 characters.
            description: New «when to read it», up to 512 characters; an empty string clears it.
            segment: New path segment, up to 64 characters — a-z, 0-9, '_' and '-', starting
                with a letter or a digit.
            parent: Move under this handbook or a page of it — a HANDBOOK@ code or a path; a page
                only.
            after: Place right after this sibling — a HANDBOOK@ code or a path — or "start" to
                put it first; a page only.
        """
        active = await require_active()
        if read.is_root(target):
            raise ValueError(_ROOT_WRITE)
        node = await _node(active, target)
        if node.is_handbook:
            return await _update_root(
                active,
                node,
                title=title,
                description=description,
                segment=segment,
                placed=parent is not None or after is not None,
            )
        await require_writable_handbook(node.handbook.code, active)
        new_parent = None
        if parent is not None:
            parent_node = await _node(active, parent)
            # The person may carry a page into another handbook; the agent's move stays inside
            # one — the handbooks it reads are the person's arrangement, not its to reshuffle.
            if parent_node.handbook.code != node.handbook.code:
                raise ValueError(
                    f"{code_of(node.code)} belongs to the handbook "
                    f"{_shown(node.handbook.segment)!r}; a page moves only within its handbook, "
                    f"not into {_shown(parent_node.handbook.segment)!r}."
                )
            new_parent = parent_node.code
        if after is None:
            place: str | None | object = page_crud.KEEP
        elif after.strip() == _FIRST:
            place = None
        else:
            place = (await _node(active, after)).code
        row = await page_crud.page_update(
            node.code,
            title=title,
            description=description,
            segment=segment,
            parent_code=new_parent,
            after_code=place,
        )
        if row is None:
            raise ValueError(f"{code_of(node.code)} does not exist (or is deleted).")
        return _written(active, await _node(active, code_of(row.code)))


def register_rules(mcp: "FastMCP") -> None:
    """``handbook_rules`` — kept off the server until the rules of keeping a handbook are fields of
    their own (see the module docstring); the tests register it on their own server."""

    @mcp.tool()
    async def handbook_rules(handbooks: list[str]) -> AgentHandbookRulesList:
        """Read how one or several handbooks are kept — the rules of writing pages in each.

        A handbook's rules say how its pages are written and arranged, its top-level structure
        included. You need them before you change or extend a handbook — adding, moving or
        rewriting its pages — not for ordinary work or for reading pages as context.

        Always answers with a list, in the order asked, each handbook once. Either every item is
        a mounted handbook or the call refuses and names every item at fault.

        Args:
            handbooks: The handbooks — each a path as handbook_index lists it (`/python`) or a
                HANDBOOK@ code. A path into a handbook or a page's code is refused: give the
                handbook itself.
        """
        active = await require_active()
        if not handbooks:
            raise ValueError(
                "Name at least one handbook — its path (`/python`) or HANDBOOK@ code."
            )
        found = await _every(active, handbooks, _rules_target, "No rules returned")
        return AgentHandbookRulesList(
            nodes=[
                AgentHandbookRules(
                    code=node.handbook.code,
                    path=_shown(node.handbook.segment),
                    segment=node.handbook.segment,
                    title=node.handbook.title,
                    rules=node.handbook.body,
                )
                for node in found
            ]
        )


__all__ = ["register", "register_rules"]
