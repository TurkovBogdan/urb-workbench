"""The ``llm_providers`` module — calls of language models, their journal and the model registry.

**Level 1**: depends on the core and the platform modules only — ``core_connectors`` (xAI is
called through its connector, the key is opened at the moment of a call, so changing it in
«Integrations» needs no restart), ``core_storage`` and ``core_storage_view`` (chat pictures lie in
the ``public`` store, the file link names the chat). Not bound to workspaces: chats, the registry
and the prompts are shared by the whole installation.

A chat's tools are the installation's MCP servers; the connection to them is registered by
``workbench`` (``tools/source.py``) — this module imports no ``fastmcp``.

Brought over from urb-generation-master: the tables and the ``lpm_*`` chain are the same, so the
two projects' databases stay compatible.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

from fastapi import FastAPI

from src.core.config import Config
from src.core.module import Module
from src.modules.llm_providers import models  # noqa: F401 — registers the tables in Base.metadata
from src.modules.llm_providers import tasks
from src.modules.llm_providers.api import router
from src.modules.llm_providers.client import llm_client
from src.modules.llm_providers.constants import MODULE_NAME
from src.modules.llm_providers.settings import SCHEMA

_HERE = Path(__file__).resolve().parent


class LlmProvidersModule(Module):
    name: ClassVar[str] = MODULE_NAME
    description: ClassVar[str] = (
        "Language models: provider calls, the call journal, the model registry with prices, "
        "system prompts and chats."
    )
    migrations_dir = _HERE / "migrations" / "versions"
    settings_schema = SCHEMA
    internal_router = router
    internal_router_prefix = "/llm-providers"

    def configure(self, app: FastAPI, config: Config) -> None:
        tasks.register()

    def on_settings_change(self, store: Any) -> None:
        llm_client.apply_settings(store)


__all__ = ["LlmProvidersModule"]
