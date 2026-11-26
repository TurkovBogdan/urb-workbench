"""The Firecrawl connector: a thin typed API client that returns native answers.

A method takes a parameter model, POSTs its body (camelCase) to a ``/v2/*`` endpoint and returns
Firecrawl's NATIVE JSON answer with no domain mapping. ``crawl`` is asynchronous (it returns an
``id``), its status is fetched by ``crawl_status(job_id)``. HTTP, the address and authorization are
in ``HttpConnector``; the key comes with the access record. Authentication —
``Authorization: Bearer``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from src.core.settings import Field, StrField
from src.modules.core_connectors.connectors.base import HttpConnector
from src.modules.core_connectors.connectors.groups import GROUP_SEARCH
from src.modules.core_connectors.connectors.firecrawl.params import (
    FirecrawlCrawlParams,
    FirecrawlMapParams,
    FirecrawlScrapeParams,
    FirecrawlSearchParams,
)
from src.modules.core_connectors.connectors.passport import BalanceMetric, ConnectorBalance


class FirecrawlConnector(HttpConnector):
    SERVICE: ClassVar[str] = "firecrawl"
    NAME: ClassVar[str] = "Firecrawl"
    DESCRIPTION: ClassVar[str] = "Scraping, search and crawling of sites."
    GROUP: ClassVar[str] = GROUP_SEARCH
    BASE_URL: ClassVar[str] = "https://api.firecrawl.dev"
    TIMEOUT: ClassVar[float] = 120.0
    FIELDS: ClassVar[tuple[Field, ...]] = (
        StrField(
            key="api_key",
            label="API key",
            description="Get one: [firecrawl.dev](https://www.firecrawl.dev/app/api-keys)",
            secret=True,
        ),
    )
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)

    async def usage(self) -> dict[str, Any]:
        """The team's credit remainder (``GET /v2/team/credit-usage``):
        ``data.remainingCredits`` / ``data.planCredits`` + the bounds of the billing period."""
        return await self._request("GET", "/v2/team/credit-usage")

    async def _fetch_balance(self) -> dict[str, Any]:
        return await self.usage()

    def _parse_balance(self, raw: dict[str, Any]) -> ConnectorBalance:
        """Firecrawl's credit metric: used = ``planCredits - remainingCredits`` of ``planCredits``.
        The separate token axis (``token_usage``) is not part of it yet."""
        data = raw.get("data") or {}
        available = data.get("remainingCredits")
        total = data.get("planCredits")
        used = total - available if total is not None and available is not None else None
        metrics = []
        if used is not None and total is not None:
            metrics.append(
                BalanceMetric.usage("Credits", used=used, total=total, unit="credits", code="credits")
            )
        return ConnectorBalance(service=self.SERVICE, name=self.NAME, metrics=metrics)

    async def scrape(self, params: FirecrawlScrapeParams) -> dict[str, Any]:
        return await self._post("/v2/scrape", params.to_payload())

    async def search(self, params: FirecrawlSearchParams) -> dict[str, Any]:
        return await self._post("/v2/search", params.to_payload())

    async def map(self, params: FirecrawlMapParams) -> dict[str, Any]:
        return await self._post("/v2/map", params.to_payload())

    async def crawl(self, params: FirecrawlCrawlParams) -> dict[str, Any]:
        """Starts a crawl (async): the answer is ``{id, url}``; the status — ``crawl_status(id)``."""
        return await self._post("/v2/crawl", params.to_payload())

    async def crawl_status(self, job_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/v2/crawl/{job_id}")


__all__ = ["FirecrawlConnector"]
