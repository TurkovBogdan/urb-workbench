"""research server: ``interface_open`` — a code of any research type → its page, opened in the browser.

``webbrowser.open`` is replaced: the test checks that exactly the address answered was opened. The
paths are the ones the codes' own modules give their previews, so a pill in a body and this tool
lead to the same page.
"""

from __future__ import annotations

import pytest
from fastmcp.exceptions import ToolError

from src.modules.workbench.research.tools import interface

pytestmark = pytest.mark.db


@pytest.fixture
def opened(monkeypatch):
    """The addresses the tool tried to open in the browser."""
    urls: list[str] = []

    def _open(url: str) -> bool:
        urls.append(url)
        return True

    monkeypatch.setattr(interface.webbrowser, "open", _open)
    return urls


@pytest.mark.parametrize(
    ("code", "path"),
    [
        ("RESEARCH@ABC0000001", "/research/researches/RESEARCH@ABC0000001"),
        ("RESEARCHGROUP@ABC0000002", "/research/researches/RESEARCHGROUP@ABC0000002"),
        ("AREA@ABC0000003", "/research/areas/AREA@ABC0000003"),
        ("RESEARCHNOTE@ABC0000004", "/research/notes/RESEARCHNOTE@ABC0000004"),
        ("QUERY@ABC0000005", "/research/queries/QUERY@ABC0000005"),
        ("SOURCE@ABC0000006", "/research/sources/SOURCE@ABC0000006"),
        ("WEB_SEARCH@ABC0000007", "/web-search/searches/WEB_SEARCH@ABC0000007"),
        ("WEB_PAGE@ABC0000008", "/web-search/pages/WEB_PAGE@ABC0000008"),
    ],
)
async def test_every_code_type_opens_its_page(call, opened, code, path):
    url = (await call("interface_open", code=code))["result"]

    assert url.startswith("http://") and url.endswith(path)
    assert opened == [url]


@pytest.mark.parametrize(
    ("code", "path"),
    [
        ("SEARCH@ABC0000012", "/web-search/searches/WEB_SEARCH@ABC0000012"),
        ("page@abc0000013", "/web-search/pages/WEB_PAGE@ABC0000013"),
    ],
)
async def test_a_retired_word_of_web_search_opens_the_page_under_its_current_word(call, opened, code, path):
    """Bodies written before the rename hold ``SEARCH@`` and ``PAGE@``: they still lead to the
    page, and the address carries the word the interface's router knows."""
    url = (await call("interface_open", code=code))["result"]

    assert url.endswith(path)
    assert opened == [url]


async def test_the_code_goes_into_the_path_canonical(call, opened):
    """A group's page and a research's share a segment, and only the upper-case word tells them
    apart to the interface's router."""
    url = (await call("interface_open", code="researchgroup@abc0000002"))["result"]

    assert url.endswith("/research/researches/RESEARCHGROUP@ABC0000002")


async def test_the_address_is_built_without_looking_the_entity_up(call, opened):
    """The page itself tells the person there is nothing to show; a code in the trash opens as a
    live one does — the person may restore it there."""
    research = (await call("research_create", title="R"))["code"]
    await call("delete", code=research)

    url = (await call("interface_open", code=research))["result"]

    assert url.endswith(f"/research/researches/{research}")
    assert opened == [url]


async def test_a_host_with_no_browser_is_refused_with_the_address(call, monkeypatch):
    monkeypatch.setattr(interface.webbrowser, "open", lambda url: False)

    with pytest.raises(ToolError, match="No browser to open on this host — give the user http://"):
        await call("interface_open", code="RESEARCH@ABC0000011")


@pytest.mark.parametrize("code", ["ABC0000009", "WIDGET@ABC0000010", "TASK@ABC0000010", "GROUP@ABC0000010"])
async def test_a_code_without_a_page_here_is_refused_and_nothing_opens(call, opened, code):
    with pytest.raises(ToolError, match="RESEARCH@ / AREA@ / RESEARCHNOTE@"):
        await call("interface_open", code=code)

    assert opened == []
