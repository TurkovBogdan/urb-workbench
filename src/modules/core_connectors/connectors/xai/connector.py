"""The xAI (Grok) connector: inference + billing with one access record.

The vendor has two surfaces with **different** hosts and **different** keys: inference
``api.x.ai`` (the ``api_key`` field) and billing ``management-api.x.ai`` (the
``management_api_key`` field, Console → Settings → Management Keys, the *Management Keys Read*
right). It is one account with two secrets, so the connector is one, and which host to call is a
detail of the method.

The heart of search is ``responses()`` (``POST /v1/responses``): an agentic loop on xAI's side with
server-side tools (web_search/x_search/code_execution/collections_search). xAI has NO separate
search endpoint — «search» is inference with ``tools``, and the answer is the model's synthesis +
URL sources. The other inference methods are read-only: the model catalogue, tokenize, the key's
info.

Media generation / voice / files / embeddings are deliberately not covered — they are outside the
task of searching for content. The legacy ``/v1/chat/completions`` (the retired Live Search) is not
added.
"""

from __future__ import annotations

import time
from typing import Any, ClassVar

from src.core.settings import Field, StrField
from src.modules.core_connectors.connectors.base import HttpConnector, failure_fields
from src.modules.core_connectors.connectors.groups import GROUP_MODELS
from src.modules.core_connectors.connectors.passport import (
    BalanceMetric,
    ConnectorBalance,
    ConnectorCheck,
)
from src.modules.core_connectors.connectors.xai.params import (
    XaiResponsesParams,
    XaiTokenizeParams,
)
from src.modules.core_connectors.errors import BALANCE_MANAGEMENT_KEY_MISSING

_CENTS_PER_USD = 100


