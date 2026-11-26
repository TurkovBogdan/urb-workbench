"""The facade of the access module: the only door for the other modules and for the API.

A consumer usually needs not a set of values but a working connector — that is what it comes
here for: ``open_connector(service)`` returns an instance bound to an access record, or a typed
refusal (``UnknownConnector`` / ``AccessNotConfigured`` / ``ConnectorDisabled`` /
``AccessUndecryptable``) from which the consumer builds a clear reason instead of «the service
failed».

An access record is edited from here as well: the facade calls the CRUD and drops the store's
cache, so the next ``open_connector`` sees the new value — that is what «edited at runtime» means.

Live readings (the state of a record with its balance, the check) are polled **on request**, one
record per call, under a timeout per call. The module has no schedules and no history and never
will — that is the job of monitoring, which calls the same ``balance()`` and ``check()``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping
from typing import Any

from src.modules.core_connectors import settings
from src.modules.core_connectors.access import crud, crypto
from src.modules.core_connectors.access.model import (
    ACCESS_STATUS_ERROR,
    ACCESS_STATUS_OK,
    AccessDetail,
    AccessRow,
    AccessStatus,
    AccessView,
    CoreConnectorsAccess,
)
from src.modules.core_connectors.access.store import access_store
from src.modules.core_connectors.connectors.base import Connector, failure_code, failure_fields
from src.modules.core_connectors.connectors.groups import ConnectorGroup, groups
from src.modules.core_connectors.connectors.passport import (
    ConnectorBalance,
    ConnectorCheck,
    ConnectorPassport,
    field_descriptors,
)
from src.modules.core_connectors.connectors.registry import connectors_registry
from src.modules.core_connectors.errors import (
    BALANCE_UNKNOWN_CODES,
    POLL_DEADLINE,
    AccessNotConfigured,
    AccessUndecryptable,
    ConnectorsError,
)

SECRET_UNCHANGED = crud.SECRET_UNCHANGED

_DEADLINE_MESSAGE = "Polling deadline exceeded"


async def open_connector(service: str, *, access: int | None = None) -> Connector:
    """A connector bound to an access record. Without a record named, the service's default one is
    taken.

    A record named explicitly must belong to this same service: otherwise a typo in the id would
    send one vendor's key to another.
    """
    connector_cls = connectors_registry.get(service)
    row = (
        await crud.access_get(access)
        if access is not None
        else await crud.access_default_for(service)
    )
    if row is None:
        raise AccessNotConfigured(f"{service}: no access record")
    if row.connector != service:
        raise AccessNotConfigured(
            f"Access record {row.id} belongs to the connector {row.connector!r}, not {service!r}"
        )
    return connector_cls(await access_store.ready_values(row))


async def access_available(service: str, *, access: int | None = None) -> bool:
    """Whether the service is ready to work: the record exists, is on and filled in. No network.

    Without ``access`` — the default record; with it — exactly that record, and only if it belongs
    to this same service (as in ``open_connector``).
    """
    row = (
        await crud.access_get(access)
        if access is not None
        else await crud.access_default_for(service)
    )
    if row is None or row.connector != service:
        return False
    return access_store.row_status(row).status == ACCESS_STATUS_OK


def passports() -> list[ConnectorPassport]:
    """The passports of all registered connectors — what can be configured at all."""
    return connectors_registry.passports()


def connector_groups() -> list[ConnectorGroup]:
    """The group reference in display order — what the services are by their nature."""
    return groups()


# ── access records: reading ──────────────────────────────────────────────


async def access_rows(*, connector: str | None = None) -> list[AccessRow]:
    return [_row_view(row) for row in await crud.access_list(connector=connector)]


async def access_detail(access_id: int) -> AccessDetail | None:
    """A record with values for the form: secrets are replaced by the sentinel, not handed out.

    Without the connector's passport (it was taken off) nobody knows which fields are secret, so
    every filled value is masked — with ``SECRETS_KEY`` empty a secret would otherwise go out in
    plaintext.
    """
    row = await crud.access_get(access_id)
    if row is None:
        return None
    stored = dict(row.values or {})
    secret_keys = _secret_keys(row.connector)
    passport_known = connectors_registry.has(row.connector)
    values = {
        key: (
            SECRET_UNCHANGED
            if value and (key in secret_keys or not passport_known)
            else str(value)
        )
        for key, value in stored.items()
    }
    fields = _passport_fields(row, is_set=frozenset(k for k in secret_keys if stored.get(k)))
    return AccessDetail(**_row_fields(row), values=values, fields=fields)


async def access_views(*, connector: str | None = None) -> list[AccessView]:
    """Records with their statuses and no live call — the first step of the «Integrations» page; the
    balance of each comes by ``access_state``."""
    rows = await crud.access_list(connector=connector)
    return [AccessView(**_row_fields(row), has_balance=_has_balance(row.connector)) for row in rows]


async def access_state(access_id: int) -> AccessView | None:
    """One record as the showcase draws it once polled: its status and the live balance.

    The «Integrations» page draws its cards from the plain list and then asks this card by card, so
    a slow service holds only its own card. Only a ready record of a connector that can report a
    balance is polled. A failed balance marks the record «error»; an unknown one
    (``BALANCE_UNKNOWN_CODES`` — xAI without its management key) leaves a working access «ok».
    """
    row = await crud.access_get(access_id)
    if row is None:
        return None
    view = AccessView(**_row_fields(row), has_balance=_has_balance(row.connector))
    if view.has_balance and view.status.status == ACCESS_STATUS_OK:
        view.balance = await _row_balance(row)
        if view.balance.error and view.balance.error_code not in BALANCE_UNKNOWN_CODES:
            view.status = AccessStatus(status=ACCESS_STATUS_ERROR, detail=view.balance.error)
    return view


async def check_access(access_id: int) -> ConnectorCheck:
    """A live check of an access: whether the service was reached, and how fast. Never raises: a
    connector's own probe may fail in ways it does not catch (a malformed address in the record),
    and that is a diagnosis too."""
    try:
        connector = await open_connector_by_id(access_id)
    except ConnectorsError as exc:
        code, params = failure_code(exc)
        return ConnectorCheck(ok=False, error=str(exc), error_code=code, error_params=params)
    try:
        return await asyncio.wait_for(connector.check(), timeout=settings.balance_timeout())
    except TimeoutError:
        return ConnectorCheck(ok=False, error=_DEADLINE_MESSAGE, error_code=POLL_DEADLINE)
    except Exception as exc:  # noqa: BLE001 — a check returns a diagnosis, it does not fail the request
        return ConnectorCheck(ok=False, **failure_fields(exc))


async def open_connector_by_id(access_id: int) -> Connector:
    """The connector of a particular record (its service is taken from the row)."""
    row = await crud.access_get(access_id)
    if row is None:
        raise AccessNotConfigured(f"No access record {access_id}")
    return connectors_registry.get(row.connector)(await access_store.ready_values(row))


# ── access records: writing ──────────────────────────────────────────────


async def create_access(
    *,
    connector: str,
    values: Mapping[str, str] | None = None,
    enabled: bool = True,
    title: str | None = None,
) -> AccessRow:
    row = await crud.access_create(connector=connector, values=values, enabled=enabled, title=title)
    access_store.invalidate(row.id)
    return _row_view(row)


async def update_access(
    access_id: int,
    *,
    enabled: bool | None = None,
    title: str | None = None,
    values: Mapping[str, str] | None = None,
    clear: Iterable[str] = (),
) -> AccessRow | None:
    row = await crud.access_update(
        access_id,
        enabled=enabled,
        title=title,
        values=values,
        clear=clear,
    )
    access_store.invalidate(access_id)
    return _row_view(row) if row is not None else None


async def delete_access(access_id: int) -> None:
    await crud.access_delete(access_id)
    access_store.invalidate(access_id)


async def seal_plaintext_secrets() -> list[int]:
    """Seal the secrets stored in plaintext. Returns the records touched.

    The key may appear later than the records: values saved while ``SECRETS_KEY`` was empty lie in
    the open, and the first start with a key seals them. Without this step the state would lie —
    encryption on, part of the database in the open. A repeated call does nothing: a ciphertext is
    recognised by its prefix.

    A record sealed under another master key cannot take new ciphertext; it is skipped — its status
    says «not decryptable» — and the records after it are still sealed.
    """
    if not crypto.encryption_enabled():
        return []
    sealed: list[int] = []
    for row in await crud.access_list():
        plaintext = _plaintext_secrets(row)
        if not plaintext:
            continue
        try:
            await update_access(row.id, values=plaintext)
        except AccessUndecryptable:
            continue
        sealed.append(row.id)
    return sealed


def _plaintext_secrets(row: CoreConnectorsAccess) -> dict[str, str]:
    """The record's secret fields stored in the open; a foreign connector is none of our business."""
    secret_keys = _secret_keys(row.connector)
    return {
        key: str(value)
        for key, value in (row.values or {}).items()
        if key in secret_keys and value and not crypto.is_encrypted(str(value))
    }


