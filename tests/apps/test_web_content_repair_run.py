"""The error repair page leads a run piece by piece, and leaving the page stops it.

The page (`web/src/features/content_repair/views/ContentRepairView.vue`) sends the pieces itself —
the server has no runner for one-off work — so the order lives in `runner.ts`: the next piece only
after the answer to the last, kind after kind, the counters after each answer; a stop between
pieces (the page calls it on leaving) sends nothing more, and a stop made while the copy was being
taken holds when the plan comes; a refused piece ends the run; and only the server's word says the
run is finished.

The scenarios live in `web_content_repair_run.mjs` and run under Node against the real file; each
is its own process. Without Node the tests are skipped.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.pure

HARNESS = Path(__file__).with_name("web_content_repair_run.mjs")


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node not found — nothing to execute the runner with")
    # A runner that sends no next piece and never settles would hang the run, not fail it.
    return subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", str(HARNESS), *args],
        capture_output=True,
        text=True,
        env={"PATH": ""},
        timeout=60,
    )


def _scenarios() -> list[str]:
    if shutil.which("node") is None:
        return ["node-missing"]
    listed = _run("--list")
    assert listed.returncode == 0, listed.stderr
    return json.loads(listed.stdout)


@pytest.mark.parametrize("scenario", _scenarios())
def test_scenario(scenario: str):
    result = _run(scenario)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
