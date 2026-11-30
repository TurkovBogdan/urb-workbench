"""CRUD for ``HandbookPage`` — the tree inside a handbook, written by the person and by the agent.

Each function owns its session. ``None`` / ``False`` means there is no such live row; a broken
rule is a ``ValueError`` naming the rule and the numbers, raised before anything is written.

**What the service holds that the schema cannot.** The parent is alive and in the same handbook; a
move does not put a page under itself; the tree stays within ``DEPTH_MAX`` levels, a moved
subtree counted whole; a segment is free among live siblings (the partial index is the safety net,
this is the refusal that names the sibling). Depth is found by climbing to the root — the tree is
at most four levels, so the climb is at most three reads.

**One writer at a time on the structure.** The person and the agent both move pages, and two
crossing moves, each valid alone, can close a cycle. Every structural change (create, move,
rename, delete, restore) runs inside ``write_scope`` — ``BEGIN IMMEDIATE`` on SQLite already
serialises writers — and on PostgreSQL also takes one transaction-level advisory lock for the
whole handbook tree.

**Deleting.** Soft by default. A page with live children is not deleted unless ``with_branch``
says the whole branch goes — the agent surface never passes it and refuses with the list; the
interface asks the person. A branch is deleted under one mark, and a restore brings back exactly
what left with it.

Every write goes through the ORM, so the change feed sees each row it touched.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, text

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.handbook.constants import (
    BODY_MAX,
    DESCRIPTION_MAX,
    SORT_DEFAULT,
    SORT_STEP,
    TITLE_MAX,
)
from src.modules.handbook.crud.code import handbook_new_code
from src.modules.handbook.crud.file import handbook_files_take
from src.modules.handbook.file_owner import release_pages_everywhere
from src.modules.handbook.models import Handbook, HandbookPage
from src.modules.handbook.rules import TOP_PAGE_DEPTH, depth_problem, segment_problem
from src.modules.handbook.text import fit

# ``"handbook"`` in ASCII — one key for the whole tree: structure changes are rare and short, and a
# per-handbook key would not stop a move across two handbooks from racing anyway.
_TREE_LOCK_KEY = 0x68616E64626F6F6B

# ``after_code`` left out: the page keeps its place (or goes to the end of a new row).
KEEP: object = object()


class PageHasChildren(ValueError):
    """A page with live children was asked to go alone. The surfaces need the children, not only
    the sentence: the interface asks the person what to do with them, the agent is told which to
    delete first.

    ``children`` holds ``(code, segment)`` pairs, not rows: the refusal rolls the session back, and
    a row read after that is detached and expired.
    """

    def __init__(self, code: str, children: list[HandbookPage]) -> None:
        self.code = code
        self.children = [(c.code, c.segment) for c in children]
        listed = ", ".join(f"HANDBOOK@{c} ({segment})" for c, segment in self.children)
        super().__init__(
            f"HANDBOOK@{code} has {len(children)} live child page(s): {listed} — delete them "
            "first, or delete the whole branch."
        )


@dataclass(frozen=True)
class _Parent:
    """Where a page hangs: its handbook, the parent page (``None`` — the handbook's top level), and
    the depth of that parent (the handbook is 1)."""

    handbook: Handbook
    page: HandbookPage | None
    depth: int

    @property
    def page_code(self) -> str | None:
        return self.page.code if self.page else None

    @property
    def name(self) -> str:
        if self.page:
            return f"page {self.page.segment!r}"
        return f"handbook {self.handbook.segment!r}"


async def _lock_tree(s) -> None:
    if s.bind.dialect.name == "postgresql":
        await s.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _TREE_LOCK_KEY})


def _segment(value: str) -> str:
    problem = segment_problem(value)
    if problem:
        raise ValueError(f"Page segment refused: {problem}.")
    return value


def _title(value: str) -> str:
    title = fit(value.strip(), TITLE_MAX, "Page title")
    if not title:
        raise ValueError("Page title is empty — a page is found by its title in every list.")
    return title


async def _ancestors(s, page: HandbookPage) -> list[HandbookPage]:
    """The page's parents up to the handbook's top level, nearest first."""
    chain: list[HandbookPage] = []
    seen = {page.code}
    current = page
    while current.parent_code is not None and current.parent_code not in seen:
        current = await s.get(HandbookPage, current.parent_code)
        if current is None:
            break
        seen.add(current.code)
        chain.append(current)
    return chain


async def _depth(s, page: HandbookPage) -> int:
    return TOP_PAGE_DEPTH + len(await _ancestors(s, page))


async def _descendants(s, code: str, *, live_only: bool) -> list[HandbookPage]:
    """Every page below ``code``, breadth first; ``seen`` guards against a cycle that reached the
    database past the service."""
    found: list[HandbookPage] = []
    seen = {code}
    frontier = [code]
    while frontier:
        stmt = select(HandbookPage).where(HandbookPage.parent_code.in_(frontier))
        if live_only:
            stmt = stmt.where(HandbookPage.deleted_at.is_(None))
        children = [c for c in (await s.scalars(stmt)).all() if c.code not in seen]
        seen.update(c.code for c in children)
        found.extend(children)
        frontier = [c.code for c in children]
    return found


async def _height(s, page: HandbookPage, *, live_only: bool = True) -> int:
    """Levels in the branch rooted at ``page``, the page itself counted."""
    height, frontier = 1, [page.code]
    seen = {page.code}
    while True:
        stmt = select(HandbookPage.code).where(HandbookPage.parent_code.in_(frontier))
        if live_only:
            stmt = stmt.where(HandbookPage.deleted_at.is_(None))
        frontier = [c for c in (await s.scalars(stmt)).all() if c not in seen]
        if not frontier:
            return height
        seen.update(frontier)
        height += 1


async def _parent(s, code: str) -> _Parent:
    """Resolve a parent given by code — a handbook (its top level) or a page. Both must be alive."""
    handbook = await s.get(Handbook, code)
    if handbook is not None:
        if handbook.deleted_at is not None:
            raise ValueError(
                f"HANDBOOK@{code} is a deleted handbook — nothing can be added to it."
            )
        return _Parent(handbook=handbook, page=None, depth=1)
    page = await s.get(HandbookPage, code)
    if page is None or page.deleted_at is not None:
        raise ValueError(f"HANDBOOK@{code} is neither a live handbook nor a live page of one.")
    handbook = await s.get(Handbook, page.handbook_code)
    if handbook is None or handbook.deleted_at is not None:
        raise ValueError(f"HANDBOOK@{code} belongs to a deleted handbook.")
    return _Parent(handbook=handbook, page=page, depth=await _depth(s, page))


def _siblings(stmt, handbook_code: str, parent_code: str | None):
    stmt = stmt.where(HandbookPage.handbook_code == handbook_code)
    if parent_code is None:
        return stmt.where(HandbookPage.parent_code.is_(None))
    return stmt.where(HandbookPage.parent_code == parent_code)


async def _require_segment_free(
    s, parent: _Parent, segment: str, *, own_code: str | None = None
) -> None:
    holder = await s.scalar(
        _siblings(select(HandbookPage), parent.handbook.code, parent.page_code).where(
            HandbookPage.segment == segment, HandbookPage.deleted_at.is_(None)
        )
    )
    if holder is not None and holder.code != own_code:
        raise ValueError(
            f"The segment {segment!r} is taken under the {parent.name} by the page "
            f"{holder.title!r} (HANDBOOK@{holder.code}) — a path must lead to one page. Pick "
            "another segment."
        )


async def _bottom_sort(s, handbook_code: str, parent_code: str | None) -> int:
    lowest = await s.scalar(
        _siblings(select(func.min(HandbookPage.sort)), handbook_code, parent_code).where(
            HandbookPage.deleted_at.is_(None)
        )
    )
    return SORT_DEFAULT if lowest is None else lowest - SORT_STEP


async def _place_after(s, page: HandbookPage, after_code: str | None) -> None:
    """Put ``page`` right after ``after_code`` among its live siblings (``None`` — first) and
    renumber the row, as ``tasks`` does: an even row never runs out of gaps."""
    await s.flush()
    row = list(
        (
            await s.scalars(
                _siblings(select(HandbookPage), page.handbook_code, page.parent_code)
                .where(HandbookPage.deleted_at.is_(None))
                .order_by(HandbookPage.sort.desc(), HandbookPage.code.asc())
            )
        ).all()
    )
    if after_code is not None and all(item.code != after_code for item in row):
        raise ValueError(
            f"HANDBOOK@{after_code} is not a sibling of HANDBOOK@{page.code} — a page is placed "
            "only among the pages of its own parent."
        )
    order = [item for item in row if item.code != page.code]
    at = 0 if after_code is None else next(i for i, x in enumerate(order) if x.code == after_code) + 1
    order.insert(at, page)
    top = len(order) * SORT_STEP
    for index, item in enumerate(order):
        item.sort = top - index * SORT_STEP


async def page_create(
    *,
    parent_code: str,
    segment: str,
    title: str,
    description: str | None = None,
    body: str | None = None,
) -> HandbookPage:
    """A new page under a handbook (its top level) or under a page, at the end of that row."""
    values = {
        "segment": _segment(segment),
        "title": _title(title),
        "description": fit(description, DESCRIPTION_MAX, "Page description"),
        "body": fit(body, BODY_MAX, "Page body"),
    }
    async with write_scope() as s:
        await _lock_tree(s)
        parent = await _parent(s, parent_code)
        problem = depth_problem(parent.depth)
        if problem:
            raise ValueError(f"A page cannot go under the {parent.name}: {problem}.")
        await _require_segment_free(s, parent, values["segment"])
        row = HandbookPage(
            code=await handbook_new_code(s),
            handbook_code=parent.handbook.code,
            parent_code=parent.page_code,
            sort=await _bottom_sort(s, parent.handbook.code, parent.page_code),
            **values,
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def page_deleted_roots(handbook_code: str) -> list[HandbookPage]:
    """The handbook's trash: every deletion once, by the page it started at — the branch that left
    with it comes back with its restore, so listing those too would offer to restore one twice.
    Newest deletion first."""
    async with session_scope() as s:
        deleted = list(
            (
                await s.scalars(
                    select(HandbookPage)
                    .where(
                        HandbookPage.handbook_code == handbook_code,
                        HandbookPage.deleted_at.is_not(None),
                    )
                    .order_by(HandbookPage.deleted_at.desc(), HandbookPage.code.asc())
                )
            ).all()
        )
    marks = {page.code: page.deleted_at for page in deleted}
    return [page for page in deleted if marks.get(page.parent_code) != page.deleted_at]


async def page_get(code: str, *, include_deleted: bool = False) -> HandbookPage | None:
    stmt = select(HandbookPage).where(HandbookPage.code == code)
    if not include_deleted:
        stmt = stmt.where(HandbookPage.deleted_at.is_(None))
    async with session_scope() as s:
        return await s.scalar(stmt)


async def page_update(
    code: str,
    *,
    title: str | None = None,
    description: str | None = None,
    body: str | None = None,
    segment: str | None = None,
    parent_code: str | None = None,
    after_code: str | None | object = KEEP,
) -> HandbookPage | None:
    """Edit fields, rename, move and place — one call, all checked before anything is written.

    ``parent_code`` — move under that handbook (its top level) or page, this handbook or another
    one: a page crossing into another handbook takes its whole branch along, the deleted rows of it
    too, so a later restore finds them in the same handbook; ``after_code`` — place right after
    that sibling, ``None`` — first in the row; left out, a moved page goes to the end of its new
    row and an unmoved one stays put. ``None`` in the result — no such live page.
    """
    values: dict[str, str] = {}
    if title is not None:
        values["title"] = _title(title)
    if description is not None:
        values["description"] = fit(description, DESCRIPTION_MAX, "Page description")
    if body is not None:
        values["body"] = fit(body, BODY_MAX, "Page body")
    if segment is not None:
        values["segment"] = _segment(segment)
    structural = "segment" in values or parent_code is not None or after_code is not KEEP

    async with write_scope() as s:
        if structural:
            await _lock_tree(s)
        row = await s.get(HandbookPage, code)
        if row is None or row.deleted_at is not None:
            return None
        current = await _parent(s, row.parent_code or row.handbook_code)
        target = current

        if parent_code is not None:
            target = await _parent(s, parent_code)
            if target.page is not None and (
                target.page.code == code
                or code in {a.code for a in await _ancestors(s, target.page)}
            ):
                raise ValueError(
                    f"HANDBOOK@{code} cannot move under the {target.name}: that page is inside "
                    "its own branch, and the move would close a loop."
                )
            problem = depth_problem(target.depth, await _height(s, row))
            if problem:
                raise ValueError(
                    f"HANDBOOK@{code} cannot move under the {target.name}: {problem}."
                )

        crossing = target.handbook.code != row.handbook_code
        moved = crossing or target.page_code != row.parent_code
        if moved or "segment" in values:
            await _require_segment_free(
                s, target, values.get("segment", row.segment), own_code=code
            )

        for field, value in values.items():
            setattr(row, field, value)
        if crossing:
            for page in (row, *await _descendants(s, code, live_only=False)):
                page.handbook_code = target.handbook.code
        if moved:
            row.parent_code = target.page_code
            if after_code is KEEP:
                row.sort = await _bottom_sort(s, row.handbook_code, row.parent_code)
        if after_code is not KEEP:
            await _place_after(s, row, after_code)
        await s.flush()
        await s.refresh(row)
    return row


async def _branch_stamp(s, branch: list[str]) -> datetime:
    """A deletion mark nothing in the branch carries yet — one second of precision would otherwise
    let an earlier, separate deletion come back with this branch's restore (``tasks`` does the
    same)."""
    taken = set(
        (
            await s.scalars(
                select(HandbookPage.deleted_at).where(
                    HandbookPage.code.in_(branch), HandbookPage.deleted_at.is_not(None)
                )
            )
        ).all()
    )
    stamp = utc_now()
    while stamp in taken:
        stamp += timedelta(seconds=1)
    return stamp


async def page_delete(code: str, *, with_branch: bool = False, hard: bool = False) -> bool:
    """Delete a page — softly by default. ``True`` — it existed.

    Live children refuse the delete unless ``with_branch``; then the whole branch goes under one
    mark (soft) or physically (hard).

    A soft delete keeps the pages' files: the page comes back with them. The hard one is no
    surface's — the handbook has no final deletion — but it still lets the files go properly: the
    binding rows leave with the branch, and its pages are released from the storage after the
    commit, which the FK cascade could not do.
    """
    gone: list[str] = []
    async with write_scope() as s:
        await _lock_tree(s)
        row = await s.get(HandbookPage, code)
        if row is None:
            return False
        live_below = await _descendants(s, code, live_only=True)
        if live_below and not with_branch:
            raise PageHasChildren(code, [c for c in live_below if c.parent_code == code])
        if hard:
            below_all = await _descendants(s, code, live_only=False)
            gone = [code, *(page.code for page in below_all)]
            await handbook_files_take(s, gone)
            # Leaves first: the FK cascade would otherwise remove a child the session still
            # means to delete, and the change feed would never hear of it.
            for below in reversed(below_all):
                await s.delete(below)
                await s.flush()
            await s.delete(row)
        elif row.deleted_at is None:
            # The mark is checked against the whole branch, the already deleted included: those
            # are exactly the rows whose own mark it must not repeat.
            whole = [code, *(n.code for n in await _descendants(s, code, live_only=False))]
            stamp = await _branch_stamp(s, whole)
            for page in (row, *live_below):
                page.deleted_at = stamp
    await release_pages_everywhere(gone)
    return True


async def page_restore(code: str) -> bool:
    """Bring a deleted page back with what left with it. ``True`` — it was deleted and is back.

    Refused while the parent or the handbook is deleted (restore that first), while a live sibling
    holds the segment, or when the branch would no longer fit the depth limit.
    """
    async with write_scope() as s:
        await _lock_tree(s)
        row = await s.get(HandbookPage, code)
        if row is None or row.deleted_at is None:
            return False
        if row.parent_code is not None:
            parent_row = await s.get(HandbookPage, row.parent_code)
            if parent_row is None or parent_row.deleted_at is not None:
                raise ValueError(
                    f"HANDBOOK@{code} sits under a deleted page (HANDBOOK@{row.parent_code}) — "
                    "restore that one first."
                )
        parent = await _parent(s, row.parent_code or row.handbook_code)
        await _require_segment_free(s, parent, row.segment, own_code=code)

        stamp = row.deleted_at
        branch = [row] + [
            n for n in await _descendants(s, code, live_only=False) if n.deleted_at == stamp
        ]
        height = _restored_height(row, branch)
        problem = depth_problem(parent.depth, height)
        if problem:
            raise ValueError(
                f"HANDBOOK@{code} cannot come back under the {parent.name}: {problem}."
            )
        for page in branch:
            page.deleted_at = None
    return True


def _restored_height(root: HandbookPage, branch: list[HandbookPage]) -> int:
    """Levels of the branch a restore brings back, the root counted."""
    by_parent: dict[str | None, list[HandbookPage]] = {}
    for page in branch:
        by_parent.setdefault(page.parent_code, []).append(page)
    height, frontier = 1, [root.code]
    while True:
        frontier = [c.code for code in frontier for c in by_parent.get(code, [])]
        if not frontier:
            return height
        height += 1


__all__ = [
    "KEEP",
    "PageHasChildren",
    "page_create",
    "page_delete",
    "page_deleted_roots",
    "page_get",
    "page_restore",
    "page_update",
]
