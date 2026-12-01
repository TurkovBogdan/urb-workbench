"""Reading a workspace's canvas: paths, a node by code or path, children, a subtree, search.

Everything here is seen **from a workspace**: the canvas is the live handbooks mounted into it,
and a handbook that is not mounted there is not found — by code, by path or by search — exactly as
a code of another workspace is not found elsewhere in the app.

The canvas is read whole into memory per call (``_Canvas``): handbooks are mounted by the handful
and hold pages by the hundred, so one query per table beats a query per level, and paths, depth
and child counts then come from dictionaries. Case is folded in Python (``casefold``), never in
SQL: SQLite's ``lower()`` folds ASCII only, so a Cyrillic query would match on PostgreSQL and miss
on SQLite.

A target is either a code (``HANDBOOK@…`` — the prefix is required, since a ten-character segment
of hex letters would read as a bare code) or a path from the canvas root: ``python/test``, slashes
at the ends ignored. ``""`` and ``"/"`` are the root itself, which is not a node.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select

from src.core.database import session_scope
from src.modules.handbook.codes import bare_code
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.models import Handbook, HandbookMount, HandbookPage

_FRAGMENT_RADIUS = 60


@dataclass(frozen=True)
class Node:
    """A handbook or a page, as the canvas sees it. ``page`` is ``None`` for a handbook."""

    handbook: Handbook
    page: HandbookPage | None
    path: str
    depth: int

    @property
    def code(self) -> str:
        return self.page.code if self.page else self.handbook.code

    @property
    def is_handbook(self) -> bool:
        return self.page is None


@dataclass(frozen=True)
class Child:
    node: Node
    child_count: int


@dataclass
class Branch:
    """A node and everything below it, for a tree view."""

    node: Node
    children: list[Branch] = field(default_factory=list)


@dataclass(frozen=True)
class Hit:
    node: Node
    fragment: str


def is_root(target: str | None) -> bool:
    return not (target or "").strip().strip("/")


class _Canvas:
    """The live handbooks mounted into one workspace, and their live pages."""

    def __init__(self, handbooks: list[Handbook], pages: list[HandbookPage]) -> None:
        self.handbooks = handbooks
        self.handbook_by_code = {h.code: h for h in handbooks}
        self.handbook_by_segment = {h.segment: h for h in handbooks}
        self.page_by_code = {p.code: p for p in pages}
        self.children: dict[tuple[str, str | None], list[HandbookPage]] = defaultdict(list)
        for page in sorted(pages, key=lambda p: (-p.sort, p.code)):
            self.children[(page.handbook_code, page.parent_code)].append(page)

    def node_of_handbook(self, handbook: Handbook) -> Node:
        return Node(handbook=handbook, page=None, path=handbook.segment, depth=1)

    def node_of_page(self, page: HandbookPage) -> Node:
        segments = [page.segment]
        current = page
        while current.parent_code is not None:
            current = self.page_by_code[current.parent_code]
            segments.append(current.segment)
        handbook = self.handbook_by_code[page.handbook_code]
        return Node(
            handbook=handbook,
            page=page,
            path="/".join([handbook.segment, *reversed(segments)]),
            depth=len(segments) + 1,
        )

    def kids(self, node: Node) -> list[HandbookPage]:
        return self.children[(node.handbook.code, node.page.code if node.page else None)]

    def by_code(self, code: str) -> Node | None:
        if code in self.handbook_by_code:
            return self.node_of_handbook(self.handbook_by_code[code])
        page = self.page_by_code.get(code)
        return self.node_of_page(page) if page else None

    def by_path(self, path: str) -> Node | None:
        head, *rest = path.strip("/").split("/")
        handbook = self.handbook_by_segment.get(head)
        if handbook is None:
            return None
        node = self.node_of_handbook(handbook)
        for segment in rest:
            match = next((p for p in self.kids(node) if p.segment == segment), None)
            if match is None:
                return None
            node = self.node_of_page(match)
        return node

    def resolve(self, target: str) -> Node | None:
        target = target.strip()
        if "@" in target:
            return self.by_code(bare_code(target, HANDBOOK_CODE_PREFIX))
        return self.by_path(target)

    def branch(self, node: Node) -> Branch:
        return Branch(
            node=node, children=[self.branch(self.node_of_page(p)) for p in self.kids(node)]
        )


async def _canvas(workspace_code: str, *, include_deleted: bool = False) -> _Canvas:
    """The canvas of a workspace: its live mounted handbooks in the person's order.

    ``include_deleted`` — the deleted pages too, in their places: only the person's tree view asks
    for them (to restore one where it stood); every agent read stays on live pages.
    """
    return await _load(
        select(Handbook)
        .join(HandbookMount, HandbookMount.handbook_code == Handbook.code)
        .where(
            HandbookMount.workspace_code == workspace_code,
            HandbookMount.enabled.is_(True),
            Handbook.deleted_at.is_(None),
        )
        .order_by(HandbookMount.sort.desc(), Handbook.code.asc()),
        include_deleted=include_deleted,
    )


async def _load(handbooks_stmt, *, include_deleted: bool = False) -> _Canvas:
    """One read: the handbooks the statement selects and their live pages — two queries, whatever
    the tree's size.

    A page whose ancestor is deleted is cut off with it — a soft delete of a branch marks every
    row, but an ancestor deleted alone (its children moved away first) must not leave an orphan
    path behind, so the walk keeps only pages whose parents are all in the set. With
    ``include_deleted`` every page is in the set, so a deleted branch stays whole under its parent.
    """
    async with session_scope() as s:
        handbooks = list((await s.scalars(handbooks_stmt)).all())
        pages_stmt = select(HandbookPage).where(
            HandbookPage.handbook_code.in_([h.code for h in handbooks])
        )
        if not include_deleted:
            pages_stmt = pages_stmt.where(HandbookPage.deleted_at.is_(None))
        pages = list((await s.scalars(pages_stmt)).all()) if handbooks else []
    live = {p.code: p for p in pages}

    def reachable(page: HandbookPage) -> bool:
        seen = set()
        while page.parent_code is not None:
            if page.parent_code in seen or page.parent_code not in live:
                return False
            seen.add(page.parent_code)
            page = live[page.parent_code]
        return True

    return _Canvas(handbooks, [p for p in pages if reachable(p)])


async def handbook_branch(handbook_code: str) -> Branch | None:
    """A live handbook and its whole tree, mounted or not — the person's view of one handbook."""
    canvas = await _load(
        select(Handbook).where(Handbook.code == handbook_code, Handbook.deleted_at.is_(None))
    )
    if not canvas.handbooks:
        return None
    return canvas.branch(canvas.node_of_handbook(canvas.handbooks[0]))


