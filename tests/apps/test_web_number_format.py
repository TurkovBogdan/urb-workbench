"""Numbers on screen are written the way the interface language writes them.

A count of thousands reads at a glance only grouped — «58 348» in Russian, «58,348» in English —
and a fraction takes the language's own separator, «0,83» against «0.83». The interface language
is ``useI18n().locale``: ``toLocaleString()`` without it follows the browser's language instead,
``toFixed`` follows no language at all, and a number interpolated as it is shows no grouping.

Read as text, hence ``pure``: the frontend has no test runner of its own.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.pure

WEB_SRC = Path(__file__).resolve().parents[2] / "web" / "src"
WEB_SEARCH = WEB_SRC / "features" / "web_search"
PAGINATION_BAR = WEB_SRC / "components" / "TablePaginationBar.vue"

# A formatter given no language, or ``undefined`` for one, takes the browser's.
_IN_THE_BROWSER_LANGUAGE = re.compile(
    r"(?:\.toLocaleString|\bIntl\.NumberFormat)\(\s*(?:\)|undefined\b)"
)
_FIXED_POINT = re.compile(r"\.toFixed\(")


def _sources(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*") if path.suffix in (".vue", ".ts"))


def _lines(paths: list[Path], pattern: re.Pattern[str]) -> list[str]:
    return [
        f"{path.relative_to(WEB_SRC).as_posix()}:{number}"
        for path in paths
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
    ]


def test_no_number_is_written_in_the_browser_s_language():
    assert _sources(WEB_SRC)
    assert not _lines(_sources(WEB_SRC), _IN_THE_BROWSER_LANGUAGE)


def test_web_search_writes_no_number_with_a_fixed_point():
    """A result's score, «0.83», kept the point in a Russian interface."""
    assert _sources(WEB_SEARCH)
    assert not _lines(_sources(WEB_SEARCH), _FIXED_POINT)


def test_the_list_footer_writes_its_numbers_in_the_interface_language():
    """«1–100 из 58348»: the footer of every list printed its range and its total as they are."""
    source = PAGINATION_BAR.read_text(encoding="utf-8")
    template = source.split("<template>", 1)[1]

    assert "toLocaleString(locale.value)" in source
    assert "{{ total }}" not in template
