"""Why a source's page did not come, and when web_search fetches it again by itself.

The agent decides by it what to do with a source without material: a site that refuses
(``access_denied``, ``blocked``, ``not_found``) will not give the page to another refetch, a moment's
failure may, and a page web_search retries by itself is worth waiting for — a refetch after
``retry_at`` takes its text without downloading again.
"""

from __future__ import annotations

from src.modules.research.crud.source_document import SourceDocumentWithPage, has_material
from src.modules.web_search import service as web_search
from src.modules.workbench.research.dto import PageFailure


async def page_failures(rows: list[SourceDocumentWithPage]) -> dict[str, PageFailure]:
    """``page code → its failure`` for the pages of these sources that have no text — one read of
    the last attempts. A page with its text, or one that is gone, is absent."""
    lacking = {page.code: page for _, page in rows if page is not None and not has_material(page)}
    attempts = await web_search.page_fetch_last_by_page_codes(list(lacking))
    return {
        code: PageFailure(
            error=attempts[code].error if code in attempts else None,
            retry_at=web_search.page_retry_at(page, attempts.get(code)),
        )
        for code, page in lacking.items()
    }


__all__ = ["page_failures"]
