"""``HANDBOOK@`` in the lookup — a handbook and its page under one prefix.

A code is looked up among handbooks first, then among pages; a page answers for its handbook in
everything but its own title. Settled in this order: no row — ``not_found``; the handbook not
mounted into the filter's workspace — ``foreign_scope``; the handbook or the page deleted —
``deleted``.

**Visibility is the mount.** A handbook belongs to no workspace: it is visible in the ones it is
mounted into, and a mount switched off (``enabled`` false) shows nothing — the same canvas the
agent reads. Without a workspace filter nothing is narrowed.

Both a handbook and a page open the handbook materials on that node — one address for either.
"""

from __future__ import annotations

from sqlalchemy import select

from src.core.database import session_scope
from src.modules.core_lookup import Filters, Miss, Preview, PreviewResult
from src.modules.handbook.codes import tagged
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.models import Handbook, HandbookMount, HandbookPage
from src.modules.workspace.lookup import workspace_filter


def materials_page(code: str) -> str:
    return f"/handbook/materials/{tagged(HANDBOOK_CODE_PREFIX, code)}"


async def handbook_preview(codes: list[str], filters: Filters) -> PreviewResult:
    narrowed = workspace_filter(filters)
    handbooks = select(
        Handbook.code,
        Handbook.code.label("handbook_code"),
        Handbook.deleted_at.is_not(None).label("deleted"),
        Handbook.title,
        Handbook.description,
    ).where(Handbook.code.in_(codes))
    async with session_scope() as s:
        rows = {row.code: row for row in await s.execute(handbooks)}
        rest = [code for code in codes if code not in rows]
        if rest:
            pages = (
                select(
                    HandbookPage.code,
                    HandbookPage.handbook_code,
                    (
                        HandbookPage.deleted_at.is_not(None) | Handbook.deleted_at.is_not(None)
                    ).label("deleted"),
                    HandbookPage.title,
                    HandbookPage.description,
                )
                .join(Handbook, Handbook.code == HandbookPage.handbook_code)
                .where(HandbookPage.code.in_(rest))
            )
            rows.update({row.code: row for row in await s.execute(pages)})
        mounted: set[str] | None = None
        if narrowed is not None and rows:
            mounts = select(HandbookMount.handbook_code).where(
                HandbookMount.workspace_code == narrowed,
                HandbookMount.enabled.is_(True),
                HandbookMount.handbook_code.in_({row.handbook_code for row in rows.values()}),
            )
            mounted = set((await s.execute(mounts)).scalars())
    result: dict[str, Preview | Miss] = {}
    for code in codes:
        row = rows.get(code)
        if row is None:
            result[code] = Miss.NOT_FOUND
        elif mounted is not None and row.handbook_code not in mounted:
            result[code] = Miss.FOREIGN_SCOPE
        elif row.deleted:
            result[code] = Miss.DELETED
        else:
            result[code] = Preview(row.title, row.description, materials_page(row.code))
    return result


__all__ = ["handbook_preview", "materials_page"]
