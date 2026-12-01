"""The entity-code contract of the markdown zones: which codes become pills and where they lead.

`web/src/components/markdown/shared/contracts.ts` is what the renderer and the editor must not
disagree about, and it mirrors the backend lookup's set of types: a type missing here is a code
the backend can describe and no body can show. Its rules — every type read as itself, a group not
mistaken for a task, a wrong-length hash left as text, the address the code alone can tell, and a
list leading to the address a pill leads to — are checked here, plus one pinned flaw (no left word
boundary).

The scenarios live in `web_ref_contracts.mjs` and run under Node against the real file; each is
its own process. Without Node the tests are skipped.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.pure

HARNESS = Path(__file__).with_name("web_ref_contracts.mjs")
WEB_SRC = Path(__file__).parents[2] / "web" / "src"
FEATURES = WEB_SRC / "features"

# A code as a dictionary quotes it: vue-i18n reads a bare `@` as a linked message, so it is escaped.
_QUOTED_CODE = re.compile(r"\b([A-Z][A-Z_]*)\{'@'\}[0-9A-Fa-f]{10}(?![0-9A-Za-z])")
# The client of a feature's API: what it sends goes into a request, not into the address bar.
_API_CLIENT = "api.ts"


def _vocabulary() -> set[str]:
    source = (WEB_SRC / "components/markdown/shared/contracts.ts").read_text(encoding="utf-8")
    listed = source.split("export const REF_TYPES = [", 1)[1].split("]", 1)[0]
    return {word.strip(" '") for word in listed.split(",")}


def _dictionaries() -> list[Path]:
    """Every dictionary ``plugins/i18n.ts`` loads: the shared ones and each module's."""
    patterns = ("locales/**/*.json", "features/*/locales/*.json", "modules/*/locales/*.json")
    return [path for pattern in patterns for path in sorted(WEB_SRC.glob(pattern))]


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node not found — nothing to execute the contract with")
    return subprocess.run(
        [node, "--experimental-strip-types", "--no-warnings", str(HARNESS), *args],
        capture_output=True,
        text=True,
        env={"PATH": ""},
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


def test_the_vocabulary_matches_the_backend_lookup(code_words):
    """The pill vocabulary and the registered lookup prefixes are one set."""
    from src.modules.core_lookup.registry import registered_types

    backend = {kind.prefix for kind in registered_types()}

    assert len(backend) == 17
    assert _vocabulary() == backend


def test_a_code_a_dictionary_quotes_is_one_the_editor_makes_a_pill_of():
    """A hint that promises a pill for a code shows a word of the vocabulary: a retired word stays
    plain text in the very editor the hint stands under."""
    quoted = [
        (path.relative_to(WEB_SRC).as_posix(), word)
        for path in _dictionaries()
        for word in _QUOTED_CODE.findall(path.read_text(encoding="utf-8"))
    ]
    vocabulary = _vocabulary()

    assert quoted
    assert not [(path, word) for path, word in quoted if word not in vocabulary]


def test_only_a_request_to_the_api_encodes_a_code():
    """The backend builds a page's address with the code as it is (``task_page``, ``page_path``,
    the handbook's opener), and so do the pills (``REF_PATH``). A view that encodes the code opens
    the same page under a second address, with ``%40`` in place of the ``@`` — so in a feature only
    the API client encodes what it sends; where a list leads is ``a_list_leads_where_a_pill_leads``."""
    encoding = [
        (path, number)
        for path in sorted(FEATURES.rglob("*"))
        if path.suffix in (".vue", ".ts")
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if "encodeURIComponent" in line
    ]
    outside_the_api_client = [
        f"{path.relative_to(WEB_SRC).as_posix()}:{number}"
        for path, number in encoding
        if path.name != _API_CLIENT
    ]

    assert any(path.name == _API_CLIENT for path, _ in encoding)
    assert not outside_the_api_client
