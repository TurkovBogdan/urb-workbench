"""A connector's passport and the results of its two duties — the balance and the check.

The passport (``ConnectorPassport``) is what a connector declares about itself in code: the service
code, the name, the description, the module that registered it, whether it reports a balance, and
which fields an access consists of. The field descriptors are built by the core's
``Field.ui_descriptor()`` — the project has no second field system; ``is_set`` is added for a
particular access record (the secret never goes out, only the fact «set» does).

``ConnectorBalance``/``BalanceMetric`` — the remainder as a **list of metrics**: a connector may
have several independent readings (the actual balance, the key's limit, spending over a window).
Each metric picks its own form — money (``amount`` + ``currency``) or «used of the total»
(``used``/``total`` + ``used_percent`` + ``unit``). ``code`` names the metric for the interface: it
translates the label by the code and shows the backend's label for a metric without one.
``ConnectorCheck`` is the result of a live check of an access.

A failed balance or check is a value, not an exception: ``error`` is the English diagnosis for the
log and the agent, ``error_code`` and ``error_params`` let the interface word it (codes in
``errors.py``). An empty code — a failure nobody foresaw, shown by its text.

The module is clean (no internal imports besides the core's fields) — the base, the connectors and
the registry rest on it without cycles.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from src.core.settings import Field


class ConnectorPassport(BaseModel):
    service: str  # the connector's code in the registry: tavily | firecrawl | xai …
    name: str
    description: str
    group: str  # the reference's group code; empty — «Other»
    owner: str  # the module that registered the connector
    has_balance: bool
    fields: list[dict[str, Any]]  # the access fields' descriptors (the core's ui_descriptor)


class BalanceMetric(BaseModel):
    label: str  # the reading's name: «Balance» / «Credits» / «Key limit»
    code: str = ""  # the reading's key for the interface's dictionary: balance | credits | key_limit …
    amount: float | None = None  # a money value (remainder/balance)
    currency: str | None = None  # for a money metric
    used: float | None = None  # for «used of the total»
    total: float | None = None
    used_percent: float | None = None  # the share used, 0..100
    unit: str | None = None  # credits | tokens | USD …

    @classmethod
    def money(
        cls, label: str, amount: float | None, *, currency: str = "USD", code: str = ""
    ) -> "BalanceMetric":
        return cls(label=label, code=code, amount=amount, currency=currency)

    @classmethod
    def usage(
        cls, label: str, *, used: float | None, total: float | None, unit: str, code: str = ""
    ) -> "BalanceMetric":
        """A «used of the total» metric — it computes the percentage used itself."""
        percent = round(used / total * 100, 1) if total and used is not None else None
        return cls(
            label=label, code=code, used=used, total=total, used_percent=percent, unit=unit
        )


class ConnectorBalance(BaseModel):
    service: str
    name: str
    metrics: list[BalanceMetric] = []
    error: str | None = None
    error_code: str = ""
    error_params: dict[str, str | int] = {}
    # The service has no limits: there is nothing to count. Neither a failure nor «unavailable» — the
    # card says «no limits», and the record stays «ok».
    unlimited: bool = False


class ConnectorCheck(BaseModel):
    """The result of a live check of an access: whether the service was reached, and how fast."""

    ok: bool
    latency_ms: int | None = None
    error: str | None = None
    error_code: str = ""
    error_params: dict[str, str | int] = {}


def field_descriptors(
    fields: tuple[Field, ...], *, is_set: frozenset[str] | None = None
) -> list[dict[str, Any]]:
    """The passport fields' descriptors for the form.

    ``is_set`` — the keys of the secrets that have a value in the record; the flag is added only when
    the record is known (a passport by itself has no filledness). The value itself never gets here:
    only the fact of being filled goes out.
    """
    descriptors = []
    for field in fields:
        descriptor = field.ui_descriptor()
        if is_set is not None and field.is_secret():
            descriptor["is_set"] = field.key in is_set
        descriptors.append(descriptor)
    return descriptors


__all__ = [
    "ConnectorPassport",
    "BalanceMetric",
    "ConnectorBalance",
    "ConnectorCheck",
    "field_descriptors",
]