# ── building the views ───────────────────────────────────────────────────


def _row_fields(row: CoreConnectorsAccess) -> dict[str, Any]:
    """The part shared by all three views of a record.

    Fields, not a ready ``AccessRow``: building `AccessView`/`AccessDetail` from it would go
    through `model_dump()`, that is, dates to a string and back on every row of the list.
    """
    return {
        "id": row.id,
        "enabled": row.enabled,
        "connector": row.connector,
        "connector_name": _connector_name(row.connector),
        "title": row.title,
        "is_default": row.is_default,
        "status": access_store.row_status(row),
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _row_view(row: CoreConnectorsAccess) -> AccessRow:
    return AccessRow(**_row_fields(row))


def _connector_name(service: str) -> str:
    """The name from the passport; empty if the connector was taken off — the record survives that."""
    return connectors_registry.get(service).NAME if connectors_registry.has(service) else ""


def _secret_keys(service: str) -> frozenset[str]:
    if not connectors_registry.has(service):
        return frozenset()
    return connectors_registry.get(service).secret_keys()


def _has_balance(service: str) -> bool:
    return connectors_registry.has(service) and connectors_registry.get(service).HAS_BALANCE


def _passport_fields(row: CoreConnectorsAccess, *, is_set: frozenset[str]) -> list[dict]:
    if not connectors_registry.has(row.connector):
        return []
    return field_descriptors(connectors_registry.get(row.connector).FIELDS, is_set=is_set)


async def _row_balance(row: CoreConnectorsAccess) -> ConnectorBalance:
    """The balance of a record; any failure stays a value in the DTO — the card draws the reason
    instead of the request failing."""
    try:
        connector = connectors_registry.get(row.connector)(
            await access_store.ready_values(row)
        )
        return await _balance_within_timeout(connector)
    except Exception as exc:  # noqa: BLE001 — a live call returns its diagnosis as a value
        return ConnectorBalance(
            service=row.connector,
            name=_connector_name(row.connector),
            **failure_fields(exc),
        )


async def _balance_within_timeout(connector: Connector) -> ConnectorBalance:
    try:
        return await asyncio.wait_for(connector.balance(), timeout=settings.balance_timeout())
    except TimeoutError:
        return ConnectorBalance(
            service=connector.SERVICE,
            name=connector.NAME,
            error=_DEADLINE_MESSAGE,
            error_code=POLL_DEADLINE,
        )


__all__ = [
    "open_connector",
    "open_connector_by_id",
    "access_available",
    "passports",
    "connector_groups",
    "access_rows",
    "access_detail",
    "access_views",
    "access_state",
    "check_access",
    "create_access",
    "update_access",
    "delete_access",
    "seal_plaintext_secrets",
    "SECRET_UNCHANGED",
]
