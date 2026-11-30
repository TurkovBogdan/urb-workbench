"""Reading an incoming code by its type word — what the shared tools dispatch on.

``delete``, ``interface_open`` and ``content_*`` take a code of any type and pick the handler by
its prefix. The type word is read here, for every module at once: a domain module's own
``code_prefix`` knows its own words, and dispatch across modules cannot rest on one of them.

**A word no module hands out names nothing.** ``TYPE_WORDS`` holds every type word of the
installation, and a code under any other word — a retired one, a typo — is answered as a code that
does not exist, the way a missing row is: the switch to new words is whole, and a refusal naming
the current word would keep the old one in use. A known word of another type is still a mixed-up
argument, refused naming both types.

A tool argument of ONE known type (``task_code``, ``group_code``) is parsed by the module that
owns the type (``tasks.codes.bare_code`` / ``workspace.codes.bare_code``): the person's HTTP API
parses the same codes with the same refusals, and the two must not drift. The tool passes the code
through ``known_code`` first: a domain module knows only its own words and the ones below it, and
takes any other for a foreign type. ``bare_code`` here is for a code whose type was just read off
it, whatever module it belongs to.
"""

from __future__ import annotations

from src.modules.handbook import constants as handbook
from src.modules.research import constants as research
from src.modules.tasks import constants as tasks
from src.modules.web_search import service as web_search
from src.modules.workspace import constants as workspace

# The form a file takes in a text to be shown as a picture; the code is the file's own.
IMAGE_CODE_PREFIX = "IMAGE"

# Every type word a module of this installation hands out — the words ``core_lookup`` answers for;
# ``tests/modules/workbench/test_codes.py`` holds the two equal.
TYPE_WORDS = frozenset(
    {
        workspace.WORKSPACE_CODE_PREFIX,
        tasks.GROUP_CODE_PREFIX,
        tasks.TASK_CODE_PREFIX,
        tasks.STAGE_CODE_PREFIX,
        tasks.JOURNAL_CODE_PREFIX,
        tasks.NOTE_CODE_PREFIX,
        handbook.HANDBOOK_CODE_PREFIX,
        tasks.FILE_CODE_PREFIX,
        IMAGE_CODE_PREFIX,
        web_search.SEARCH_CODE_PREFIX,
        web_search.PAGE_CODE_PREFIX,
        research.GROUP_CODE_PREFIX,
        research.RESEARCH_CODE_PREFIX,
        research.AREA_CODE_PREFIX,
        research.NOTE_CODE_PREFIX,
        research.SOURCE_QUERY_CODE_PREFIX,
        research.SOURCE_DOCUMENT_CODE_PREFIX,
    }
)


def code_prefix(value: str) -> str:
    """The type word of an incoming code (``TASK`` from ``task@<hash>``); ``""`` — bare.

    A word outside ``TYPE_WORDS`` is refused as a code that does not exist: every check and
    dispatch by type goes through here, so a retired code is answered alike on every shared tool.
    """
    if names_nothing(value):
        raise ValueError(f"{value} does not exist.")
    return _word(value)


def names_nothing(value: str) -> bool:
    """The code carries a type word no module of the installation hands out."""
    word = _word(value)
    return bool(word) and word not in TYPE_WORDS


def _word(value: str) -> str:
    return value.split("@", 1)[0].upper() if "@" in value else ""


def known_code(value: str | None) -> str | None:
    """``value`` as it came, once its type word is one of ``TYPE_WORDS``; a code under any other
    word is refused as a code that does not exist (``code_prefix``)."""
    if value:
        code_prefix(value)
    return value


def strip_prefix(value: str | None) -> str | None:
    """The bare hash of a code, upper case; idempotent on a bare code."""
    return value.rpartition("@")[2].upper() if value else value


def bare_code(value: str | None, prefix: str) -> str | None:
    """The bare code of a ``prefix`` entity; a foreign type or a truncated code is refused.

    The same contract as a domain module's ``bare_code``, over every module's type words — so a
    shared tool, having picked the handler by the prefix, refuses a ``TASK@`` with nothing after
    it in the same words a typed argument would.
    """
    if not value:
        return value
    actual = code_prefix(value)
    if actual and actual != prefix:
        raise ValueError(
            f"Code {value!r} is a {actual}@ reference, but a {prefix}@ code is expected here. "
            f"This is a wrong argument, not a missing row — pass the {prefix}@ code of the "
            "entity you mean (or its bare form)."
        )
    # An empty tail must not pass through: an empty code downstream means "none", and a
    # truncated code would silently turn into that.
    hash_part = value.partition("@")[2] if actual else value
    if not hash_part or "@" in hash_part:
        raise ValueError(
            f"{value!r} is not a {prefix}@ code — expected {prefix}@ followed by the code "
            "itself, exactly as a tool returned it. To clear the field, pass an empty string."
        )
    return hash_part.upper()


def tagged(prefix: str, value: str | None) -> str | None:
    """A bare code's presentation form (``TASK@<hash>``); ``None`` → ``None``."""
    return value if value is None else f"{prefix}@{value}"


__all__ = [
    "IMAGE_CODE_PREFIX",
    "TYPE_WORDS",
    "bare_code",
    "code_prefix",
    "known_code",
    "names_nothing",
    "strip_prefix",
    "tagged",
]