class XaiConnector(HttpConnector):
    SERVICE: ClassVar[str] = "xai"
    NAME: ClassVar[str] = "xAI (Grok)"
    DESCRIPTION: ClassVar[str] = "Grok: web search and search over X."
    GROUP: ClassVar[str] = GROUP_MODELS
    BASE_URL: ClassVar[str] = "https://api.x.ai"
    MANAGEMENT_URL: ClassVar[str] = "https://management-api.x.ai"
    TIMEOUT: ClassVar[float] = 300.0  # agentic search and multi-agent take long
    FIELDS: ClassVar[tuple[Field, ...]] = (
        StrField(
            key="api_key",
            label="API key",
            description="Get one: [console.x.ai](https://console.x.ai)",
            secret=True,
        ),
        StrField(
            key="management_api_key",
            label="Management key",
            description="For the balance. Create one: [console.x.ai](https://console.x.ai) → Settings → Management Keys",
            secret=True,
        ),
    )
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)

    # ── inference (api.x.ai) ─────────────────────────────────────────────

    async def responses(self, params: XaiResponsesParams) -> dict[str, Any]:
        """Inference with agentic search (``POST /v1/responses``). The raw answer (checked live):
        ``output[]`` is a heterogeneous list (`reasoning` / `web_search_call` / the final
        `message`); the answer's text is in ``output[-1].content[].text`` (type `output_text`), the
        citations next to it in ``.annotations[]`` (`{type:"url_citation", url, start_index,
        end_index, title}`). All the URLs visited are in ``web_search_call.action.sources[]``. There
        are NO top-level ``citations`` / ``output_text`` in REST (those are SDK conveniences).
        ``usage`` carries ``num_server_side_tools_used``, ``server_side_tool_usage_details``
        (web_search_calls/…), ``cost_in_usd_ticks``."""
        return await self._post("/v1/responses", params.to_payload())

    async def get_response(self, response_id: str) -> dict[str, Any]:
        """Fetch a stored answer (``GET /v1/responses/{id}``; kept for 30 days)."""
        return await self._request("GET", f"/v1/responses/{response_id}")

    async def delete_response(self, response_id: str) -> dict[str, Any]:
        return await self._request("DELETE", f"/v1/responses/{response_id}")

    async def tokenize(self, params: XaiTokenizeParams) -> dict[str, Any]:
        """Tokenize a text with a model (``POST /v1/tokenize-text``) → ``token_ids[]``."""
        return await self._post("/v1/tokenize-text", params.to_payload())

    async def models(self) -> dict[str, Any]:
        """The key's model catalogue with prices (``GET /v1/models``)."""
        return await self._request("GET", "/v1/models")

    async def language_models(self) -> dict[str, Any]:
        """Language models with full info — modalities/aliases (``GET /v1/language-models``)."""
        return await self._request("GET", "/v1/language-models")

    async def model(self, model_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/v1/models/{model_id}")

    async def api_key_info(self) -> dict[str, Any]:
        """Info on the API key: status/rights/blocks + ``team_id`` (``GET /v1/api-key``). The
        billing methods need ``team_id`` — it is derivable, so it is not stored as a field."""
        return await self._request("GET", "/v1/api-key")

    # ── billing (management-api.x.ai, a separate key) ────────────────────

    async def prepaid_balance(self, team_id: str) -> dict[str, Any]:
        """The team's prepaid remainder (``GET /v1/billing/teams/{team_id}/prepaid/balance``):
        ``total`` (the balance, USD cents) + ``changes[]`` (the history of top-ups/charges)."""
        return await self._management("GET", f"/v1/billing/teams/{team_id}/prepaid/balance")

    async def spending_limits(self, team_id: str) -> dict[str, Any]:
        """Postpaid limits (``GET /v1/billing/teams/{team_id}/postpaid/spending-limits``):
        ``effectiveHardSl`` / ``softSl`` / ``effectiveSl`` (USD cents)."""
        return await self._management(
            "GET", f"/v1/billing/teams/{team_id}/postpaid/spending-limits"
        )

    async def invoice_preview(self, team_id: str) -> dict[str, Any]:
        """A preview of the invoice for the current period (``GET .../postpaid/invoice/preview``):
        ``coreInvoice`` + ``billingCycle`` + ``effectiveSpendingLimit`` (USD cents)."""
        return await self._management(
            "GET", f"/v1/billing/teams/{team_id}/postpaid/invoice/preview"
        )

    async def _management(self, method: str, endpoint: str) -> dict[str, Any]:
        """A request to the vendor's second surface: another host, another key, the same Bearer
        scheme."""
        key = self.access.require("management_api_key")
        return await self._request(
            method,
            endpoint,
            base_url=self.MANAGEMENT_URL,
            headers={"Authorization": f"Bearer {key}"},
        )

    async def balance(self) -> ConnectorBalance:
        """The balance lives on the billing surface and needs its own key. Its absence is a
        legitimate partial setup (inference works), so it is a message in the DTO, not a failure of
        the service."""
        if not self.access.get("management_api_key"):
            return ConnectorBalance(
                service=self.SERVICE,
                name=self.NAME,
                error="Balance unknown: the management key is required",
                error_code=BALANCE_MANAGEMENT_KEY_MISSING,
            )
        return await super().balance()

    async def check(self) -> ConnectorCheck:
        """With the management key the balance probe checks both keys (it reads ``team_id`` with the
        inference key first). Without it the balance is unknown and says nothing about the access, so
        the inference key is probed on its own surface — the key's info, the cheapest call there."""
        if self.access.get("management_api_key"):
            return await super().check()
        started = time.monotonic()
        try:
            await self.api_key_info()
        except Exception as exc:  # noqa: BLE001 — a check returns a diagnosis, it does not fail
            return ConnectorCheck(ok=False, **failure_fields(exc))
        return ConnectorCheck(ok=True, latency_ms=int((time.monotonic() - started) * 1000))

    async def _fetch_balance(self) -> dict[str, Any]:
        """team_id — from the inference surface (`api_key_info`), then the prepaid balance."""
        team_id = (await self.api_key_info()).get("team_id")
        if not team_id:
            raise RuntimeError("xAI: team_id is unavailable (no access to the inference api-key)")
        return await self.prepaid_balance(team_id)

    def _parse_balance(self, raw: dict[str, Any]) -> ConnectorBalance:
        """xAI's prepaid remainder in USD. ⚠ The sign is inverted: ``total.val`` is negative when
        there is credit (top-ups <0, charges >0) → **remainder = −total.val**, from cents to USD."""
        val = (raw.get("total") or {}).get("val")
        amount = -float(val) / _CENTS_PER_USD if val is not None else None
        metrics = [BalanceMetric.money("Balance", amount, code="balance")] if amount is not None else []
        return ConnectorBalance(service=self.SERVICE, name=self.NAME, metrics=metrics)


__all__ = ["XaiConnector"]
