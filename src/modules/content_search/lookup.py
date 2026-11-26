"""``SEARCH@`` and ``PAGE@`` in the lookup — what a run's and a page's code stand for.

A run is titled by its query and described by its search engine — by the name its connector
carries, as the launch form shows it, or by its code once no connector knows it; a page by its
title (its url when it has none) and described by its url. Neither lives in a workspace: the
workspace filter is not theirs and is ignored. No row — ``not_found``; a deleted row — ``deleted``.
"""

from __future__ import annotations

from src.modules.content_search.codes import tagged
from src.modules.content_search.constants import PAGE_CODE_PREFIX, SEARCH_CODE_PREFIX
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.crud import query as query_crud
from src.modules.core_connectors.service import passports
from src.modules.core_lookup import Filters, Miss, Preview, PreviewResult

# A query is a sentence, not a title: the preview shows its beginning.
_TITLE_MAX = 160


def query_page(code: str) -> str:
    return f"/content-search/queries/{tagged(SEARCH_CODE_PREFIX, code)}"


def page_page(code: str) -> str:
    return f"/content-search/pages/{tagged(PAGE_CODE_PREFIX, code)}"


def _short(text: str) -> str:
    return text if len(text) <= _TITLE_MAX else text[: _TITLE_MAX - 1] + "…"


async def search_preview(codes: list[str], filters: Filters) -> PreviewResult:
    rows = {row.code: row for row in await query_crud.queries_any(codes)}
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
                link=query_page(code),
            )
    return result


async def page_preview(codes: list[str], filters: Filters) -> PreviewResult:
    rows = {row.code: row for row in await page_crud.pages_any(codes)}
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
                link=page_page(code),
            )
    return result


__all__ = ["page_page", "page_preview", "query_page", "search_preview"]
