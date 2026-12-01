"""``WEB_SEARCH@`` and ``WEB_PAGE@`` in the lookup — what a run's and a page's code stand for.

A run is titled by its query and described by its search engine — by the name its connector
carries, as the launch form shows it, or by its code once no connector knows it; a page by its
title (its url when it has none) and described by its url. Neither lives in a workspace: the
workspace filter is not theirs and is ignored. No row — ``not_found``; a deleted row — ``deleted``.

The paths of the pages are built here once: the previews, the agent's ``interface_open`` and the
interface's routes (``web/src/features/web_search/routes.ts``) name the same addresses.
"""

from __future__ import annotations

from src.modules.core_connectors.service import passports
from src.modules.core_lookup import Filters, Miss, Preview, PreviewResult
from src.modules.web_search.codes import tagged
from src.modules.web_search.constants import PAGE_CODE_PREFIX, SEARCH_CODE_PREFIX
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import search as search_crud

# A query is a sentence, not a title: the preview shows its beginning.
_TITLE_MAX = 160


def search_path(code: str) -> str:
    """The interface's page of a run."""
    return f"/web-search/searches/{tagged(SEARCH_CODE_PREFIX, code)}"


def page_path(code: str) -> str:
    """The interface's page of a page."""
    return f"/web-search/pages/{tagged(PAGE_CODE_PREFIX, code)}"


def _short(text: str) -> str:
    return text if len(text) <= _TITLE_MAX else text[: _TITLE_MAX - 1] + "…"


async def search_preview(codes: list[str], filters: Filters) -> PreviewResult:
    rows = {row.code: row for row in await search_crud.search_list_by_codes(codes, include_deleted=True)}
    names = {passport.service: passport.name for passport in passports()}
    result: dict[str, Preview | Miss] = {}
    for code in codes:
        row = rows.get(code)
        if row is None:
            result[code] = Miss.NOT_FOUND
        elif row.deleted_at is not None:
            result[code] = Miss.DELETED
        else:
            result[code] = Preview(
                title=_short(row.query),
                description=names.get(row.search_engine, row.search_engine),
                link=search_path(code),
            )
    return result


async def page_preview(codes: list[str], filters: Filters) -> PreviewResult:
    rows = {row.code: row for row in await page_crud.page_list_by_codes(codes, include_deleted=True)}
    result: dict[str, Preview | Miss] = {}
    for code in codes:
        row = rows.get(code)
        if row is None:
            result[code] = Miss.NOT_FOUND
        elif row.deleted_at is not None:
            result[code] = Miss.DELETED
        else:
            result[code] = Preview(
                title=_short(row.title or row.url),
                description=row.url if row.title else row.host,
                link=page_path(code),
            )
    return result


__all__ = ["page_path", "page_preview", "search_path", "search_preview"]
