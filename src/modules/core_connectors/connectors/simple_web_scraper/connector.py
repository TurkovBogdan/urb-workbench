"""The simple-web-scraper connector: a thin client to the resident local browser scraper.

The local daemon `simple-web-scraper` (a browser scraper, port 19020) returns a page's main content
as markdown. A method takes a parameter model, POSTs its body to ``/api/1.0/scrap/batch`` and
returns the daemon's NATIVE JSON answer with no domain mapping.

It differs from the cloud connectors in two ways, and both come from the passport. The daemon's
address is **a field of the record**, not a constant: the daemon is local and moves together with
the installation. The token is **optional**: with an empty ``SCRAPER_API_KEY`` the daemon turns
authorization off, so an empty token is a legitimate configuration, not «not configured».

The daemon is self-hosted and counts nothing, so ``balance()`` answers «no limits» outright, without
the network. That answer says nothing about the daemon being alive, so the balance probe the others
live by does not fit here — ``check()`` is a liveness probe of the resident (``GET /health``).
"""

from __future__ import annotations

import time
from typing import Any, ClassVar

import httpx

from src.core.settings import Field, StrField
from src.modules.core_connectors.connectors.base import HttpConnector, failure_code
from src.modules.core_connectors.connectors.groups import GROUP_SCRAPING
from src.modules.core_connectors.connectors.passport import ConnectorBalance, ConnectorCheck
from src.modules.core_connectors.connectors.simple_web_scraper.params import (
    SimpleWebScraperScrapBatchParams,
)

_DEFAULT_URL = "http://127.0.0.1:19020"
_CHECK_TIMEOUT = 5.0
# The daemon waits for its worker up to DAEMON_REQUEST_TIMEOUT_SECONDS (180 s by default) per call
# and, when the wait runs out, retries the call once (its ``docs/api.md``, "Where the time goes"):
# the answer — the result of the retry or a 500 — comes after two waits. The margin lets it arrive.
_DAEMON_REQUEST_TIMEOUT = 180.0
_DAEMON_TRIES = 2
_ANSWER_MARGIN = 10.0


class SimpleWebScraperConnector(HttpConnector):
    SERVICE: ClassVar[str] = "simple_web_scraper"
    NAME: ClassVar[str] = "SimpleWebScraper"
    DESCRIPTION: ClassVar[str] = "A local scraper of pages to markdown."
    GROUP: ClassVar[str] = GROUP_SCRAPING
    BASE_URL: ClassVar[str] = _DEFAULT_URL
    TIMEOUT: ClassVar[float] = _DAEMON_TRIES * _DAEMON_REQUEST_TIMEOUT + _ANSWER_MARGIN
    FIELDS: ClassVar[tuple[Field, ...]] = (
        StrField(
            key="base_url",
            label="Daemon address",
            description="Deploy it: [github.com/TurkovBogdan/simple-web-scraper](https://github.com/TurkovBogdan/simple-web-scraper)",
            default_=_DEFAULT_URL,
        ),
        StrField(
            key="api_key",
            label="Token",
            description="Empty — no authorization",
            secret=True,
        ),
    )

    @property
    def base_url(self) -> str:
        return self.access.get("base_url") or _DEFAULT_URL

    def _auth_headers(self) -> dict[str, str]:
        """Bearer only with a token set; empty = a daemon without authorization (local dev)."""
        key = self.access.get("api_key")
        return {"Authorization": f"Bearer {key}"} if key else {}

    async def balance(self) -> ConnectorBalance:
        return ConnectorBalance(service=self.SERVICE, name=self.NAME, unlimited=True)

    async def check(self) -> ConnectorCheck:
        """Whether the resident answers ``GET /health``. The route is open without a token, so the
        probe confirms the daemon is alive, not that the token is valid: a wrong token surfaces as a
        401 on the first scrape."""
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=_CHECK_TIMEOUT) as client:
                response = await client.get(f"{self.base_url}/health")
                response.raise_for_status()
        except httpx.HTTPError as exc:
            # The daemon is local, and its transport message («Connection refused») says more than
            # the class alone: the full text stays the diagnosis, the code words it for a person.
            code, params = failure_code(exc)
            return ConnectorCheck(
                ok=False, error=f"{type(exc).__name__}: {exc}", error_code=code, error_params=params
            )
        return ConnectorCheck(ok=True, latency_ms=int((time.monotonic() - started) * 1000))

    async def scrap_batch(self, params: SimpleWebScraperScrapBatchParams) -> dict[str, Any]:
        """A batch scrape of urls: the native answer ``{results: [<scrap>], elapsed_ms}``."""
        return await self._post("/api/1.0/scrap/batch", params.to_payload())


__all__ = ["SimpleWebScraperConnector"]
