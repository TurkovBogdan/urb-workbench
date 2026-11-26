"""The system prompt rules on the frontend (``features/llm_providers/prompts.ts``) — run in Node.

A number from the sort field: a cleared ``VNumberInput`` gives ``null``, and ``Number(null)`` is 0 —
a prompt without a sort dropped to the very bottom; an empty field must give the default. The display
order is the backend's, and the chat's prompt field lists the prompts in it: the group and the code
under the title. The module has no runtime imports, Node 22 runs it itself
(``--experimental-strip-types``); no Node — skipped.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from src.core.app_path import project_root
from src.modules.llm_providers.ordering import display_key

pytestmark = pytest.mark.pure

PROMPTS = project_root() / "web" / "src" / "features" / "llm_providers" / "prompts.ts"

# Ties of one sort whose titles differ in case, alphabet and the way they lower-case: a capital
# Cyrillic Ё sorts after я, İ lower-cases to two characters, a final Σ to ς, and an emoji is two
# UTF-16 units that stand before a full-width letter — where code points would put it after.
TIES = [
    {"id": 1, "sort": 500, "title": "Writers"},
    {"id": 2, "sort": 500, "title": "agents"},
    {"id": 3, "sort": 500, "title": "Аналитики"},
    {"id": 4, "sort": 500, "title": "агенты"},
    {"id": 5, "sort": 500, "title": "Ёлка"},
    {"id": 6, "sort": 500, "title": "ель"},
    {"id": 7, "sort": 500, "title": "İstanbul"},
    {"id": 8, "sort": 500, "title": "istanbul"},
    {"id": 9, "sort": 500, "title": "ΣΑΣ"},
    {"id": 10, "sort": 500, "title": "σας"},
    {"id": 11, "sort": 500, "title": "😀 smile"},
    {"id": 12, "sort": 500, "title": "Ｗide"},
    {"id": 13, "sort": 500, "title": "agents"},
    {"id": 14, "sort": 600, "title": "Яблоко"},
]

SCRIPT = """
import { byDisplayOrder, fieldNumber, promptChoices } from '%(prompts)s'

const ties = %(ties)s

const rows = [
  { id: 2, sort: 500, title: 'b' },
  { id: 3, sort: 900, title: 'z' },
  { id: 5, sort: 500, title: 'a' },
  { id: 4, sort: 500, title: 'a' },
]
const groups = [
  { id: 1, sort: 500, title: 'Models' },
  { id: 2, sort: 900, title: 'Roles' },
]
const prompt = (id, group_id, code, title, sort = 500) => ({ id, group_id, code, title, sort })
const prompts = [
  prompt(1, 1, 'sdxl', 'SDXL'),
  prompt(2, 2, 'poet', 'Poet', 400),
  prompt(3, 2, 'pirate', 'Pirate', 600),
  prompt(4, 9, 'stray', 'Stray'),
  prompt(5, 1, 'flux', 'Flux', 700),
]

console.log(JSON.stringify({
  numbers: [null, undefined, '', '  ', 0, '0', 12, '12', 12.6, 'abc', Number.NaN, Number.POSITIVE_INFINITY]
    .map(value => fieldNumber(value, 500)),
  order: [...rows].sort(byDisplayOrder).map(row => row.id),
  ties: [...ties].sort(byDisplayOrder).map(row => row.id),
  choices: promptChoices(groups, prompts),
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
            SCRIPT % {"prompts": PROMPTS.as_uri(), "ties": json.dumps(TIES, ensure_ascii=False)},
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode != 0 and "strip-types" in done.stderr:
        pytest.skip(f"this node cannot strip types: {done.stderr.strip()[:200]}")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_an_empty_sort_field_gives_the_default_and_a_number_stays_a_whole_number(results):
    assert results["numbers"] == [500, 500, 500, 500, 0, 0, 12, 12, 13, 500, 500, 500]


def test_the_display_order_is_the_backend_one(results):
    assert results["order"] == [3, 4, 5, 2]


def test_ties_break_on_the_screen_exactly_as_on_the_backend(results):
    """A move is named by its neighbour on the screen and placed by the backend's row: the two
    orders must agree on every tie, whatever the titles are made of."""
    backend = sorted(TIES, key=lambda row: display_key(SimpleNamespace(**row)))

    assert results["ties"] == [row["id"] for row in backend]


def test_the_chat_choices_follow_the_library_screen_with_group_and_code_under_the_title(results):
    assert results["choices"] == [
        {"title": "Pirate", "subtitle": "Roles · pirate", "value": "pirate"},
        {"title": "Poet", "subtitle": "Roles · poet", "value": "poet"},
        {"title": "Flux", "subtitle": "Models · flux", "value": "flux"},
        {"title": "SDXL", "subtitle": "Models · sdxl", "value": "sdxl"},
        {"title": "Stray", "subtitle": "stray", "value": "stray"},
    ]
