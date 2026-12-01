"""Numbers on screen are written the way the interface language writes them.

A count of thousands reads at a glance only grouped — «58 348» in Russian, «58,348» in English —
and a fraction takes the language's own separator, «0,83» against «0.83». The interface language
is ``useI18n().locale``: ``toLocaleString()`` without it follows the browser's language instead, a
language tag of the file's own follows that tag, ``toFixed`` follows no language at all, and a
number interpolated as it is shows no grouping.

Read as text, hence ``pure``: the frontend has no test runner of its own.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.pure

WEB_SRC = Path(__file__).resolve().parents[2] / "web" / "src"
WEB_SEARCH = WEB_SRC / "features" / "web_search"
RESEARCHES_LIST = WEB_SRC / "features" / "research" / "components" / "ResearchesList.vue"
# The design system's stand shows its samples the way the sample is written, in its own language.
DESIGN_SYSTEM = WEB_SRC / "views" / "design-system"
IN_THE_INTERFACE_LANGUAGE = "toLocaleString(locale.value)"

# A formatter given no language, or ``undefined`` for one, takes the browser's.
_IN_THE_BROWSER_LANGUAGE = re.compile(
    r"(?:\.toLocaleString|\bIntl\.NumberFormat)\(\s*(?:\)|undefined\b)"
)
# A formatter given a language tag of its own, even one picked by the interface language.
_IN_A_LANGUAGE_OF_ITS_OWN = re.compile(
    r"(?:\.toLocaleString|\bIntl\.NumberFormat)\([^,)]*['\"][a-z]{2}(?:-[A-Z]{2})?['\"]"
)
_FIXED_POINT = re.compile(r"\.toFixed\(")
# A count of a research the registry's columns print: areas, searches, sources and their review.
_A_RESEARCH_COUNT_AS_IT_IS = re.compile(r"\{\{\s*item\.\w+_(?:count|kept|filtered|error)\s*\}\}")
# The interface language as a template reads it, unwrapped, or as a script does, through ``.value``;
# ``vue-tsc`` refuses the other way round in each.
_IN_THE_INTERFACE_LANGUAGE_ANYWHERE = re.compile(r"\.toLocaleString\(locale(?:\.value)?\)")

# A shared component and how it printed its number as it is — on every page that shows it.
_SHARED_COUNTERS = {
    "components/TablePaginationBar.vue": "{{ total }}",
    "components/SectionHeader.vue": "{{ count }}",
    "components/SectionNav.vue": "{{ section.count }}",
    "components/CounterButton.vue": "{{ props.count }}",
    "components/EntityRowList.vue": "{{ counter.count }}",
    "components/FileCards.vue": "{{ items.length }}",
}
# A text a count goes into — its key, or the start of a key built in place — and the file that fills it.
_COUNTS_IN_TEXT = {
    "research.research.detail.found": "features/research/views/ResearchView.vue",
    "research.area.detail.found": "features/research/views/AreaView.vue",
    "research.note.detail.found": "features/research/views/NoteView.vue",
    "research.source.detail.found": "features/research/views/SourceView.vue",
    "research.research.delete.along.": "features/research/components/ResearchDeleteDialog.vue",
    "research.doc.bulk.summary": "features/research/components/SourcesRefetchDialog.vue",
    "research.doc.bulk.progress": "features/research/components/SourcesRefetchDialog.vue",
    "research.doc.bulk.fetched": "features/research/components/SourcesRefetchDialog.vue",
    "research.doc.bulk.failed": "features/research/components/SourcesRefetchDialog.vue",
    "research.doc.bulk.shared": "features/research/components/SourcesRefetchDialog.vue",
    "handbook.filter.total": "features/handbook/components/HandbookFilters.vue",
}


def _sources(root: Path) -> list[Path]:
    return sorted(path for path in root.rglob("*") if path.suffix in (".vue", ".ts"))


def _lines(paths: list[Path], pattern: re.Pattern[str]) -> list[str]:
    return [
        f"{path.relative_to(WEB_SRC).as_posix()}:{number}"
        for path in paths
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
    ]


def _template(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("<template>", 1)[1]


def test_no_number_is_written_in_the_browser_s_language():
    assert _sources(WEB_SRC)
    assert not _lines(_sources(WEB_SRC), _IN_THE_BROWSER_LANGUAGE)


def test_no_number_is_written_in_a_language_of_its_own():
    """The scheduler's page picked «ru-RU» or «en-US» by the interface language: an interface in a
    third language would get English digits."""
    screens = [path for path in _sources(WEB_SRC) if not path.is_relative_to(DESIGN_SYSTEM)]

    assert screens
    assert not _lines(screens, _IN_A_LANGUAGE_OF_ITS_OWN)


def test_web_search_writes_no_number_with_a_fixed_point():
    """A result's score, «0.83», kept the point in a Russian interface."""
    assert _sources(WEB_SEARCH)
    assert not _lines(_sources(WEB_SEARCH), _FIXED_POINT)


@pytest.mark.parametrize(("component", "as_it_is"), _SHARED_COUNTERS.items())
def test_a_shared_counter_writes_its_number_in_the_interface_language(component: str, as_it_is: str):
    """«1–100 из 58348» under every list, «Источники 2614» over a research's section."""
    path = WEB_SRC / component

    assert IN_THE_INTERFACE_LANGUAGE in path.read_text(encoding="utf-8")
    assert as_it_is not in _template(path)


def test_the_researches_list_writes_its_counts_in_the_interface_language():
    """A research of 2614 sources: the registry's columns printed its counts as they are."""
    assert IN_THE_INTERFACE_LANGUAGE in RESEARCHES_LIST.read_text(encoding="utf-8")
    assert not _A_RESEARCH_COUNT_AS_IT_IS.findall(_template(RESEARCHES_LIST))


@pytest.mark.parametrize(("key", "source"), _COUNTS_IN_TEXT.items())
def test_a_count_goes_into_its_text_in_the_interface_language(key: str, source: str):
    """«Найдено элементов: 2496»: a count put into a text as it is gets no grouping there either."""
    text = (WEB_SRC / source).read_text(encoding="utf-8")
    call = re.search(rf"\bt\(\s*[`']{re.escape(key)}[^,]*,\s*\{{(?P<named>[^}}]*)\}}", text)

    assert call
    values = [part.split(":", 1)[1] for part in call["named"].split(",") if part.strip()]
    assert values
    assert all(_IN_THE_INTERFACE_LANGUAGE_ANYWHERE.search(value) for value in values)
