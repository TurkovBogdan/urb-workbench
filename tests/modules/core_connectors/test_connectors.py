"""core_connectors: the connectors' balance mapping + the access check (``check``).

The mapping is pure functions over the real shapes of the answers (checked live, see the
connectors' docstrings). The network is not touched: ``_parse_balance`` is called directly, and a
connector is raised on empty access values — parsing an answer needs no key. The local scraper's
requests are checked on ``httpx.MockTransport``: what matters is the path and the body it accepts.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar

import httpx
import pytest
from pydantic import ValidationError

from src.core.settings import Field, StrField
from src.modules.core_connectors.access.store import AccessValues
from src.modules.core_connectors.connectors import (
    BUILTIN_CONNECTORS,
    FirecrawlConnector,
    OpenRouterConnector,
    SimpleWebScraperConnector,
    TavilyConnector,
    XaiConnector,
)
from src.modules.core_connectors.connectors.base import Connector, failure_code, failure_text
from src.modules.core_connectors.connectors.groups import group, groups
from src.modules.core_connectors.connectors.passport import BalanceMetric, ConnectorBalance
from src.modules.core_connectors.connectors.simple_web_scraper import (
    SimpleWebScraperScrapBatchParams,
)


def _values(service: str, **values: str) -> AccessValues:
    return AccessValues(access_id=1, service=service, values=values)


def _connector(cls, **values: str):
    return cls(_values(cls.SERVICE, **values))


@pytest.mark.pure
def test_tavily_balance_maps_credits_metric():
    bal = _connector(TavilyConnector)._parse_balance(
        {"account": {"plan_usage": 17, "plan_limit": 1000}}
    )
    assert (bal.service, bal.name) == ("tavily", "Tavily")
    assert len(bal.metrics) == 1
    m = bal.metrics[0]
    assert (m.label, m.code, m.unit) == ("Credits", "credits", "credits")
    assert (m.used, m.total, m.used_percent) == (17, 1000, 1.7)  # 17 / 1000
    assert m.amount is None  # Tavily is not in money


@pytest.mark.pure
def test_firecrawl_balance_maps_credits_metric():
    bal = _connector(FirecrawlConnector)._parse_balance(
        {"data": {"remainingCredits": 898, "planCredits": 1000}}
    )
    m = bal.metrics[0]
    assert m.code == "credits"
    assert (m.used, m.total, m.used_percent) == (102, 1000, 10.2)  # planCredits - remaining
    assert m.amount is None


@pytest.mark.pure
def test_xai_balance_negates_total_to_usd_metric():
    # total.val is negative when there is credit → the remainder = -total.val (from cents)
    bal = _connector(XaiConnector)._parse_balance({"total": {"val": "-602"}})
    assert bal.service == "xai"
    m = bal.metrics[0]
    assert (m.label, m.code, m.currency) == ("Balance", "balance", "USD")
    assert m.amount == pytest.approx(6.02)
    assert m.used is None and m.total is None


@pytest.mark.pure
async def test_xai_without_management_key_explains_instead_of_failing():
    # Inference works without the management key — a partial setup is not a failure of the service
    bal = await _connector(XaiConnector, api_key="k").balance()
    assert bal.metrics == []
    assert "management" in bal.error
    assert bal.error_code == "core_connectors.balance.management_key_missing"


@pytest.mark.pure
async def test_xai_without_management_key_checks_its_inference_key(monkeypatch):
    # The balance is unknown without the management key; the check asks the inference surface
    seen = _fake_network(monkeypatch, lambda _request: httpx.Response(200, json={"team_id": "t"}))

    check = await _connector(XaiConnector, api_key="xai-key").check()

    assert check.ok is True and check.latency_ms is not None
    (request,) = seen
    assert str(request.url) == "https://api.x.ai/v1/api-key"
    assert request.headers["Authorization"] == "Bearer xai-key"


@pytest.mark.pure
async def test_xai_check_reports_a_refused_inference_key(monkeypatch):
    _fake_network(monkeypatch, lambda request: httpx.Response(401, request=request))

    check = await _connector(XaiConnector, api_key="bad").check()

    assert check.ok is False
    assert check.error_code == "core_connectors.service.http_error"
    assert check.error_params == {"status": 401, "host": "api.x.ai"}


@pytest.mark.pure
def test_openrouter_balance_two_metrics():
    raw = {
        "key": {"data": {"usage": 5.16, "limit": 10}},
        "credits": {"data": {"total_credits": 5, "total_usage": 5.16}},
    }
    bal = _connector(OpenRouterConnector)._parse_balance(raw)
    assert bal.service == "openrouter"
    assert [(m.label, m.code) for m in bal.metrics] == [
        ("Key limit", "key_limit"),
        ("Balance", "balance"),
    ]
    limit, balance = bal.metrics
    assert (limit.used, limit.total, limit.unit, limit.used_percent) == (5.16, 10, "USD", 51.6)
    assert balance.amount == pytest.approx(-0.16)  # total_credits - total_usage, may be negative


@pytest.mark.pure
def test_openrouter_balance_limit_only_when_no_credits():
    # /credits is unavailable (best-effort) → only the key's limit metric stays
    bal = _connector(OpenRouterConnector)._parse_balance(
        {"key": {"data": {"usage": 1, "limit": 10}}, "credits": None}
    )
    assert [m.code for m in bal.metrics] == ["key_limit"]


@pytest.mark.pure
def test_balance_missing_fields_yield_no_metrics():
    assert _connector(TavilyConnector)._parse_balance({}).metrics == []
    assert _connector(FirecrawlConnector)._parse_balance({}).metrics == []
    assert _connector(XaiConnector)._parse_balance({}).metrics == []
    assert _connector(OpenRouterConnector)._parse_balance({}).metrics == []


@pytest.mark.pure
def test_a_metric_without_a_code_stays_valid():
    # A connector of another module may not know about codes: the interface shows its label
    metric = BalanceMetric.money("Balance", 1.0)

    assert (metric.label, metric.code) == ("Balance", "")


class _StubConnector(Connector):
    SERVICE: ClassVar[str] = "stub"
    NAME: ClassVar[str] = "Stub"
    FIELDS: ClassVar[tuple[Field, ...]] = (StrField(key="api_key", label="k", secret=True),)

    def __init__(self, access: AccessValues, *, fail: bool = False, error: str | None = None) -> None:
        super().__init__(access)
        self._fail = fail
        self._error = error

    async def balance(self) -> ConnectorBalance:
        if self._fail:
            raise RuntimeError("boom")
        return ConnectorBalance(
            service=self.SERVICE,
            name=self.NAME,
            metrics=[BalanceMetric.money("Balance", 1.0, code="balance")],
            error=self._error,
        )


class _NoBalanceConnector(Connector):
    SERVICE: ClassVar[str] = "nobal"
    NAME: ClassVar[str] = "NoBal"
    HAS_BALANCE: ClassVar[bool] = False


@pytest.mark.pure
async def test_connector_without_balance_raises():
    with pytest.raises(NotImplementedError):
        await _NoBalanceConnector(_values("nobal")).balance()


@pytest.mark.pure
async def test_connector_without_balance_says_so_instead_of_leaking_notimplemented():
    check = await _NoBalanceConnector(_values("nobal")).check()

    assert check.ok is False
    assert "NotImplementedError" not in check.error  # the card gets an answer, not an exception name
    assert "no check implemented" in check.error
    assert (check.error_code, check.error_params) == (
        "core_connectors.check.unsupported",
        {"name": "NoBal"},
    )


@pytest.mark.pure
async def test_the_daemon_answers_no_limits_without_the_network(monkeypatch):
    # «No limits» is the daemon's own answer, not «unavailable». It says nothing about the daemon
    # being alive, so the check stays a probe of its own
    seen = _fake_network(monkeypatch, lambda _request: httpx.Response(500))

    balance = await _scraper().balance()

    assert balance.unlimited is True
    assert (balance.metrics, balance.error, balance.error_code) == ([], None, "")
    assert seen == []
    assert SimpleWebScraperConnector.check is not Connector.check


_SCRAPER = "http://scraper.test:19020"


def _scraper(**values: str) -> SimpleWebScraperConnector:
    return _connector(SimpleWebScraperConnector, base_url=_SCRAPER, **values)


def _fake_network(monkeypatch, answer) -> list[httpx.Request]:
    """Every ``httpx.AsyncClient`` answers with the function ``answer``; requests pile up in a list."""
    seen: list[httpx.Request] = []
    real_client = httpx.AsyncClient

    def _record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    def _client(**kwargs: Any) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(_record), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _client)
    return seen


@pytest.mark.pure
async def test_simple_web_scraper_posts_a_batch_to_the_current_route(monkeypatch):
    # The scraper removed the old path /api/1.0/scrap-batch on 2026-11-20 — a batch there gets a 404
    native = {"results": [{"url": "https://a.com", "outcome": "ok"}], "elapsed_ms": 9}
    seen = _fake_network(monkeypatch, lambda _request: httpx.Response(200, json=native))

    answer = await _scraper(api_key="t0ken").scrap_batch(
        SimpleWebScraperScrapBatchParams(urls=["https://a.com"], use_scroll=True, timeout=8)
    )

    assert answer == native
    (request,) = seen
    assert (request.method, str(request.url)) == ("POST", f"{_SCRAPER}/api/1.0/scrap/batch")
    assert json.loads(request.content) == {"urls": ["https://a.com"], "use_scroll": True, "timeout": 8}
    assert request.headers["Authorization"] == "Bearer t0ken"


@pytest.mark.pure
def test_simple_web_scraper_params_leave_the_defaults_to_the_daemon():
    payload = SimpleWebScraperScrapBatchParams(urls=["https://a.com"]).to_payload()

    assert payload == {"urls": ["https://a.com"]}
    with pytest.raises(ValidationError):
        SimpleWebScraperScrapBatchParams(urls=["https://a.com"], timeout=2.5)  # whole seconds only


# The daemon's wait for its worker per call — DAEMON_REQUEST_TIMEOUT_SECONDS by default (its
# ``docs/configuration.md``). When the wait runs out, the daemon retries the call once.
_DAEMON_REQUEST_TIMEOUT = 180.0


@pytest.mark.pure
async def test_simple_web_scraper_waits_out_both_tries_of_the_daemon(monkeypatch):
    # The daemon answers a batch whose worker hung after two waits — the result of its retry or a
    # 500. A client that gave up at one wait cut the batch exactly when the retry began
    timeouts: list[Any] = []
    real_client = httpx.AsyncClient

    def _client(**kwargs: Any) -> httpx.AsyncClient:
        timeouts.append(kwargs.get("timeout"))
        empty_batch = httpx.Response(200, json={"results": []})
        return real_client(transport=httpx.MockTransport(lambda _request: empty_batch), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _client)

    await _scraper().scrap_batch(SimpleWebScraperScrapBatchParams(urls=["https://a.com"]))

    assert timeouts == [SimpleWebScraperConnector.TIMEOUT]
    assert SimpleWebScraperConnector.TIMEOUT > 2 * _DAEMON_REQUEST_TIMEOUT


@pytest.mark.pure
async def test_simple_web_scraper_check_probes_the_health_route(monkeypatch):
    seen = _fake_network(monkeypatch, lambda _request: httpx.Response(200, json={"ok": True}))

    check = await _scraper().check()

    assert check.ok is True and check.latency_ms is not None
    assert [str(request.url) for request in seen] == [f"{_SCRAPER}/health"]


@pytest.mark.pure
async def test_simple_web_scraper_check_fails_on_a_port_without_health(monkeypatch):
    # The probe used to take any answer on the port for a sign of life, a 404 included
    _fake_network(monkeypatch, lambda _request: httpx.Response(404))

    check = await _scraper().check()

    assert check.ok is False and "404" in check.error
    assert check.error_code == "core_connectors.service.http_error"
    assert check.error_params == {"status": 404, "host": "scraper.test"}


@pytest.mark.pure
async def test_simple_web_scraper_check_reports_a_stopped_daemon(monkeypatch):
    def _refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    _fake_network(monkeypatch, _refuse)

    check = await _scraper().check()

    # The transport's own message stays in the text: for a local daemon it says the most
    assert check.ok is False and check.error == "ConnectError: Connection refused"
    assert (check.error_code, check.error_params) == (
        "core_connectors.service.unreachable",
        {"error": "ConnectError"},
    )


@pytest.mark.pure
async def test_check_defaults_to_a_balance_probe():
    check = await _StubConnector(_values("stub")).check()
    assert check.ok is True and check.error is None
    assert check.latency_ms is not None


@pytest.mark.pure
async def test_check_reports_a_failing_call_as_a_diagnosis():
    check = await _StubConnector(_values("stub"), fail=True).check()
    assert check.ok is False
    assert "boom" in check.error  # a check returns a diagnosis, it does not raise


@pytest.mark.pure
def test_http_failure_is_shortened_to_a_code_and_a_host():
    request = httpx.Request("GET", "https://management-api.x.ai/v1/billing")
    exc = httpx.HTTPStatusError("…", request=request, response=httpx.Response(403, request=request))

    # The card gets the code and the host, not the multi-line MDN link from httpx's text
    assert failure_text(exc) == "HTTP 403 from management-api.x.ai"
    assert failure_code(exc) == (
        "core_connectors.service.http_error",
        {"status": 403, "host": "management-api.x.ai"},
    )


@pytest.mark.pure
def test_a_failure_nobody_foresaw_has_no_code_and_keeps_its_text():
    exc = ValueError("odd")

    assert failure_code(exc) == ("", {})
    assert failure_text(exc) == "ValueError: odd"


@pytest.mark.pure
async def test_check_fails_when_balance_carries_an_error():
    check = await _StubConnector(_values("stub"), error="no management key").check()
    assert check.ok is False and check.error == "no management key"


@pytest.mark.pure
def test_access_values_mask_secrets_in_repr():
    values = AccessValues(
        access_id=7,
        service="stub",
        values={"api_key": "super-secret", "base_url": "http://x"},
        secret_keys=frozenset({"api_key"}),
    )
    printed = repr(values)
    assert "super-secret" not in printed  # the secret does not leak through a debug print
    assert "***" in printed and "http://x" in printed


@pytest.mark.pure
def test_secret_keys_come_from_the_passport():
    assert XaiConnector.secret_keys() == {"api_key", "management_api_key"}
    assert TavilyConnector.secret_keys() == {"api_key"}


@pytest.mark.pure
def test_passport_fields_carry_the_partial_configuration_rule():
    # xAI's management key is optional: inference works without it, only the balance is unavailable
    assert XaiConnector.REQUIRED == ("api_key",)
    assert {f.key for f in XaiConnector.FIELDS} == {"api_key", "management_api_key"}


@pytest.mark.pure
def test_builtin_connectors_stand_in_a_group_of_the_reference():
    # A typo in a built-in connector's group code would silently move its card into «Other»
    known = {group.code for group in groups()}
    misplaced = {c.SERVICE: c.GROUP for c in BUILTIN_CONNECTORS if c.GROUP not in known}

    assert misplaced == {}


@pytest.mark.pure
def test_group_reference_is_ordered_and_addressable_by_code():
    assert [g.code for g in groups()] == ["search", "scraping", "models"]
    assert group("scraping").name == "Fetching page content"
    assert group("no such") is None
