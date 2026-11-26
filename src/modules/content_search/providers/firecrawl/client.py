"""Firecrawl over its ``core_connectors`` connector — both roles.

Search (``/v2/search`` → ``data.web[]``) gives the links with the page's ``description`` as the
summary; Firecrawl scores nothing and filters no domains. Fetching (``/v2/scrape``) takes one url
per request: the page's own HTTP status comes back in ``metadata.statusCode``, and a call refused
for one url (a rate limit, a timeout) does not stop the others of the batch.
"""

from __future__ import annotations

from typing import Any, ClassVar, cast

from src.modules.content_search.constants import FETCH_FAILED
from src.modules.content_search.providers.base import (
    Failure,
    FetchEngine,
    FetchOutcome,
    SearchEngine,
    SearchHit,
)
from src.modules.content_search.providers.errors import (
    call_failure,
    http_status,
    reason,
    status_failure,
    text_outcome,
)
from src.modules.content_search.providers.request import SearchRequest
from src.modules.core_connectors.connectors.firecrawl import (
    FirecrawlConnector,
    FirecrawlScrapeParams,
    FirecrawlSearchParams,
)
from src.modules.core_connectors.service import open_connector

_TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}


class FirecrawlEngine(SearchEngine, FetchEngine):
    code: ClassVar[str] = "firecrawl"
    pages_per_request: ClassVar[int] = 1

    async def _connector(self, access: int | None = None) -> FirecrawlConnector:
        return cast(FirecrawlConnector, await open_connector(self.code, access=access))

    async def search(self, request: SearchRequest) -> list[SearchHit]:
        params = FirecrawlSearchParams(
            query=request.query,
            limit=request.max_results,
            tbs=_TBS.get(request.time_range) if request.time_range else None,
        )
        data = await (await self._connector()).search(params)
        web = [item for item in (data.get("data") or {}).get("web") or [] if item.get("url")]
        return [
            SearchHit(
                url=item["url"],
                rank=rank,
                title=item.get("title"),
                summary=item.get("description"),
            )
            for rank, item in enumerate(web, 1)
        ]

    async def fetch_pages(
        self, urls: list[str], *, access: int | None = None, retry: int = 0
    ) -> dict[str, FetchOutcome]:
        connector = await self._connector(access)
        outcomes: dict[str, FetchOutcome] = {}
        for url in urls:
            try:
                data = await connector.scrape(FirecrawlScrapeParams(url=url, formats=["markdown"]))
            except Exception as exc:  # noqa: BLE001 — one url's call failed, the others still go
                outcomes[url] = FetchOutcome(failure=call_failure(exc))
                continue
            outcomes[url] = scraped(data)
        return outcomes


def scraped(data: dict[str, Any]) -> FetchOutcome:
    """The outcome of one ``/v2/scrape`` answer."""
    if data.get("success") is False:
        return FetchOutcome(
            failure=Failure(FETCH_FAILED, None, reason(data.get("error")) or "No reason given")
        )
    page = data.get("data") or {}
    metadata = page.get("metadata") or {}
    failure = status_failure(http_status(metadata.get("statusCode")), metadata.get("error"))
    if failure is not None:
        return FetchOutcome(failure=failure)
    return text_outcome(page.get("markdown"))


__all__ = ["FirecrawlEngine", "scraped"]
