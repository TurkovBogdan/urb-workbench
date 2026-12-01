"""The module itself: its version, its settings, its place in the application."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.apps.app.modules import build_modules
from src.modules.core_connectors import CoreConnectorsModule

_MODULE_DOC = Path(__file__).resolve().parents[3] / "src" / "modules" / "core_connectors" / "MODULE.md"


@pytest.mark.pure
def test_the_version_is_kept_in_the_class_and_the_module_doc():
    assert CoreConnectorsModule.version == "2.0.0"
    assert "Version: `2.0.0`" in _MODULE_DOC.read_text(encoding="utf-8")


@pytest.mark.pure
def test_the_settings_are_the_polling_budget_only():
    # Credentials live in the access records, never in the settings schema
    assert [field.key for field in CoreConnectorsModule.settings_schema] == ["balance_timeout"]


@pytest.mark.pure
def test_the_module_stands_before_the_application_modules():
    # Consumers open connectors and register their own from configure(): the module comes first
    names = [module.name for module in build_modules()]

    assert names.index("core_connectors") < names.index("workspace")
