"""The interface words every backend text of the module in both languages.

The backend sends groups, connector descriptions, passport fields, balance metrics and settings as
English literals; the frontend derives a key from the code and falls back to the literal
(``web/src/features/core_connectors/labels.ts``). A missing key does not break the page — a Russian
reader just sees English — and no other test sees it: the keys are built at runtime, so the check
of the feature's strings (``tests/apps/test_web_feature_strings.py``) passes them by. Read as text,
hence ``pure``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.modules.core_connectors import CoreConnectorsModule
from src.modules.core_connectors.access.store import AccessValues
from src.modules.core_connectors.connectors import (
    BUILTIN_CONNECTORS,
    FirecrawlConnector,
    OpenRouterConnector,
    TavilyConnector,
    XaiConnector,
)
from src.modules.core_connectors.connectors.base import Connector
from src.modules.core_connectors.connectors.groups import groups

pytestmark = pytest.mark.pure

_LOCALES = Path(__file__).resolve().parents[3] / "web" / "src" / "features" / "core_connectors" / "locales"
_LANGUAGES = ("ru", "en")

# One answer per connector that maps a service's balance answer, with every metric it can give.
_BALANCE_ANSWERS = {
    TavilyConnector: {"account": {"plan_usage": 1, "plan_limit": 10}},
    FirecrawlConnector: {"data": {"remainingCredits": 9, "planCredits": 10}},
    XaiConnector: {"total": {"val": "-100"}},
    OpenRouterConnector: {
        "key": {"data": {"usage": 1, "limit": 10}},
        "credits": {"data": {"total_credits": 5, "total_usage": 1}},
    },
}


def _dictionary(language: str) -> dict:
    return json.loads((_LOCALES / f"{language}.json").read_text(encoding="utf-8"))


def _text(tree: dict, path: str) -> str | None:
    node = tree
    for step in path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(step)
    return node if isinstance(node, str) and node else None


def _missing(paths: list[str]) -> dict[str, list[str]]:
    missing = {language: [p for p in paths if _text(_dictionary(language), p) is None] for language in _LANGUAGES}
    return {language: paths for language, paths in missing.items() if paths}


def test_every_group_of_the_reference_is_translated():
    paths = [f"group.{g.code}.{leaf}" for g in groups() for leaf in ("name", "description")]

    assert _missing(paths) == {}


def test_every_builtin_connector_and_its_fields_are_translated():
    paths = []
    for connector in BUILTIN_CONNECTORS:
        base = f"connector.{connector.SERVICE}"
        paths.append(f"{base}.description")
        for field in connector.FIELDS:
            paths += [f"{base}.field.{field.key}.label", f"{base}.field.{field.key}.description"]

    assert _missing(paths) == {}


def test_every_balance_metric_code_is_translated():
    codes = set()
    for connector, answer in _BALANCE_ANSWERS.items():
        balance = connector(AccessValues(access_id=1, service=connector.SERVICE))._parse_balance(answer)
        codes |= {metric.code for metric in balance.metrics}

    assert "" not in codes  # every built-in metric carries its code
    assert _missing([f"balance.metric.{code}" for code in sorted(codes)]) == {}


def test_every_connector_that_maps_a_balance_answer_is_sampled():
    # A connector that maps a service's answer must bring it here, or its metrics go unchecked; one
    # that answers by itself (the scraper's «no limits») has nothing to map
    mapping = {
        c for c in BUILTIN_CONNECTORS
        if c.HAS_BALANCE and c._parse_balance is not Connector._parse_balance
    }

    assert mapping == set(_BALANCE_ANSWERS)


def test_every_module_setting_is_translated():
    paths = [
        f"setting.{field.key}.{leaf}"
        for field in CoreConnectorsModule.settings_schema
        for leaf in ("label", "description")
    ]

    assert _missing(paths) == {}
