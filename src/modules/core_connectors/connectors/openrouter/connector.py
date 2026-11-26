"""The OpenRouter connector — only the key's balance and limits (not inference).

The full OpenRouter provider (chat completions, provider routing, structured output, the model
catalogue) is NOT pulled in here — observability needs only the remainder. HTTP, the address and
authorization are in ``HttpConnector``, the base is ``openrouter.ai/api/v1``, the auth is
``Bearer``. All the amounts are USD (float).

The balance is **two independent metrics** (checked live):
- «Key limit» — ``GET /api/v1/key``: ``usage`` of ``limit`` (the key's spending cap);
- «Balance» — ``GET /api/v1/credits``: ``total_credits − total_usage`` (may be negative).
``/credits`` is best-effort: if it is unavailable, the limit metric stays.
"""

from __future__ import annotations

from typing import Any, ClassVar

import httpx

from src.core.settings import Field, StrField
from src.modules.core_connectors.connectors.base import HttpConnector
from src.modules.core_connectors.connectors.groups import GROUP_MODELS
from src.modules.core_connectors.connectors.passport import BalanceMetric, ConnectorBalance


class OpenRouterConnector(HttpConnector):
    SERVICE: ClassVar[str] = "openrouter"
    NAME: ClassVar[str] = "OpenRouter"
    DESCRIPTION: ClassVar[str] = "A gateway to LLMs of different providers."
    GROUP: ClassVar[str] = GROUP_MODELS
    BASE_URL: ClassVar[str] = "https://openrouter.ai/api/v1"
    TIMEOUT: ClassVar[float] = 30.0
    FIELDS: ClassVar[tuple[Field, ...]] = (
        StrField(
            key="api_key",
            label="API key",
            description="Get one: [openrouter.ai/settings/keys](https://openrouter.ai/settings/keys)",
            secret=True,
        ),
    )
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)

    async def key_info(self) -> dict[str, Any]:
        """``GET /api/v1/key`` — the key's limit/remainder/spending (``data.usage``/``limit``/…)."""
        return await self._request("GET", "/key")

    async def credits(self) -> dict[str, Any]:
        """``GET /api/v1/credits`` — ``data.total_credits``/``total_usage`` (the account's credits)."""
        return await self._request("GET", "/credits")

    async def _fetch_balance(self) -> dict[str, Any]:
        """The key's limit is required; the account's credits are best-effort (may be unavailable)."""
        key = await self.key_info()
        try:
            account_credits = await self.credits()
        except httpx.HTTPError:
            account_credits = None
        return {"key": key, "credits": account_credits}

    def _parse_balance(self, raw: dict[str, Any]) -> ConnectorBalance:
        metrics: list[BalanceMetric] = []

        key_data = (raw.get("key") or {}).get("data") or {}
        usage, limit = key_data.get("usage"), key_data.get("limit")
        if usage is not None and limit is not None:
            metrics.append(
                BalanceMetric.usage("Key limit", used=usage, total=limit, unit="USD", code="key_limit")
            )

        credits_data = (raw.get("credits") or {}).get("data") or {}
        total, used = credits_data.get("total_credits"), credits_data.get("total_usage")
        if total is not None and used is not None:
            metrics.append(BalanceMetric.money("Balance", round(total - used, 4), code="balance"))

        return ConnectorBalance(service=self.SERVICE, name=self.NAME, metrics=metrics)


__all__ = ["OpenRouterConnector"]
