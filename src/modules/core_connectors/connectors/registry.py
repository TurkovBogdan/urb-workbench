"""The dynamic connector registry: what exists in this installation at all.

The registry holds **classes**, not instances: an instance is always bound to an access record and
is born in the facade. Any module may register — from its ``configure()``, its ``on_startup()`` or
later at runtime; the next request sees the set without a restart. This very requirement took the
credentials out of the static settings schema into the records table (schemas are registered
before any ``configure()``).

The rules the registry keeps:
- ``owner`` — the name of the registering module; it goes into the passport and explains where the
  connector came from;
- re-registering the same code with **another** class or by **another** module is an error, not a
  silent replacement: otherwise a foreign module would quietly take over another's keys;
- repeating the same pair (class, owner) is a no-op: the application build repeats in tests and on
  hot reload, and that is no takeover attempt;
- only the owner may unregister;
- access records survive unregistering: the rows stay, the connector just becomes unknown to the
  registry.

The only rule of order: during the build the registry must not be **read** — only filled. Until all
the ``configure()`` calls have run, the set is incomplete, so the lists for the form and for a
consumer's settings are built lazily, at the moment of the request.
"""

from __future__ import annotations

from src.modules.core_connectors.connectors.base import Connector
from src.modules.core_connectors.connectors.passport import (
    ConnectorPassport,
    field_descriptors,
)
from src.modules.core_connectors.errors import UnknownConnector


class ConnectorsRegistry:
    def __init__(self) -> None:
        self._connectors: dict[str, type[Connector]] = {}
        self._owners: dict[str, str] = {}

    def register(self, connector: type[Connector], *, owner: str) -> None:
        service = connector.SERVICE
        registered = self._connectors.get(service)
        if registered is connector and self._owners[service] == owner:
            return
        if registered is not None:
            raise ValueError(
                f"The connector {service!r} is already registered by the module {self._owners[service]!r}"
            )
        self._connectors[service] = connector
        self._owners[service] = owner

    def unregister(self, service: str, *, owner: str) -> None:
        if self._owners.get(service) != owner:
            raise ValueError(f"The connector {service!r} is not registered by the module {owner!r}")
        del self._connectors[service]
        del self._owners[service]

    def get(self, service: str) -> type[Connector]:
        try:
            return self._connectors[service]
        except KeyError:
            raise UnknownConnector(service)

    def has(self, service: str) -> bool:
        return service in self._connectors

    def owner(self, service: str) -> str:
        self.get(service)
        return self._owners[service]

    def all(self) -> list[type[Connector]]:
        return [self._connectors[service] for service in sorted(self._connectors)]

    def services(self) -> list[str]:
        return sorted(self._connectors)

    def passport(self, service: str, *, is_set: frozenset[str] | None = None) -> ConnectorPassport:
        connector = self.get(service)
        return ConnectorPassport(
            service=connector.SERVICE,
            name=connector.NAME,
            description=connector.DESCRIPTION,
            group=connector.GROUP,
            owner=self._owners[service],
            has_balance=connector.HAS_BALANCE,
            fields=field_descriptors(connector.FIELDS, is_set=is_set),
        )

    def passports(self) -> list[ConnectorPassport]:
        return [self.passport(service) for service in self.services()]


connectors_registry = ConnectorsRegistry()


__all__ = ["ConnectorsRegistry", "connectors_registry"]
