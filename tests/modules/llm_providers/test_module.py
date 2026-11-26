"""The module itself: its place in the application, its settings, its job, and its refusal codes."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI

from src.apps.app.modules import build_modules
from src.core.config import Config
from src.core.scheduler.registry import get_registry
from src.modules.llm_providers import errors, tasks
from src.modules.llm_providers.client import llm_client
from src.modules.llm_providers.errors import SYSTEM_PROMPT_MISSING, SystemPromptMissing
from src.modules.llm_providers.module import LlmProvidersModule
from src.modules.llm_providers.services.images import ImageLimits
from src.modules.llm_providers.services.registry import SyncReport

_PACKAGE = Path(__file__).resolve().parents[3] / "src" / "modules" / "llm_providers"


@pytest.mark.pure
def test_the_module_serves_its_routes_under_its_prefix_and_documents_itself():
    assert LlmProvidersModule.name == "llm_providers"
    assert LlmProvidersModule.internal_router_prefix == "/llm-providers"
    assert (_PACKAGE / "MODULE.md").is_file()


@pytest.mark.pure
def test_the_chain_is_the_donors_nine_revisions():
    """The tables and the chain are the same as in urb-generation-master: the databases of the two
    projects stay compatible, so no revision is renamed, merged or added here."""
    revisions = sorted(path.stem for path in LlmProvidersModule.migrations_dir.glob("lpm_*.py"))

    assert revisions == [
        "lpm_001_sessions",
        "lpm_002_completions",
        "lpm_003_blocks",
        "lpm_004_models",
        "lpm_005_system_prompt_group",
        "lpm_006_system_prompt",
        "lpm_007_blocks_tool_results",
        "lpm_008_completions_turn_index",
        "lpm_009_completions_prompt",
    ]


@pytest.mark.pure
def test_the_module_stands_after_its_platform_and_before_the_domains():
    names = [module.name for module in build_modules()]

    assert names.index("core_connectors") < names.index("llm_providers")
    assert names.index("core_storage") < names.index("llm_providers")
    assert names.index("llm_providers") < names.index("tasks") < names.index("workbench")


@pytest.mark.pure
def test_the_settings_hold_no_credentials():
    # The keys live in the access records of core_connectors, never in the settings schema.
    assert [field.key for field in LlmProvidersModule.settings_schema] == [
        "temperature",
        "max_tokens",
        "max_concurrent",
        "agent_max_iterations",
        "image_max_per_message",
        "image_upload_max_mb",
        "image_max_side",
        "image_max_mb",
    ]


@pytest.mark.pure
def test_configure_registers_the_sync_job_once():
    registry = get_registry()
    registry.clear()
    module = LlmProvidersModule()
    try:
        module.configure(FastAPI(), Config())
        module.configure(FastAPI(), Config())

        job = registry.get("llm_providers", "sync_models")
        assert job is not None
        assert job.schedule is None
        assert job.user_request is True
    finally:
        registry.clear()


@pytest.mark.pure
def test_a_settings_change_reaches_the_client(monkeypatch):
    for attribute in ("default_temperature", "default_max_tokens", "agent_max_iterations", "image_limits"):
        monkeypatch.setattr(llm_client, attribute, getattr(llm_client, attribute))
    monkeypatch.setattr(llm_client, "_max_concurrent", llm_client._max_concurrent)
    monkeypatch.setattr(llm_client, "_semaphore", llm_client._semaphore)

    LlmProvidersModule().on_settings_change(
        SimpleNamespace(
            temperature=0.6,
            max_tokens=99,
            max_concurrent=9,
            agent_max_iterations=5,
            image_max_per_message=3,
            image_upload_max_mb=8,
            image_max_side=900,
            image_max_mb=2.5,
        )
    )

    assert (llm_client.default_temperature, llm_client.default_max_tokens) == (0.6, 99)
    assert llm_client.agent_max_iterations == 5
    assert llm_client.image_limits == ImageLimits(max_per_message=3, upload_max_mb=8, max_side=900, max_mb=2.5)
    assert llm_client._max_concurrent == 9


class _Context:
    def __init__(self) -> None:
        self.lines: list[tuple[str, str]] = []

    async def info(self, message: str, *args: Any) -> None:
        self.lines.append(("info", message % args))

    async def warn(self, message: str, *args: Any) -> None:
        self.lines.append(("warn", message % args))


@pytest.mark.pure
async def test_the_sync_job_reports_every_refusal_and_the_counts(monkeypatch):
    async def sync_models() -> SyncReport:
        return SyncReport(
            providers_synced=1, models_total=13, models_added=2, models_updated=1, errors=["xai: down"]
        )

    monkeypatch.setattr(tasks, "sync_models", sync_models)
    context = _Context()

    await tasks.SyncModelsTask.handle(context)

    assert context.lines == [
        ("warn", "provider refused: xai: down"),
        ("info", "providers 1, models 13, added 2, filled in 1"),
    ]


@pytest.mark.pure
def test_every_refusal_code_is_the_modules_and_unique():
    codes = [value for name, value in vars(errors).items() if name.isupper() and isinstance(value, str)]

    assert codes and len(codes) == len(set(codes))
    for code in codes:
        module, *rest = code.split(".")
        assert module == "llm_providers" and len(rest) == 2 and all(rest), code


@pytest.mark.pure
def test_a_missing_prompt_names_its_code_for_the_interface():
    refusal = SystemPromptMissing("pirate")

    assert (refusal.code, refusal.params, refusal.prompt_code) == (SYSTEM_PROMPT_MISSING, {"code": "pirate"}, "pirate")
