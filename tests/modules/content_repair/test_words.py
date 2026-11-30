"""What an old reference reads as now: the map of codes decides between an old word's meanings, a
code the map does not hold stays, a 22-character code of urb-research keeps its first ten."""

from __future__ import annotations

import pytest

from src.modules.content_repair.code_map import CodeMap
from src.modules.content_repair.words import OLD_WORDS, resolve

pytestmark = pytest.mark.pure

CODE = "3F2A9C01B7"

MODULES = {
    "WORKSPACE": "workspace",
    "WEB_SEARCH": "web_search",
    "WEB_PAGE": "web_search",
    "TASK_GROUP": "tasks",
    "TASK": "tasks",
    "TASK_STAGE": "tasks",
    "TASK_JOURNAL": "tasks",
    "TASK_NOTE": "tasks",
    "HANDBOOK": "handbook",
    "FILE": "core_storage",
    "RESEARCH_GROUP": "research",
    "RESEARCH": "research",
    "RESEARCH_AREA": "research",
    "RESEARCH_QUERY": "research",
    "RESEARCH_SOURCE": "research",
    "RESEARCH_NOTE": "research",
}


def _map(**holders: str | tuple[str, ...]) -> CodeMap:
    """A map of ``code=word`` or ``code=(word, word)``."""
    return CodeMap(
        holders={
            code: frozenset((words,) if isinstance(words, str) else words)
            for code, words in holders.items()
        },
        modules=MODULES,
    )


def _resolve(word: str, code: str, code_map: CodeMap, *, home: str = "tasks") -> str | None:
    return resolve(word, code, home=home, code_map=code_map)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("GROUP", "TASK_GROUP"),
        ("TASKGROUP", "TASK_GROUP"),
        ("STAGE", "TASK_STAGE"),
        ("JOURNAL", "TASK_JOURNAL"),
        ("NOTE", "TASK_NOTE"),
        ("CODEX", "HANDBOOK"),
        ("SEARCH", "WEB_SEARCH"),
        ("PAGE", "WEB_PAGE"),
        ("RESEARCHGROUP", "RESEARCH_GROUP"),
        ("AREA", "RESEARCH_AREA"),
        ("QUERY", "RESEARCH_QUERY"),
        ("SOURCE", "RESEARCH_SOURCE"),
        ("RESEARCHNOTE", "RESEARCH_NOTE"),
    ],
)
def test_an_old_word_reads_as_the_entity_the_map_holds(old, new):
    assert _resolve(old, CODE, _map(**{CODE: new})) == f"{new}@{CODE}"


def test_every_old_word_is_in_the_reference():
    assert {old.word for old in OLD_WORDS} == {
        "GROUP",
        "TASKGROUP",
        "STAGE",
        "JOURNAL",
        "NOTE",
        "CODEX",
        "SEARCH",
        "PAGE",
        "RESEARCHGROUP",
        "AREA",
        "QUERY",
        "SOURCE",
        "RESEARCHNOTE",
    }


@pytest.mark.parametrize("old", [old.word for old in OLD_WORDS])
def test_a_code_the_map_does_not_hold_stays(old):
    assert _resolve(old, CODE, _map(**{"0000000000": "TASK_NOTE"})) is None


@pytest.mark.parametrize("holder", ["TASK_NOTE", "TASK_JOURNAL", "RESEARCH_NOTE"])
def test_note_reads_as_the_note_or_the_journal_entry_the_map_holds(holder):
    """``NOTE@`` was a journal entry's word before it was a task note's; in urb-research — a
    research note's."""
    assert _resolve("NOTE", CODE, _map(**{CODE: holder})) == f"{holder}@{CODE}"


@pytest.mark.parametrize("holder", ["TASK_GROUP", "RESEARCH_GROUP"])
def test_group_reads_as_the_group_the_map_holds(holder):
    assert _resolve("GROUP", CODE, _map(**{CODE: holder})) == f"{holder}@{CODE}"


@pytest.mark.parametrize("holder", ["TASK", "WORKSPACE", "HANDBOOK", "FILE", "RESEARCH"])
def test_a_code_of_an_entity_the_word_never_meant_stays(holder):
    """A hash that lies in another table is not what the old word named."""
    assert _resolve("NOTE", CODE, _map(**{CODE: holder})) is None


@pytest.mark.parametrize(
    ("home", "expected"),
    [("tasks", f"TASK_NOTE@{CODE}"), ("research", f"RESEARCH_NOTE@{CODE}"), ("handbook", None)],
)
def test_two_meanings_held_go_to_the_text_s_own_module(home, expected):
    code_map = _map(**{CODE: ("TASK_NOTE", "RESEARCH_NOTE")})

    assert _resolve("NOTE", CODE, code_map, home=home) == expected


def test_two_meanings_of_one_module_stay():
    """A note and a journal entry under one hash: nothing tells them apart."""
    code_map = _map(**{CODE: ("TASK_NOTE", "TASK_JOURNAL")})

    assert _resolve("NOTE", CODE, code_map) is None


@pytest.mark.parametrize(("old", "new"), [("SEARCH", "WEB_SEARCH"), ("PAGE", "WEB_PAGE")])
def test_a_22_character_code_of_urb_research_keeps_its_first_ten(old, new):
    long_code = "a1b2c3d4e5" + "f6a7b8c9d0e1"

    assert _resolve(old, long_code, _map(A1B2C3D4E5=new)) == f"{new}@A1B2C3D4E5"


@pytest.mark.parametrize("old", ["SEARCH", "PAGE"])
def test_a_22_character_code_whose_first_ten_the_map_lacks_stays(old):
    assert _resolve(old, "A1B2C3D4E5F6A7B8C9D0E1", _map(**{CODE: "WEB_SEARCH"})) is None


@pytest.mark.parametrize("old", ["NOTE", "CODEX", "SOURCE", "AREA", "JOURNAL"])
def test_a_22_character_code_of_another_word_stays(old):
    long_code = CODE + "0" * 12

    assert _resolve(old, long_code, _map(**{CODE: "TASK_NOTE"})) is None


@pytest.mark.parametrize("code", ["3F2A9C01B", "3F2A9C01B70", "3F2A9C01B7ABC", "3F"])
def test_a_code_of_another_length_stays(code):
    """Bodies quote half-typed codes (``CODEX@3F``) and longer runs; none of them is a code."""
    code_map = _map(**{code.upper(): "TASK_NOTE", CODE: "TASK_NOTE"})

    assert _resolve("NOTE", code, code_map) is None


def test_a_lower_case_reference_is_written_upper_case():
    assert _resolve("note", CODE.lower(), _map(**{CODE: "TASK_NOTE"})) == f"TASK_NOTE@{CODE}"


def test_a_current_word_is_not_resolved():
    assert _resolve("TASK_NOTE", CODE, _map(**{CODE: "TASK_NOTE"})) is None


def test_an_empty_map_changes_nothing():
    """An installation without researches yet holds none of their codes: their references wait."""
    empty = CodeMap(holders={}, modules={})

    assert all(_resolve(old.word, CODE, empty) is None for old in OLD_WORDS)
