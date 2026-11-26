"""The ``core_connectors`` module — access to external services.

It answers one question: with which key and which parameters code goes to this service, and
whether it may go there at all. It keeps access records (the ``core_connectors_access`` table,
secrets encrypted), knows the passport of every connector, can check an access and read a
balance — and does nothing more: no choosing for the consumer, no schedules, no history.

The connector registry is dynamic: the built-in connectors are registered when the ``connectors``
package is imported, and another module may register its own from its ``configure()`` or later —
the next request sees the set without a restart. The module's settings are only its own knobs
(the polling budget); credentials do not live in the settings schema.

A standard module: it imports only ``src/core`` and moves between projects as it is. ``version``
and the ``Version:`` line of ``MODULE.md`` say which state of it this copy is.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from fastapi import FastAPI

from src.core.loggers import get_logger
from src.core.module import Module
from src.modules.core_connectors.access import crypto
from src.modules.core_connectors.access import model  # noqa: F401 — registers the model in Base.metadata
from src.modules.core_connectors.api import internal_router
from src.modules.core_connectors.service import seal_plaintext_secrets
from src.modules.core_connectors.settings import SCHEMA

_HERE = Path(__file__).resolve().parent
_LOG = get_logger("core_connectors")


class CoreConnectorsModule(Module):
    name: ClassVar[str] = "core_connectors"
    description: ClassVar[str] = "Connections to external services: keys, statuses, balance."
    version: ClassVar[str] = "2.0.0"
    settings_schema = SCHEMA
    migrations_dir = _HERE / "migrations" / "versions"
    internal_router = internal_router
    internal_router_prefix = ""

    async def on_startup(self, app: FastAPI) -> None:
        """Seal the secrets that were written while the master key was not set."""
        if not crypto.encryption_enabled():
            _LOG.warning("core_connectors: encryption is off — SECRETS_KEY is not set")
            return
        _LOG.info("core_connectors: master key version %s", crypto.master_key_version())
        sealed = await seal_plaintext_secrets()
        if sealed:
            _LOG.info("core_connectors: sealed records %s", sealed)


__all__ = ["CoreConnectorsModule"]
