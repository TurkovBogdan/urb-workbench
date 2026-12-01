"""The module's own runtime settings: the budget for polling services.

No credentials here — they live in the access records table: a dynamic registry and a static
schema don't mix (schemas are registered before any ``configure()``, the store is generated from
the schema, and a choice field validates against a tuple fixed at build time). The schema keeps
only the module's own knobs.

The one knob is about time: polling a balance is not a working call, and there is no point waiting
for it as long as for a page scrape. The timeout caps every live call — the state of a record or a
check; the page asks its cards one by one, so a slow service holds only its own card.
"""

from __future__ import annotations

from src.core.settings import IntField, get_module_store

MODULE = "core_connectors"

BALANCE_TIMEOUT_DEFAULT = 15

SCHEMA = (
    IntField(
        key="balance_timeout",
        label="Balance request timeout, s",
        description="How long to wait for the service",
        default_=BALANCE_TIMEOUT_DEFAULT,
        min=1,
        max=120,
    ),
)


def _setting(field_key: str, fallback: int) -> int:
    """A setting from the store; ``fallback`` while the store is not loaded yet (a script, a test)."""
    try:
        return getattr(get_module_store(MODULE), field_key)
    except RuntimeError:
        return fallback


def balance_timeout() -> int:
    """The time cap of one balance call or check."""
    return _setting("balance_timeout", BALANCE_TIMEOUT_DEFAULT)


__all__ = ["SCHEMA", "MODULE", "balance_timeout"]
