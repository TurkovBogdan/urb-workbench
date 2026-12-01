"""The Tavily connector: a thin typed API client that returns native answers.

A method takes a parameter model, POSTs its body to the endpoint and returns Tavily's NATIVE JSON
answer with no domain mapping — the consumer builds the shape it needs itself. HTTP, the address
and authorization are in ``HttpConnector``; the key comes with the access record. Authentication —
``Authorization: Bearer``.
"""

from __future__ import annotations

from typing import Any, ClassVar

from src.core.settings import Field, StrField
from src.modules.core_connectors.connectors.base import HttpConnector
from src.modules.core_connectors.connectors.groups import GROUP_SEARCH
from src.modules.core_connectors.connectors.passport import BalanceMetric, ConnectorBalance
from src.modules.core_connectors.connectors.tavily.params import (
    TavilyCrawlParams,
    TavilyExtractParams,
    TavilyMapParams,
    TavilySearchParams,
)


class TavilyConnector(HttpConnector):
    SERVICE: ClassVar[str] = "tavily"
    NAME: ClassVar[str] = "Tavily"
    DESCRIPTION: ClassVar[str] = "Web search and page extraction."
    GROUP: ClassVar[str] = GROUP_SEARCH
    BASE_URL: ClassVar[str] = "https://api.tavily.com"
    TIMEOUT: ClassVar[float] = 60.0
    FIELDS: ClassVar[tuple[Field, ...]] = (
        StrField(
            key="api_key",
            label="API key",
            description="Get one: [app.tavily.com](https://app.tavily.com/home)",
            secret=True,
        ),
    )
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)

    async def usage(self) -> dict[str, Any]:
        """Credit spending and limit of the key and the account (``GET /usage``): the remainder is
        ``account.plan_limit - account.plan_usage``. The breakdown by method is inside."""
        return await self._request("GET", "/usage")

    async def _fetch_balance(self) -> dict[str, Any]:
        return await self.usage()

    def _parse_balance(self, raw: dict[str, Any]) -> ConnectorBalance:
        """Tavily's credit metric: ``account.plan_usage`` used of ``plan_limit``. Tavily reports no
        money amount."""
        account = raw.get("account") or {}
        used = account.get("plan_usage")
        total = account.get("plan_limit")
        metrics = []
        if used is not None and total is not None:
            metrics.append(
                BalanceMetric.usage("Credits", used=used, total=total, unit="credits", code="credits")
            )
        return ConnectorBalance(service=self.SERVICE, name=self.NAME, metrics=metrics)

    async def search(self, params: TavilySearchParams) -> dict[str, Any]:
        return await self._post("/search", params.to_payload())

    async def extract(self, params: TavilyExtractParams) -> dict[str, Any]:
        return await self._post("/extract", params.to_payload())

    async def map(self, params: TavilyMapParams) -> dict[str, Any]:
        return await self._post("/map", params.to_payload())

    async def crawl(self, params: TavilyCrawlParams) -> dict[str, Any]:
        return await self._post("/crawl", params.to_payload())


__all__ = ["TavilyConnector"]
