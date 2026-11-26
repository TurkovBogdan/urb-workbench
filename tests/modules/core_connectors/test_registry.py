"""core_connectors: the dynamic registry — a foreign module's registration and its rules.

The requirement the registry is dynamic for at all: a foreign module may register its connector
after the application is built, and it is visible in the list at once — no restart, no migration.
Taking over another module's code must be impossible meanwhile.
"""

from __future__ import annotations

from typing import ClassVar

import pytest

from src.core.settings import Field, StrField
from src.modules.core_connectors import service
from src.modules.core_connectors.connectors import BUILTIN_CONNECTORS
from src.modules.core_connectors.connectors.base import Connector
from src.modules.core_connectors.connectors.registry import (
    ConnectorsRegistry,
    connectors_registry,
)
from src.modules.core_connectors.errors import UnknownConnector


class _ForeignConnector(Connector):
    SERVICE: ClassVar[str] = "foreign"
    NAME: ClassVar[str] = "Foreign service"
    DESCRIPTION: ClassVar[str] = "Registered by another module."
    FIELDS: ClassVar[tuple[Field, ...]] = (
        StrField(key="api_key", label="Key", secret=True),
        StrField(key="region", label="Region"),
    )
    REQUIRED: ClassVar[tuple[str, ...]] = ("api_key",)


class _ImpostorConnector(Connector):
    SERVICE: ClassVar[str] = "foreign"
    NAME: ClassVar[str] = "Impostor"


class _NoBalanceConnector(Connector):
    SERVICE: ClassVar[str] = "no_balance"
    NAME: ClassVar[str] = "No balance"
    HAS_BALANCE: ClassVar[bool] = False


@pytest.fixture
def registry() -> ConnectorsRegistry:
    return ConnectorsRegistry()


@pytest.mark.pure
def test_registration_is_visible_immediately(registry):
    registry.register(_ForeignConnector, owner="other_module")

    assert registry.services() == ["foreign"]
    assert registry.get("foreign") is _ForeignConnector
    assert registry.owner("foreign") == "other_module"


@pytest.mark.pure
def test_passport_describes_the_fields_without_values(registry):
    registry.register(_ForeignConnector, owner="other_module")

    passport = registry.passport("foreign")

    assert (passport.name, passport.owner) == ("Foreign service", "other_module")
    assert passport.group == ""  # a connector may declare no group — that is «Other»
    assert [f["key"] for f in passport.fields] == ["api_key", "region"]
    assert passport.fields[0]["secret"] is True
    assert "is_set" not in passport.fields[0]  # filledness belongs to a record, not to the passport


@pytest.mark.pure
def test_taking_over_a_registered_code_is_refused(registry):
    registry.register(_ForeignConnector, owner="other_module")

    with pytest.raises(ValueError):
        registry.register(_ImpostorConnector, owner="attacker_module")


@pytest.mark.pure
def test_repeated_identical_registration_is_a_no_op(registry):
    registry.register(_ForeignConnector, owner="other_module")
    registry.register(_ForeignConnector, owner="other_module")  # the application is rebuilt

    assert registry.services() == ["foreign"]


@pytest.mark.pure
def test_only_the_owner_may_unregister(registry):
    registry.register(_ForeignConnector, owner="other_module")

    with pytest.raises(ValueError):
        registry.unregister("foreign", owner="attacker_module")

    registry.unregister("foreign", owner="other_module")
    assert registry.services() == []


@pytest.mark.pure
def test_unknown_connector_is_a_typed_error(registry):
    with pytest.raises(UnknownConnector) as caught:
        registry.get("nope")

    # The refusal names the code it could not find: the interface puts it into the message
    assert caught.value.service == "nope"
    assert caught.value.code == "core_connectors.connector.unknown"


@pytest.mark.pure
def test_builtins_are_registered_by_the_module_itself():
    # The registry is complete outside a running application too: the built-ins come with the
    # package import
    assert set(connectors_registry.services()) >= {c.SERVICE for c in BUILTIN_CONNECTORS}
    assert connectors_registry.owner("tavily") == "core_connectors"


@pytest.mark.pure
def test_every_builtin_connector_is_registered():
    # The invariant: a connector of the tree is either in the registry or does not exist at all —
    # membership in the registry no longer decides «reports a balance»
    for connector in BUILTIN_CONNECTORS:
        assert connectors_registry.get(connector.SERVICE) is connector


@pytest.mark.pure
def test_builtin_passports_declare_only_string_fields():
    # A record's values travel over HTTP as dict[str, str] and lie in the column the same way: a
    # field of another type would need parsing through field.parse() on the way in and out. While
    # there is no such field, this test is the reminder that its arrival is worth that work
    for connector in BUILTIN_CONNECTORS:
        kinds = {field.kind for field in connector.FIELDS}
        assert kinds <= {"str"}, f"{connector.SERVICE}: non-string fields {kinds}"


@pytest.mark.pure
def test_required_fields_belong_to_the_passport():
    # A typo in REQUIRED would leave a record «not configured» forever, for no explainable reason
    for connector in BUILTIN_CONNECTORS:
        keys = {field.key for field in connector.FIELDS}
        assert set(connector.REQUIRED) <= keys, connector.SERVICE


@pytest.mark.pure
def test_a_connector_without_balance_still_belongs_to_the_registry(registry):
    # No built-in connector lacks a balance any more — the scraper answers «no limits» — but another
    # module's connector may
    registry.register(_NoBalanceConnector, owner="other_module")

    assert registry.get("no_balance").HAS_BALANCE is False
    assert _NoBalanceConnector in registry.all()


@pytest.mark.db
async def test_record_survives_unregistration_of_its_connector(db):
    connectors_registry.register(_ForeignConnector, owner="other_module")
    try:
        row = await service.create_access(connector="foreign", values={"api_key": "sk-1"})
    finally:
        connectors_registry.unregister("foreign", owner="other_module")

    rows = await service.access_rows()

    assert [r.id for r in rows] == [row.id]  # the row is in place, the values are not lost
    assert rows[0].connector_name == ""  # the connector is unknown — that is how it is shown
    assert rows[0].status.status != "ok"


@pytest.mark.db
async def test_a_connector_registered_later_is_configurable_at_once(db):
    connectors_registry.register(_ForeignConnector, owner="other_module")
    try:
        assert "foreign" in [p.service for p in service.passports()]
        row = await service.create_access(
            connector="foreign", values={"api_key": "sk-1", "region": "eu"}
        )
        assert row.status.status == "ok"
    finally:
        connectors_registry.unregister("foreign", owner="other_module")
