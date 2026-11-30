"""The page names every kind the server walks and every state of a run, in both languages.

The page builds those keys from the server's answer (``content_repair.kind.<kind>``) and from its
own state (``content_repair.status.<phase>``), so the dictionary check of the features does not see
them; a kind added on the server without a label would show its key on the page.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.modules.content_repair.kinds import KINDS

pytestmark = pytest.mark.pure

WEB_SRC = Path(__file__).resolve().parents[3] / "web" / "src"
LOCALES = WEB_SRC / "features" / "content_repair" / "locales"
PHASES = ("copying", "running", "stopped", "finished", "partial")


def _value_at(strings: dict, key: str):
    node = strings
    for step in key.split("."):
        if not isinstance(node, dict) or step not in node:
            return None
        node = node[step]
    return node


@pytest.mark.parametrize("language", ["ru", "en"])
def test_every_kind_has_a_label(language):
    strings = json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))

    missing = [kind.key for kind in KINDS if not _value_at(strings, f"kind.{kind.key}")]

    assert missing == []


@pytest.mark.parametrize("language", ["ru", "en"])
def test_every_state_of_a_run_has_a_text(language):
    strings = json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))

    assert [phase for phase in PHASES if not _value_at(strings, f"status.{phase}")] == []