async def page_node(code: str) -> Node | None:
    """A live page with its path, wherever it is mounted; ``None`` — no such live page, or it is
    cut off under a deleted ancestor or handbook."""
    async with session_scope() as s:
        handbook_code = await s.scalar(
            select(HandbookPage.handbook_code).where(HandbookPage.code == code)
        )
    if handbook_code is None:
        return None
    canvas = await _load(
        select(Handbook).where(Handbook.code == handbook_code, Handbook.deleted_at.is_(None))
    )
    page = canvas.page_by_code.get(code)
    return canvas.node_of_page(page) if page else None


async def resolve(workspace_code: str, target: str) -> Node | None:
    """The handbook or page ``target`` names in this workspace's canvas; ``None`` — not there.

    The root is not a node: ``ValueError`` — the surfaces point at the index instead. A code of a
    foreign type is a ``ValueError`` too (``codes.bare_code``).
    """
    if is_root(target):
        raise ValueError(
            "The canvas root is not a handbook or a page — list the handbooks instead."
        )
    return (await _canvas(workspace_code)).resolve(target)


async def children_of(workspace_code: str, target: str) -> list[Child] | None:
    """The live children of a handbook or a page, each with the number of its own live children.

    ``None`` — the target is not in the canvas.
    """
    canvas = await _canvas(workspace_code)
    node = canvas.resolve(target) if not is_root(target) else None
    if node is None:
        return None
    return [
        Child(node=canvas.node_of_page(p), child_count=len(canvas.kids(canvas.node_of_page(p))))
        for p in canvas.kids(node)
    ]


async def subtree(
    workspace_code: str, target: str | None = None, *, include_deleted: bool = False
) -> list[Branch] | None:
    """The tree below ``target`` whole — the depth limit keeps it small; from the root, every
    handbook of the canvas. ``None`` — the target is not in the canvas. ``include_deleted`` — with
    the deleted pages in their places (the person's tree view only)."""
    canvas = await _canvas(workspace_code, include_deleted=include_deleted)
    if is_root(target):
        return [canvas.branch(canvas.node_of_handbook(h)) for h in canvas.handbooks]
    node = canvas.resolve(target)
    return None if node is None else [canvas.branch(node)]


def _fragment(text: str, needles: list[str]) -> str | None:
    """The text around the earliest occurrence of any needle; ``None`` — none occurs."""
    folded = text.casefold()
    found = [(at, needle) for needle in needles if (at := folded.find(needle)) >= 0]
    if not found:
        return None
    at, needle = min(found)
    start = max(0, at - _FRAGMENT_RADIUS)
    end = min(len(text), at + len(needle) + _FRAGMENT_RADIUS)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


async def search(
    workspace_code: str, queries: list[str], under: str | None = None
) -> list[Hit] | None:
    """Handbooks and pages of the canvas whose title, description or text holds any of
    ``queries`` in any case — the variants a caller expects (word forms, synonyms), since there is
    no morphology; within ``under``'s branch when given (``None`` — that branch is not in the
    canvas).

    Each record comes once. The fragment comes from the first field that matched, in the order
    title, description, text, around the earliest variant in it. Blank variants are dropped;
    none left is a ``ValueError``.
    """
    needles = [query.strip().casefold() for query in queries if query.strip()]
    if not needles:
        raise ValueError("The search query is empty.")
    canvas = await _canvas(workspace_code)
    if is_root(under):
        roots = [canvas.node_of_handbook(h) for h in canvas.handbooks]
    else:
        start = canvas.resolve(under)
        if start is None:
            return None
        roots = [start]

    hits: list[Hit] = []
    stack = [canvas.branch(root) for root in reversed(roots)]
    while stack:
        branch = stack.pop()
        row = branch.node.page or branch.node.handbook
        for value in (row.title, row.description, row.body):
            fragment = _fragment(value, needles) if value else None
            if fragment is not None:
                hits.append(Hit(node=branch.node, fragment=fragment))
                break
        stack.extend(reversed(branch.children))
    return hits


__all__ = [
    "Branch",
    "Child",
    "Hit",
    "Node",
    "children_of",
    "handbook_branch",
    "is_root",
    "page_node",
    "resolve",
    "search",
    "subtree",
]
