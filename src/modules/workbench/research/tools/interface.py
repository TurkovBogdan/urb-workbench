"""The display tool — open the page of a research code in the user's browser.

The bridge from the agent to the person's eyes: a code becomes the address of a page of the app and
opens in the local browser. The app is local and the backend serves the built SPA itself, so the
address is built from ``server_host`` / ``server_port`` — the base url the stdio shim opens.

The page is picked by the type word, and the paths are the ones the code's own module gives its
previews (``research.lookup``, ``web_search.service``) — a pill in a body and this tool lead to
the same place. The code goes into the path canonical, with its type word: a group's page and a
research's share a segment, and only the word tells them apart. A retired word of web_search
(``SEARCH@``, ``PAGE@``) is read as its current one. No row is read: the page itself tells the
person when there is nothing to show.
"""

from __future__ import annotations

import asyncio
import webbrowser
from typing import TYPE_CHECKING

from src.core.config import get_config
from src.modules.research import lookup as research_lookup
from src.modules.research.codes import code_prefix, strip_prefix
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    GROUP_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_QUERY_CODE_PREFIX,
)
from src.modules.web_search import service as web_search

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP

# The order is the order the refusal lists the types in.
_PAGE_OF = {
    RESEARCH_CODE_PREFIX: research_lookup.research_page,
    AREA_CODE_PREFIX: research_lookup.area_page,
    NOTE_CODE_PREFIX: research_lookup.note_page,
    SOURCE_QUERY_CODE_PREFIX: research_lookup.query_page,
    SOURCE_DOCUMENT_CODE_PREFIX: research_lookup.source_page,
    GROUP_CODE_PREFIX: research_lookup.group_page,
    web_search.SEARCH_CODE_PREFIX: web_search.search_path,
    web_search.PAGE_CODE_PREFIX: web_search.page_path,
}


def _page_path(code: str) -> str:
    """A code → the path of its page; a type without one is a refusal."""
    word = code_prefix(code)
    page_of = _PAGE_OF.get(web_search.LEGACY_CODE_PREFIXES.get(word, word))
    if page_of is None:
        raise ValueError(f"code must be a {' / '.join(f'{prefix}@' for prefix in _PAGE_OF)} code.")
    return page_of(strip_prefix(code) or "")


def _app_url(path: str) -> str:
    config = get_config()
    host = config.server_host if config.server_host not in ("", "0.0.0.0") else "127.0.0.1"
    return f"http://{host}:{config.server_port}{path}"


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def interface_open(code: str) -> str:
        """Open the page for any code in the user's browser and return its address.

        This is how you SHOW something instead of describing it — hand the user the actual
        research, area, note, search or source on screen. Use it when the user asks to see or
        open something, and after you finish a piece of work worth looking at. Returning the
        address also lets you paste it into the chat.

        Opening a page is a visible action on the user's machine: do it when it was asked for or
        clearly helps, not after every call. If there is no browser to open (a headless host),
        the call fails with the address in the message — pass that address to the user instead.

        Args:
            code: Any entity code — RESEARCH@ / AREA@ / RESEARCHNOTE@ / QUERY@ / SOURCE@ /
                RESEARCHGROUP@ (a research entity) or WEB_SEARCH@ / WEB_PAGE@ (a web search run
                or a fetched page).
        """
        url = _app_url(_page_path(code))
        # Launching a browser is a synchronous call of unknown duration (process spawn, cold
        # start): run it in a thread so it does not hold the server's event loop.
        if not await asyncio.to_thread(webbrowser.open, url):
            raise ValueError(f"No browser to open on this host — give the user {url} instead.")
        return url


__all__ = ["register"]
