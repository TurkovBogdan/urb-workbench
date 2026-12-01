"""Typed refusals of the access module, and the codes the interface words them by.

A consumer asks for an access and gets either a connector or a **distinguishable** reason for the
refusal — so that «no token pasted» does not look like a failure of the external service. There
are four reasons, and each leads to its own action: register the connector, fill in the record's
fields, switch the record on, sort out the master key. Each refusal carries its ``code``.

Codes ``core_connectors.<entity>.<reason>`` name two kinds of answers: the HTTP routes' refusals
(``ApiError``) and the diagnoses of live calls — a check or a balance that failed comes back as a
value with ``error_code`` and ``error_params`` next to the English ``error``. The interface's
dictionary (``web/src/features/core_connectors/locales``, branch ``error``) words both; ``curl``
and the agent read the English text.
"""

from __future__ import annotations

from typing import ClassVar

ACCESS_NOT_FOUND = "core_connectors.access.not_found"
"""No access record under this id."""
ACCESS_UNDECRYPTABLE = "core_connectors.access.undecryptable"
"""The record's values do not unseal: the master key is missing or another one, or the ciphertext
is broken. A write is refused rather than storing plaintext next to ciphertext."""
ACCESS_UNCONFIGURED = "core_connectors.access.unconfigured"
"""No access record, or the passport's required fields are empty."""
ACCESS_DISABLED = "core_connectors.access.disabled"
"""The access record is switched off."""
CONNECTOR_UNKNOWN = "core_connectors.connector.unknown"
"""No connector with this code in the registry: never registered, or taken off; params: connector."""
CHECK_UNSUPPORTED = "core_connectors.check.unsupported"
"""The connector has neither a balance nor a probe of its own — nothing to check with; params: name."""
POLL_DEADLINE = "core_connectors.poll.deadline"
"""A live call — a record's balance or a check — missed its per-call timeout (``balance_timeout``)."""
SERVICE_HTTP_ERROR = "core_connectors.service.http_error"
"""The service answered with an HTTP error; params: status, host."""
SERVICE_UNREACHABLE = "core_connectors.service.unreachable"
"""The service was not reached; params: error — the class of the transport failure."""
BALANCE_MANAGEMENT_KEY_MISSING = "core_connectors.balance.management_key_missing"
"""xAI: the balance lives on the billing surface and needs the management key the record lacks."""

BALANCE_UNKNOWN_CODES = frozenset({BALANCE_MANAGEMENT_KEY_MISSING})
"""Balance diagnoses that are not failures: the access works, only its balance cannot be known
without a part the record lacks. The record's status stays as it is."""


class ConnectorsError(Exception):
    """The common ancestor of the module's refusals — a consumer may catch them with one except."""

    code: ClassVar[str] = ""


class UnknownConnector(ConnectorsError):
    """No connector with this code in the registry (not registered, or taken off)."""

    code = CONNECTOR_UNKNOWN

    def __init__(self, service: str) -> None:
        super().__init__(f"Unknown connector: {service!r}")
        self.service = service


class AccessNotConfigured(ConnectorsError):
    """No access record, or the passport's required fields are not filled in."""

    code = ACCESS_UNCONFIGURED


class ConnectorDisabled(ConnectorsError):
    """The access record is switched off by the user."""

    code = ACCESS_DISABLED


class AccessUndecryptable(ConnectorsError):
    """A value does not unseal: no key, another key, or a broken ciphertext."""

    code = ACCESS_UNDECRYPTABLE


__all__ = [
    "ACCESS_NOT_FOUND",
    "ACCESS_UNDECRYPTABLE",
    "ACCESS_UNCONFIGURED",
    "ACCESS_DISABLED",
    "CONNECTOR_UNKNOWN",
    "CHECK_UNSUPPORTED",
    "POLL_DEADLINE",
    "SERVICE_HTTP_ERROR",
    "SERVICE_UNREACHABLE",
    "BALANCE_MANAGEMENT_KEY_MISSING",
    "BALANCE_UNKNOWN_CODES",
    "ConnectorsError",
    "UnknownConnector",
    "AccessNotConfigured",
    "ConnectorDisabled",
    "AccessUndecryptable",
]
