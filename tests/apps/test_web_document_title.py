"""The tab title has one writer: the router guard.

Every routed page lives in the global ``KeepAlive`` of ``App.vue``. A page that wrote
``document.title`` itself would leave its title on the next page, and a page left in the cache
would retitle the page in front when its record updates in the background. So a page names its
subject through ``usePageTitle`` (``composables/usePageTitle.ts``), which speaks only while the
page is on screen, and the guard (``router/guards.ts``) composes every tab from that or from the
route's ``meta.title``.

A page of a record with a name names its tab after the record: a person keeps a dozen or two tabs
open across several projects, and "Task", "Note" or "Research" on each of them tells none apart.

Sources are read as text, as in the neighbouring ``test_web_*`` checks: no build, hence ``pure``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.pure

WEB_SRC = Path(__file__).resolve().parents[2] / "web" / "src"
GUARDS = WEB_SRC / "router" / "guards.ts"
RESEARCH_DETAIL_TITLE = WEB_SRC / "features" / "research" / "composables" / "useDetailTitle.ts"

# An assignment, not a comparison.
TITLE_WRITE = re.compile(r"document\.title\s*=(?!=)")

# Who may write the tab title, each with the reason.
WRITERS = {
    # Composes every tab: the page's subject or the route's title, then the app name.
    "router/guards.ts",
    # Names the saved PDF after the document, inside a hidden frame that is a document of its own.
    "components/PrintDocument.vue",
}

# Pages of a record that has a name.
NAMED_RECORD_PAGES = (
    "features/tasks/views/TaskView.vue",
    "features/tasks/views/TaskNoteView.vue",
    "features/handbook/views/HandbookEditorView.vue",
    "features/research/views/ResearchView.vue",
    "features/research/views/AreaView.vue",
    "features/research/views/QueryView.vue",
    "features/research/views/NoteView.vue",
    "features/research/views/SourceView.vue",
    "features/research/views/GroupView.vue",
)

# A call, not a mention. The pages of the research detail frame go through its shared helper.
TITLE_CALLS = ("usePageTitle(", "useDetailTitle(")

SOURCES = sorted(path for pattern in ("*.ts", "*.vue") for path in WEB_SRC.rglob(pattern))


def test_the_checks_see_the_tree() -> None:
    # A renamed folder would turn the check below into a pass over nothing.
    assert len(SOURCES) > 200


def test_only_the_guard_and_the_print_sheet_write_the_tab_title() -> None:
    writers = {
        path.relative_to(WEB_SRC).as_posix()
        for path in SOURCES
        if TITLE_WRITE.search(path.read_text(encoding="utf-8"))
    }
    assert writers == WRITERS, (
        "document.title is written outside the router guard — a page names its tab through "
        "usePageTitle, or its title stays on the next page"
    )


def test_the_guard_puts_the_page_subject_first() -> None:
    assert "pageTitle.value ??" in GUARDS.read_text(encoding="utf-8")


def test_the_research_frame_helper_names_the_tab() -> None:
    assert "usePageTitle(" in RESEARCH_DETAIL_TITLE.read_text(encoding="utf-8")


@pytest.mark.parametrize("rel", NAMED_RECORD_PAGES)
def test_a_named_record_page_names_its_tab(rel: str) -> None:
    text = (WEB_SRC / rel).read_text(encoding="utf-8")
    assert any(call in text for call in TITLE_CALLS), (
        f"{rel}: the tab shows the route's caption instead of the record's name"
    )
