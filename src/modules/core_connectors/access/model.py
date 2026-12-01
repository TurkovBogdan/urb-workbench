"""``core_connectors_access`` — an access record: what we use to reach a particular service.

The ORM with its read DTOs next to it. The module's only table: a connector's passport is code
(it is neither stored nor edited), the registry is the process memory, the master key is the
installation's environment. So adding a connector, a field, a record or a key needs no migration.

One values column for the whole record, not «secrets apart, parameters apart»: which fields are
secret the passport knows, and two places for one record would drift apart. Secret values are
stored as ciphertext (``access/crypto.py``), the others as they are.

A connector may have several records (two instances of the scraper — direct and through a VPN),
so a record has a title of its own: the list of connections must tell them apart. The title is
optional — for a single connection the connector's name from the passport plays its part. A
connector has one default: consumers take its record when they don't ask for a particular one.

The key is a plain integer: typed codes like ``TYPE@hex`` belong to the MCP surface, where the
agent has to tell one entity from another at a glance. Accesses have no agent surface.

The record's status is **computed**, not stored: the first four diagnoses come without a single
network call (off → not configured → not decryptable → ready), the fifth (``error``) appears only
as the outcome of a live check.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.core.database.runtime import Base
from src.core.database.types import json_value, timestamp
from src.core.utils.date import DatetimeUTCStr, utc_now
from src.modules.core_connectors.connectors.passport import ConnectorBalance

ACCESS_STATUS_DISABLED = "disabled"
ACCESS_STATUS_UNCONFIGURED = "unconfigured"
ACCESS_STATUS_UNDECRYPTABLE = "undecryptable"
ACCESS_STATUS_ERROR = "error"
ACCESS_STATUS_OK = "ok"

ACCESS_STATUSES = (
    ACCESS_STATUS_DISABLED,
    ACCESS_STATUS_UNCONFIGURED,
    ACCESS_STATUS_UNDECRYPTABLE,
    ACCESS_STATUS_ERROR,
    ACCESS_STATUS_OK,
)


class CoreConnectorsAccess(Base):
    __tablename__ = "core_connectors_access"
    __table_args__ = (Index("ix_core_connectors_access_connector", "connector"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    connector: Mapped[str] = mapped_column(String(64))
    title: Mapped[str | None] = mapped_column(String(96), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=True)
    values: Mapped[dict] = mapped_column(json_value(), default=dict)
    data_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(timestamp(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        timestamp(), default=utc_now, onupdate=utc_now
    )


class AccessStatus(BaseModel):
    status: str  # one of ACCESS_STATUSES
    detail: str | None = None  # the reason, when the status is not ``ok``


class AccessRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    enabled: bool
    connector: str
    connector_name: str  # the name from the passport; empty if the connector was taken off
    title: str | None  # the connection's title; empty — untitled
    is_default: bool
    status: AccessStatus
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr


class AccessDetail(AccessRow):
    """A row + the field values: secrets replaced by the sentinel, the others as they are."""

    values: dict[str, str]
    fields: list[dict] = []  # the passport's descriptors with the «set» flag, for the record's form


class AccessView(AccessRow):
    """A row + what is read live: exactly what draws the service's card.

    The check is left out on purpose: it runs by a button (``POST /accesses/{id}/check``), not on
    every showing of the list — otherwise opening the page would send a second fan of network calls
    on top of the balance one.
    """

    has_balance: bool
    balance: ConnectorBalance | None = None


__all__ = [
    "CoreConnectorsAccess",
    "AccessStatus",
    "AccessRow",
    "AccessDetail",
    "AccessView",
    "ACCESS_STATUSES",
    "ACCESS_STATUS_DISABLED",
    "ACCESS_STATUS_UNCONFIGURED",
    "ACCESS_STATUS_UNDECRYPTABLE",
    "ACCESS_STATUS_ERROR",
    "ACCESS_STATUS_OK",
]
