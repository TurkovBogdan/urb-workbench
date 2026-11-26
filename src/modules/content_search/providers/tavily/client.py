"""Tavily over its ``core_connectors`` connector — both roles.

Search (``/search``) gives the links with Tavily's ``score`` and a ``content`` fragment as the
summary. Fetching (``/extract``, up to ``pages_per_request`` urls, markdown) answers each url in
one of two lists: ``results`` with the text, or ``failed_results`` with a reason in words and no
status — such a page is ``fetch_failed``. A url in neither list is the engine's own failure.
"""

from __future__ import annotations

from typing import ClassVar, cast

from src.modules.content_search.constants import FETCH_FAILED
from src.modules.content_search.providers.base import (
    Failure,
    FetchEngine,
    FetchOutcome,
    SearchEngine,
    SearchHit,
)
from src.modules.content_search.providers.errors import no_answer, reason, text_outcome
from src.modules.content_search.providers.request import SearchRequest
from src.modules.core_connectors.connectors.tavily import (
    TavilyConnector,
    TavilyExtractParams,
    TavilySearchParams,
)
from src.modules.core_connectors.service import open_connector


class TavilyEngine(SearchEngine, FetchEngine):
    code: ClassVar[str] = "tavily"
    pages_per_request: ClassVar[int] = 20

    async def _connector(self, access: int | None = None) -> TavilyConnector:
        return cast(TavilyConnector, await open_connector(self.code, access=access))

    async def search(self, request: SearchRequest) -> list[SearchHit]:
        params = TavilySearchParams(
            query=request.query,
            max_results=request.max_results,
            include_domains=list(request.include_domains) or None,
            exclude_domains=list(request.exclude_domains) or None,
            time_range=request.time_range,
        )
        data = await (await self._connector()).search(params)
        items = [item for item in data.get("results") or [] if item.get("url")]
        return [
            SearchHit(
                url=item["url"],
                rank=rank,
                title=item.get("title"),
                score=item.get("score"),
                summary=item.get("content"),
            )
            for rank, item in enumerate(items, 1)
        ]

    async def fetch_pages(
        self, urls: list[str], *, access: int | None = None, retry: int = 0
    ) -> dict[str, FetchOutcome]:
        params = TavilyExtractParams(urls=urls, format="markdown", extract_depth="basic")
        data = await (await self._connector(access)).extract(params)
        found = {item.get("url"): item.get("raw_content") for item in data.get("results") or []}
        failed = {item.get("url"): item.get("error") for item in data.get("failed_results") or []}
        outcomes: dict[str, FetchOutcome] = {}
        for url in urls:
            if url in found:
                outcomes[url] = text_outcome(found[url])
            elif url in failed:
                outcomes[url] = FetchOutcome(
                    failure=Failure(FETCH_FAILED, None, reason(failed[url]) or "No reason given")
                )
            else:
                outcomes[url] = no_answer()
        return outcomes


__all__ = ["TavilyEngine"]
