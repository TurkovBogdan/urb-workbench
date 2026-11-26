"""The base connector: the fields' passport + balance + check; below it — the HTTP harness.

Little is asked of a connector: declare the passport (``FIELDS`` in the core's field classes,
``REQUIRED`` — without which the access does not count as configured) and be able to report a
balance. The domain work (search, inference, scraping) is added with methods as needed — the
consumer needs it, not the access module.

A connector instance is **bound to an access record**: the values come through the constructor
(``AccessValues``) and are not read from the global settings by field names. Two properties come
for free from that — a typo in a field name is impossible (there is no name, there is the field
itself), and two accounts of one service are two instances of one class.

``HttpConnector`` adds the shared HTTP part (joining the address, authorization, the timeout, one
``_request``): all the built-in connectors go over HTTP. There is no point keeping it in a file of
its own while there is no connector over a socket or a local command.
"""

from __future__ import annotations

import time
from abc import ABC
from typing import TYPE_CHECKING, Any, ClassVar

import httpx

from src.core.settings import Field
from src.modules.core_connectors.connectors.passport import ConnectorBalance, ConnectorCheck
from src.modules.core_connectors.errors import (
    CHECK_UNSUPPORTED,
    SERVICE_HTTP_ERROR,
    SERVICE_UNREACHABLE,
    ConnectorsError,
    UnknownConnector,
)

if TYPE_CHECKING:
    from src.modules.core_connectors.access.store import AccessValues


def failure_text(exc: Exception) -> str:
    """A short reason of a refusal for the service's card.

    A multi-line httpx traceback («For more information check…») is useless in the interface: a
    person needs the response code and the host that refused.
    """
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code} from {exc.request.url.host}"
    if isinstance(exc, httpx.HTTPError):
        return f"Service unavailable: {type(exc).__name__}"
    return f"{type(exc).__name__}: {exc}"


def failure_code(exc: Exception) -> tuple[str, dict[str, str | int]]:
    """The code and params the interface words a failure by; ``("", {})`` — one nobody foresaw."""
    if isinstance(exc, UnknownConnector):
        return exc.code, {"connector": exc.service}
    if isinstance(exc, ConnectorsError):
        return exc.code, {}
    if isinstance(exc, httpx.HTTPStatusError):
        return SERVICE_HTTP_ERROR, {"status": exc.response.status_code, "host": exc.request.url.host}
    if isinstance(exc, httpx.HTTPError):
        return SERVICE_UNREACHABLE, {"error": type(exc).__name__}
    return "", {}


def failure_fields(exc: Exception) -> dict[str, Any]:
    """A failed live call as the diagnosis fields of its DTO (``ConnectorBalance``, ``ConnectorCheck``)."""
    code, params = failure_code(exc)
    return {"error": failure_text(exc), "error_code": code, "error_params": params}


class Connector(ABC):
    """One external service: the passport of its fields + a mandatory balance."""

    SERVICE: ClassVar[str]  # the unique code in the registry
    NAME: ClassVar[str]
    DESCRIPTION: ClassVar[str] = ""
    GROUP: ClassVar[str] = ""  # the reference's group code; empty — «Other» on the page
    FIELDS: ClassVar[tuple[Field, ...]] = ()  # the access passport: secrets and parameters
    REQUIRED: ClassVar[tuple[str, ...]] = ()  # without these fields the access is «not configured»
    HAS_BALANCE: ClassVar[bool] = True  # the minimum asked of a connector

    def __init__(self, access: "AccessValues") -> None:
        self.access = access

    async def balance(self) -> ConnectorBalance:
        """Remainder/limits/spending in one DTO with a list of metrics. The shared part is the gate on
        ``HAS_BALANCE`` and the «request → parse» link; the request itself and the mapping are the
        subclass's (kept apart so the mapping is tested without the network)."""
        if not self.HAS_BALANCE:
            raise NotImplementedError(f"{self.NAME} reports no balance")
        return self._parse_balance(await self._fetch_balance())

    async def _fetch_balance(self) -> dict[str, Any]:
        """The raw answer of the balance endpoint (a subclass with ``HAS_BALANCE``)."""
        raise NotImplementedError

    def _parse_balance(self, raw: dict[str, Any]) -> ConnectorBalance:
        """Mapping the raw answer into ``ConnectorBalance`` (a subclass with ``HAS_BALANCE``)."""
        raise NotImplementedError

    async def check(self) -> ConnectorCheck:
        """A live check of the access. By default — the balance request, the cheapest of those almost
        every connector has; overridden when there is a cheaper one.

        A connector without a balance must provide its own probe: otherwise the card shows
        «NotImplementedError» instead of a diagnosis, and that is no answer to «does the access
        work».
        """
        if not self.HAS_BALANCE:
            return ConnectorCheck(
                ok=False,
                error=f"{self.NAME}: no check implemented (it has no balance)",
                error_code=CHECK_UNSUPPORTED,
                error_params={"name": self.NAME},
            )
        started = time.monotonic()
        try:
            result = await self.balance()
        except Exception as exc:  # noqa: BLE001 — a check must return a diagnosis, not fail
            return ConnectorCheck(ok=False, **failure_fields(exc))
        latency_ms = int((time.monotonic() - started) * 1000)
        if result.error:
            return ConnectorCheck(
                ok=False,
                latency_ms=latency_ms,
                error=result.error,
                error_code=result.error_code,
                error_params=result.error_params,
            )
        return ConnectorCheck(ok=True, latency_ms=latency_ms)

    @classmethod
    def secret_keys(cls) -> frozenset[str]:
        """The keys of the passport's secret fields — the values are encrypted and masked by them."""
        return frozenset(field.key for field in cls.FIELDS if field.is_secret())


class HttpConnector(Connector):
    """A connector over an HTTP API: the address, Bearer authorization, one request."""

    BASE_URL: ClassVar[str]
    TIMEOUT: ClassVar[float] = 60.0
    KEY_FIELD: ClassVar[str] = "api_key"  # the passport field the token is taken from

    @property
    def base_url(self) -> str:
        """The service's address: a class constant for cloud ones, a record field for a local daemon."""
        return self.BASE_URL

    def _auth_headers(self) -> dict[str, str]:
        """The authorization headers. ``Authorization: Bearer`` by default; a subclass overrides it
        for its own scheme (e.g. a header named after the vendor instead of Bearer)."""
        return {"Authorization": f"Bearer {self.access.require(self.KEY_FIELD)}"}

    async def _request(
        self,
        method: str,
        endpoint: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        base_url: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """A request to the service. ``base_url``/``headers`` are overridden for a second surface of
        the same vendor (e.g. xAI billing on another host and with another key)."""
        async with httpx.AsyncClient(timeout=self.TIMEOUT) as client:
            response = await client.request(
                method,
                f"{base_url or self.base_url}{endpoint}",
                json=json,
                params=params,
                headers=headers or self._auth_headers(),
            )
            response.raise_for_status()
            return response.json()

    async def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", endpoint, json=payload)


__all__ = ["Connector", "HttpConnector", "failure_code", "failure_fields", "failure_text"]
