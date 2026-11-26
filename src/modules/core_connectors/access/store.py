"""Reading the values of an access record: the only path from a row to a working token.

One service stands between the table and everything else — ``AccessStore``. It reads a row (by
its id or by the «default for the connector» mark), unseals the values, keeps a cache per record
and computes the status **without a single network call**. The caller knows nothing about the
ciphertext at all.

A refusal is typed and distinguishable: no record or empty required fields —
``AccessNotConfigured``, a switched-off record — ``ConnectorDisabled``, a value that does not
unseal — ``AccessUndecryptable``. The point of the split is practical: a user who forgot to paste
a token must see «not configured», not a refusal of the external service.

The store returns not a dictionary but ``AccessValues`` — a wrapper with a masking ``__repr__``.
This is not cosmetics: a debug print or an exception traceback is exactly how a secret leaks past
all the encryption — the value is already decrypted and sits in memory, and a stray debug line
prints it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.modules.core_connectors.access import crud, crypto
from src.modules.core_connectors.access.model import (
    ACCESS_STATUS_DISABLED,
    ACCESS_STATUS_OK,
    ACCESS_STATUS_UNCONFIGURED,
    ACCESS_STATUS_UNDECRYPTABLE,
    AccessStatus,
    CoreConnectorsAccess,
)
from src.modules.core_connectors.connectors.registry import connectors_registry
from src.modules.core_connectors.errors import (
    AccessNotConfigured,
    AccessUndecryptable,
    ConnectorDisabled,
)


@dataclass(frozen=True)
class AccessValues:
    """The unsealed values of one record. Secrets print outward only as ``***``."""

    access_id: int
    service: str
    values: dict[str, str] = field(default_factory=dict)
    secret_keys: frozenset[str] = frozenset()

    def get(self, key: str) -> str | None:
        return self.values.get(key) or None

    def require(self, key: str) -> str:
        value = self.get(key)
        if value is None:
            raise AccessNotConfigured(f"{self.service}: the field {key!r} is not filled in")
        return value

    def __repr__(self) -> str:
        shown = {
            key: ("***" if key in self.secret_keys else value)
            for key, value in self.values.items()
        }
        return f"AccessValues(service={self.service!r}, id={self.access_id}, values={shown})"


class AccessStore:
    """Reading the values and the status of a record, with a cache per record."""

    def __init__(self) -> None:
        self._cache: dict[int, AccessValues] = {}

    async def values(self, access_id: int) -> AccessValues:
        """The record's unsealed values. A switched-off record and unfilled required fields are a
        typed refusal, not empty values."""
        cached = self._cache.get(access_id)
        if cached is not None:
            return cached
        row = await crud.access_get(access_id)
        if row is None:
            raise AccessNotConfigured(f"No access record {access_id}")
        values = self._unseal(row)
        self._cache[access_id] = values
        return values

    async def default_values(self, service: str) -> AccessValues:
        """The values of the connector's default record."""
        row = await crud.access_default_for(service)
        if row is None:
            raise AccessNotConfigured(f"{service}: no access record")
        return await self.values(row.id)

    async def status(self, access_id: int) -> AccessStatus:
        """The record's diagnosis without the network: off → not configured → not decryptable →
        ready."""
        row = await crud.access_get(access_id)
        if row is None:
            return AccessStatus(status=ACCESS_STATUS_UNCONFIGURED, detail="No such connection")
        return self.row_status(row)

    def row_status(self, row: CoreConnectorsAccess) -> AccessStatus:
        """The same diagnosis from a row already read — a list needs no second trip to the
        database."""
        if not row.enabled:
            return AccessStatus(status=ACCESS_STATUS_DISABLED, detail="The connection is switched off")
        try:
            values = self._unseal(row)
        except AccessUndecryptable as exc:
            return AccessStatus(status=ACCESS_STATUS_UNDECRYPTABLE, detail=str(exc))
        except Exception as exc:  # noqa: BLE001 — the connector was taken off, and the like
            return AccessStatus(status=ACCESS_STATUS_UNCONFIGURED, detail=str(exc))
        missing = self._missing_required(row.connector, values)
        if missing:
            return AccessStatus(
                status=ACCESS_STATUS_UNCONFIGURED,
                detail=f"Not filled in: {', '.join(missing)}",
            )
        return AccessStatus(status=ACCESS_STATUS_OK)

    def invalidate(self, access_id: int) -> None:
        """Drop the record's cache — called after any write to it."""
        self._cache.pop(access_id, None)

    def clear(self) -> None:
        self._cache.clear()

    def _unseal(self, row: CoreConnectorsAccess) -> AccessValues:
        connector_cls = connectors_registry.get(row.connector)
        secret_keys = connector_cls.secret_keys()
        stored: dict[str, Any] = dict(row.values or {})
        data_key = (
            crypto.unwrap_data_key(row.data_key, row.key_version or "")
            if row.data_key
            else None
        )
        values: dict[str, str] = {}
        for key, value in stored.items():
            if key in secret_keys and crypto.is_encrypted(str(value)):
                if data_key is None:
                    raise AccessUndecryptable(
                        f"{row.connector}: the value {key!r} is encrypted, but the record has no key"
                    )
                values[key] = crypto.decrypt_value(
                    str(value), data_key=data_key, access_id=row.id, field_key=key
                )
            else:
                values[key] = str(value)
        return AccessValues(
            access_id=row.id,
            service=row.connector,
            values=values,
            secret_keys=secret_keys,
        )

    @staticmethod
    def _missing_required(service: str, values: AccessValues) -> list[str]:
        connector_cls = connectors_registry.get(service)
        return [key for key in connector_cls.REQUIRED if values.get(key) is None]

    async def ready_values(self, row: CoreConnectorsAccess) -> AccessValues:
        """The values of a record ready to work; otherwise a refusal with the exact reason."""
        if not row.enabled:
            raise ConnectorDisabled(f"{row.connector}: the access record is switched off")
        values = await self.values(row.id)
        missing = self._missing_required(row.connector, values)
        if missing:
            raise AccessNotConfigured(f"{row.connector}: not filled in {', '.join(missing)}")
        return values


access_store = AccessStore()


__all__ = ["AccessValues", "AccessStore", "access_store"]
