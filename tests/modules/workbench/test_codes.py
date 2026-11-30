"""The type words of the agent surface: the installation's vocabulary and what lies outside it.

The vocabulary is ``core_lookup``'s registry — every word a module of the installation registers
from ``configure()``; the harness fills it the way the app does (``code_words``). A code under any
other word — a retired one, a typo — names nothing and is answered as a code that does not exist,
with no hint of a current word. A registered word of another type is a mixed-up argument, refused
naming both types. The registry is asked on every call: a word registered after the modules were
imported counts at once, and with nothing registered no word is known.
"""

from __future__ import annotations

import re

import pytest

from src.modules.core_lookup import registry
from src.modules.core_lookup.registry import LookupType, Miss, register_type, registered_types
from src.modules.workbench.codes import bare_code, code_prefix, known_code, names_nothing

pytestmark = pytest.mark.pure

BARE = "A" * 10


async def _no_preview(codes, filters):
    return {code: Miss.NOT_FOUND for code in codes}


def test_every_word_the_assembled_app_registers_is_known():
    words = [kind.prefix for kind in registered_types()]
    # A word of each module that registers some: the vocabulary is the app's, not an empty one.
    one_per_module = {"WORKSPACE", "WEB_PAGE", "TASK_NOTE", "HANDBOOK", "RESEARCH_SOURCE", "IMAGE"}

    assert one_per_module <= set(words)
    for word in words:
        code = f"{word}@{BARE}"
        assert not names_nothing(code), word
        assert code_prefix(code) == word
        assert known_code(code) == code


def test_a_registered_word_of_another_type_is_a_mixed_up_argument():
    for word in (kind.prefix for kind in registered_types()):
        expected = "HANDBOOK" if word == "TASK" else "TASK"
        code = f"{word}@{BARE}"
        refusal = (
            rf"^Code {re.escape(repr(code))} is a {word}@ reference, but a {expected}@ code is "
            r"expected here\. This is a wrong argument, not a missing row"
        )

        with pytest.raises(ValueError, match=refusal):
            bare_code(code, expected)


def test_a_word_registered_after_the_app_was_built_is_known_at_once():
    code = f"widget@{BARE}"
    assert names_nothing(code)

    register_type(LookupType("WIDGET", _no_preview))

    assert code_prefix(code) == "WIDGET"
    assert known_code(code) == code
    assert bare_code(code, "WIDGET") == BARE


def test_with_nothing_registered_no_word_is_known(monkeypatch):
    """Before the modules are configured the vocabulary is empty: no list to fall back on."""
    monkeypatch.setattr(registry, "_BY_WORD", {})
    code = f"TASK@{BARE}"

    with pytest.raises(ValueError, match=rf"^{code} does not exist\.$"):
        known_code(code)
    assert known_code(BARE) == BARE


@pytest.mark.parametrize("word", ["TASK", "task_note", "Web_Page", "IMAGE", "Research_Group"])
def test_a_word_of_the_installation_is_read_in_any_case(word):
    code = f"{word}@{BARE}"

    assert code_prefix(code) == word.upper()
    assert known_code(code) == code


@pytest.mark.parametrize(
    "code",
    [
        f"TASKGROUP@{BARE}",
        f"GROUP@{BARE}",
        f"STAGE@{BARE}",
        f"JOURNAL@{BARE}",
        f"note@{BARE}",
        f"SEARCH@{BARE}",
        f"PAGE@{BARE}",
        f"codex@{BARE}",
        f"RESEARCHGROUP@{BARE}",
        f"area@{BARE}",
        f"RESEARCHNOTE@{BARE}",
        f"QUERY@{BARE}",
        f"SOURCE@{BARE}",
        f"WIDGET@{BARE}",
    ],
)
def test_a_word_outside_the_vocabulary_names_nothing(code):
    for read in (code_prefix, known_code, lambda value: bare_code(value, "TASK")):
        with pytest.raises(ValueError, match=rf"^{code} does not exist\.$"):
            read(code)


@pytest.mark.parametrize("value", [BARE, "", None, "python/test", f"@{BARE}"])
def test_a_value_with_no_word_is_left_to_the_tool(value):
    """A bare code, an empty argument and a handbook path carry no word to judge."""
    assert known_code(value) == value
