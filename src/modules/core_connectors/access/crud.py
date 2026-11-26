"""An access record: the only place where field values are written to the database.

The duties around the values are split: **the CRUD writes** (checks the fields against the
passport, encrypts the secrets, updates the row and drops the cache), **the store reads**,
**crypto turns** one into the other. A consumer has no direct path to the table.

The secret contract is the same as for the core settings, and for the same reason: a secret goes
out as a sentinel, so an empty string on the way in means «I did not touch this field», not «erase
it». One difference: an access record has no «reset to default», so clearing is expressed by an
explicit list of fields, ``clear``.

Encryption is built in right here: a record's data key is born with the record (wrapped by the
master key), and the secrets are sealed with it whenever values are written. No master key — the
values are written in plaintext, the legitimate state «encryption off».
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from sqlalchemy import delete as sa_delete, select, update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.core_connectors.access import crypto
from src.modules.core_connectors.access.model import CoreConnectorsAccess
from src.modules.core_connectors.connectors.registry import connectors_registry
from src.modules.core_connectors.errors import AccessUndecryptable

SECRET_UNCHANGED = "NOT_CHANGED"


async def access_get(access_id: int) -> CoreConnectorsAccess | None:
    async with session_scope() as s:
        return (
            await s.execute(
                select(CoreConnectorsAccess).where(CoreConnectorsAccess.id == access_id)
            )
        ).scalar_one_or_none()


async def access_list(*, connector: str | None = None) -> list[CoreConnectorsAccess]:
    stmt = select(CoreConnectorsAccess).order_by(
        CoreConnectorsAccess.connector, CoreConnectorsAccess.id
    )
    if connector:
        stmt = stmt.where(CoreConnectorsAccess.connector == connector)
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


async def access_default_for(connector: str) -> CoreConnectorsAccess | None:
    """The connector's default record — the first one created.

    The flag goes to the first record and, when it is deleted, passes to the oldest of the rest;
    there is no other way to move it, so the flag and the order of creation always agree.
    """
    stmt = (
        select(CoreConnectorsAccess)
        .where(CoreConnectorsAccess.connector == connector)
        .order_by(CoreConnectorsAccess.is_default.desc(), CoreConnectorsAccess.id)
        .limit(1)
    )
    async with session_scope() as s:
        return (await s.execute(stmt)).scalars().first()


async def access_create(
    *,
    connector: str,
    values: Mapping[str, str] | None = None,
    enabled: bool = True,
    title: str | None = None,
) -> CoreConnectorsAccess:
    """Create an access record. The connector must be in the registry — otherwise it is unknown
    which fields the record consists of. The values are written in a second step: the ciphertext's
    binding includes the record's id, and the id appears only after the insert.

    Only the connector's first record becomes the default: a second connection must not silently
    take over the one the modules already go through.
    """
    connectors_registry.get(connector)
    data_key, key_version = crypto.new_data_key() if crypto.encryption_enabled() else (None, None)
    async with write_scope() as s:
        row = CoreConnectorsAccess(
            enabled=enabled,
            connector=connector,
            title=_clean_title(title),
            is_default=await _has_no_records(s, connector),
            values={},
            data_key=data_key,
            key_version=key_version,
        )
        s.add(row)
        await s.flush()
        row.values = _sealed_values(row, dict(values or {}))
        await s.flush()
        return row


async def access_update(
    access_id: int,
    *,
    enabled: bool | None = None,
    title: str | None = None,
    values: Mapping[str, str] | None = None,
    clear: Iterable[str] = (),
) -> CoreConnectorsAccess | None:
    """Change a record. Only the fields that change are passed; ``clear`` erases the listed fields
    (an empty string does not — see the secret contract). An empty ``title`` removes the title."""
    async with write_scope() as s:
        row = (
            await s.execute(
                select(CoreConnectorsAccess).where(CoreConnectorsAccess.id == access_id)
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        if enabled is not None:
            row.enabled = enabled
        if title is not None:
            row.title = _clean_title(title)
        if values is not None or clear:
            row.values = _sealed_values(row, dict(values or {}), clear=frozenset(clear))
        row.updated_at = utc_now()
        await s.flush()
        return row


async def access_delete(access_id: int) -> None:
    """Delete a record. The default of the deleted one passes to the oldest of the connector's
    remaining records: otherwise the list would have no default at all, and the modules would
    silently take whichever was created first."""
    async with write_scope() as s:
        row = (
            await s.execute(
                select(CoreConnectorsAccess).where(CoreConnectorsAccess.id == access_id)
            )
        ).scalar_one_or_none()
        if row is None:
            return
        await s.execute(
            sa_delete(CoreConnectorsAccess).where(CoreConnectorsAccess.id == access_id)
        )
        if row.is_default:
            await _promote_oldest(s, row.connector)


def _clean_title(title: str | None) -> str | None:
    """The title without edge spaces; an empty one — a connection without a title."""
    if title is None:
        return None
    return title.strip() or None


async def _has_no_records(session: AsyncSession, connector: str) -> bool:
    found = await session.execute(
        select(CoreConnectorsAccess.id).where(CoreConnectorsAccess.connector == connector).limit(1)
    )
    return found.first() is None


async def _promote_oldest(session: AsyncSession, connector: str) -> None:
    """Make the connector's oldest record the default, if it has records left."""
    oldest = (
        await session.execute(
            select(CoreConnectorsAccess.id)
            .where(CoreConnectorsAccess.connector == connector)
            .order_by(CoreConnectorsAccess.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if oldest is None:
        return
    await session.execute(
        sa_update(CoreConnectorsAccess)
        .where(CoreConnectorsAccess.id == oldest)
        .values(is_default=True)
    )


def _sealed_values(
    row: CoreConnectorsAccess,
    incoming: dict[str, str],
    *,
    clear: frozenset[str] = frozenset(),
) -> dict[str, str]:
    """The new content of the values column: the fields the passport knows, secrets as ciphertext.

    A field the passport does not have is dropped: otherwise the record would pile up the litter of
    renames and typos.
    """
    connector_cls = connectors_registry.get(row.connector)
    secret_keys = connector_cls.secret_keys()
    stored = dict(row.values or {})

    for field in connector_cls.FIELDS:
        key = field.key
        if key in clear:
            stored.pop(key, None)
            continue
        if key not in incoming:
            continue
        value = incoming[key]
        if key not in secret_keys:
            stored[key] = value
            continue
        if value in ("", SECRET_UNCHANGED):
            continue
        # The data key is needed only to seal a secret: an address or a flag is written even when
        # the master key is wrong or missing.
        data_key = _data_key(row)
        stored[key] = (
            crypto.encrypt_value(
                value,
                data_key=data_key,
                access_id=row.id,
                field_key=key,
                key_version=row.key_version or "",
            )
            if data_key is not None
            else value
        )
    known_keys = {field.key for field in connector_cls.FIELDS}
    return {key: value for key, value in stored.items() if key in known_keys}


def _data_key(row: CoreConnectorsAccess) -> bytes | None:
    """The record's data key; ``None`` — encryption is off and the record was never sealed (the
    values are written in the open).

    The key is born lazily: a record created without a master key gets one at its first write after
    the key appeared — the new values already go as ciphertext. A record already sealed refuses a
    secret while ``SECRETS_KEY`` is empty: plaintext next to its ciphertext would make the state lie.
    """
    if not crypto.encryption_enabled():
        if row.data_key:
            raise AccessUndecryptable(
                f"Access record {row.id} is sealed with a master key, and SECRETS_KEY is empty"
            )
        return None
    if not row.data_key:
        row.data_key, row.key_version = crypto.new_data_key()
    return crypto.unwrap_data_key(row.data_key, row.key_version or "")


__all__ = [
    "SECRET_UNCHANGED",
    "access_get",
    "access_list",
    "access_default_for",
    "access_create",
    "access_update",
    "access_delete",
]
