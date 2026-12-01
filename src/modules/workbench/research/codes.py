"""Codes as the research server reads them: the installation's vocabulary first, then the domain.

A word no module of the installation hands out names nothing and is answered as a code that does
not exist (``workbench.codes``) — the retired words of the web search and of the tasks included. A
known word is parsed by ``research.codes``, which refuses a foreign type naming both types. Every
tool of the server reads its codes through here.
"""

from __future__ import annotations

from src.modules.research import codes as research_codes
from src.modules.research.codes import strip_prefix, tagged
from src.modules.workbench.codes import known_code, names_nothing


def code_prefix(value: str) -> str:
    """The type word of a code (``RESEARCH_AREA`` from ``research_area@<hash>``); ``""`` — bare. A
    word no module hands out is refused as a code that does not exist."""
    return research_codes.code_prefix(known_code(value) or "")


def bare_code(value: str | None, prefix: str) -> str | None:
    """The bare code of a ``prefix`` entity; a word no module hands out is refused first, a known
    word of another type next, naming both."""
    return research_codes.bare_code(known_code(value), prefix)


__all__ = ["bare_code", "code_prefix", "names_nothing", "strip_prefix", "tagged"]
