"""The chat types and table orders on the frontend (``features/llm_providers/constants.ts``) — run in
Node and checked against the backend.

The chat types and the table's orders live in two languages — ``llm_providers/constants.py`` and
``constants.ts``; a new type on the backend without a mirror would open as read-only, a new order
would not sort. Here too: the model setting limits, the separator in tool names and the reasons a
turn stops match. The module has no runtime imports, Node 22 runs it itself
(``--experimental-strip-types``); no Node — skipped.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from src.core.app_path import project_root
from src.modules.llm_providers.constants import (
    MAX_TOKENS_MAX,
    MAX_TOKENS_MIN,
    SESSION_SORTS,
    SESSION_TYPES,
    TEMPERATURE_MAX,
    TEMPERATURE_MIN,
    TOOL_NAME_SEPARATOR,
    TURN_STOPS,
)

pytestmark = pytest.mark.pure

FEATURE = project_root() / "web" / "src" / "features" / "llm_providers"
CONSTANTS = FEATURE / "constants.ts"
SCRIPT = """
import * as c from '%(constants)s'

console.log(JSON.stringify({
  types: c.CHAT_TYPES,
  sorts: c.CHAT_SORT_KEYS,
  temperature: [c.TEMPERATURE_MIN, c.TEMPERATURE_MAX],
  maxTokens: [c.MAX_TOKENS_MIN, c.MAX_TOKENS_MAX],
  toolSeparator: c.TOOL_NAME_SEPARATOR,
  turnStops: c.TURN_STOPS,
}))
"""


@pytest.fixture(scope="module")
def results() -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run(
        [
            node,
            "--experimental-strip-types",
            "--no-warnings",
            "--input-type=module",
            "-e",
            SCRIPT % {"constants": CONSTANTS.as_uri()},
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode != 0 and "strip-types" in done.stderr:
        pytest.skip(f"this node cannot strip types: {done.stderr.strip()[:200]}")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_chat_types_are_the_backends_types(results):
    assert results["types"] == list(SESSION_TYPES)


def test_the_table_sorts_are_the_backends_sorts(results):
    assert results["sorts"] == list(SESSION_SORTS)


def test_the_setting_limits_are_the_backends_limits(results):
    assert results["temperature"] == [TEMPERATURE_MIN, TEMPERATURE_MAX]
    assert results["maxTokens"] == [MAX_TOKENS_MIN, MAX_TOKENS_MAX]


def test_tool_names_and_turn_stops_are_the_backends(results):
    assert results["toolSeparator"] == TOOL_NAME_SEPARATOR
    assert results["turnStops"] == list(TURN_STOPS)
