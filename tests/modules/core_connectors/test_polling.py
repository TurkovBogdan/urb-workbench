"""core_connectors: the state of one record — its live balance under the per-call timeout and the
status the poll gives.

The page asks its cards one by one, so a slow service holds only its own card; here a slow and a
failing connector stay an error **of their own record**, an unknown balance leaves the access «ok»,
and a record that cannot be polled is not dragged into the network.
"""

from __future__ import annotations

import asyncio
from typing import ClassVar

import pytest

from src.core.settings import Field, StrField
from src.modules.core_connectors import service, settings
from src.modules.core_connectors.connectors.base import Connector
from src.modules.core_connectors.connectors.passport import BalanceMetric, ConnectorBalance
from src.modules.core_connectors.connectors.registry import connectors_registry

pytestmark = pytest.mark.db

_FIELDS: tuple[Field, ...] = (StrField(key="api_key", label="Key", secret=True),)
_DEADLINE = "Polling deadline exceeded"


class _FastConnector(Connector):
    SERVICE: ClassVar[str] = "fast_stub"
    NAME: ClassVar[str] = "Fast"
    FIELDS: ClassVar[tuple[Field, ...]] = _FIELDS
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)

    async def balance(self) -> ConnectorBalance:
        return ConnectorBalance(
            service=self.SERVICE,
            name=self.NAME,
            metrics=[BalanceMetric.money("Balance", 7.0, code="balance")],
        )


class _SlowConnector(Connector):
    SERVICE: ClassVar[str] = "slow_stub"
    NAME: ClassVar[str] = "Slow"
    FIELDS: ClassVar[tuple[Field, ...]] = _FIELDS
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)

    async def balance(self) -> ConnectorBalance:
        await asyncio.sleep(30)
        raise AssertionError("must not get here — the call has to hit the budget")


class _BrokenConnector(Connector):
    SERVICE: ClassVar[str] = "broken_stub"
    NAME: ClassVar[str] = "Broken"
    FIELDS: ClassVar[tuple[Field, ...]] = _FIELDS
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)

    async def balance(self) -> ConnectorBalance:
        raise RuntimeError("boom")


class _NoBalanceConnector(Connector):
    SERVICE: ClassVar[str] = "nobal_stub"
    NAME: ClassVar[str] = "No balance"
    HAS_BALANCE: ClassVar[bool] = False
    FIELDS: ClassVar[tuple[Field, ...]] = _FIELDS


@pytest.fixture
def stub_connectors():
    """Register the stubs for the test and be sure to take them off afterwards."""
    stubs = (_FastConnector, _SlowConnector, _BrokenConnector, _NoBalanceConnector)
    for connector in stubs:
        connectors_registry.register(connector, owner="test")
    try:
        yield stubs
    finally:
        for connector in stubs:
            connectors_registry.unregister(connector.SERVICE, owner="test")


async def _seed(*services: str) -> None:
    for name in services:
        await service.create_access(connector=name, values={"api_key": "k"})


async def test_a_failed_balance_marks_its_own_record(db, stub_connectors):
    await _seed("fast_stub", "broken_stub")
    ids = {row.connector: row.id for row in await service.access_rows()}

    fast = await service.access_state(ids["fast_stub"])
    broken = await service.access_state(ids["broken_stub"])

    assert fast.status.status == "ok" and fast.balance.metrics[0].amount == 7.0
    assert broken.status.status == "error" and "boom" in broken.balance.error
    assert broken.balance.error_code == ""  # nobody foresaw it: shown by its text
    assert broken.status.detail == broken.balance.error


async def test_the_state_of_one_record_is_capped_by_the_call_timeout(db, stub_connectors, monkeypatch):
    monkeypatch.setattr(settings, "balance_timeout", lambda: 0.05)
    await _seed("slow_stub")

    view = await service.access_state((await service.access_rows())[0].id)

    assert view.status.status == "error"
    assert (view.balance.error, view.balance.error_code) == (_DEADLINE, "core_connectors.poll.deadline")
    assert view.balance.metrics == []


async def test_an_unknown_balance_leaves_a_working_access_ok(db):
    # xAI with only its inference key works; its balance needs the management key — no network call
    row = await service.create_access(connector="xai", values={"api_key": "xai-key"})

    view = await service.access_state(row.id)

    assert view.status.status == "ok"  # not «Error»: nothing failed
    assert view.balance.error_code == "core_connectors.balance.management_key_missing"
    assert view.balance.metrics == []


async def test_the_state_does_not_poll_what_cannot_be_polled(db, stub_connectors):
    await _seed("nobal_stub")
    await service.create_access(connector="fast_stub", values={})  # not filled in
    ids = {row.connector: row.id for row in await service.access_rows()}

    no_balance = await service.access_state(ids["nobal_stub"])
    unfilled = await service.access_state(ids["fast_stub"])

    assert no_balance.balance is None and no_balance.status.status == "ok"
    assert unfilled.balance is None and unfilled.status.status == "unconfigured"
    assert await service.access_state(10_000) is None


async def test_check_is_capped_by_the_same_timeout(db, stub_connectors, monkeypatch):
    monkeypatch.setattr(settings, "balance_timeout", lambda: 0.05)
    await _seed("slow_stub")

    check = await service.check_access((await service.access_rows())[0].id)

    assert check.ok is False and check.error == _DEADLINE
    assert check.error_code == "core_connectors.poll.deadline"
