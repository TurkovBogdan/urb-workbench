"""Why a source's page did not come, and when content_search fetches it again by itself.

The agent decides by it what to do with a source without material: a site that refuses
(``access_denied``, ``blocked``, ``not_found``) will not give the page to another refetch, a moment's
failure may, and a page content_search retries by itself is worth waiting for — a refetch after
``retry_at`` takes its text without downloading again.
"""

from __future__ import annotations

from src.modules.content_search import settings
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.services.retry import next_retry_at
from src.modules.research.crud.source_document import SourceDocumentWithPage, has_material
from src.modules.workbench.research.dto import PageFailure


async def page_failures(rows: list[SourceDocumentWithPage]) -> dict[str, PageFailure]:
    """``page code → its failure`` for the pages of these sources that have no text — one read of
    the last attempts. A page with its text, or one that is gone, is absent."""
    lacking = {page.code: page for _, page in rows if page is not None and not has_material(page)}
    attempts = await page_crud.last_fetches(list(lacking))
    budget = settings.fetch_retries()
    return {
        code: PageFailure(
            error=attempts[code].error if code in attempts else None,
            retry_at=next_retry_at(page, attempts.get(code), budget=budget),
        )
        for code, page in lacking.items()
    }


__all__ = ["page_failures"]
