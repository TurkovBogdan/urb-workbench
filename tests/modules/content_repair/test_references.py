"""Finding references to old words in a text: whole words only, in any case, the hash taken whole,
one pass."""

from __future__ import annotations

import pytest

from src.modules.content_repair import runs
from src.modules.content_repair.references import reference_pattern, rewrite
from src.modules.content_repair.words import OLD_WORDS

pytestmark = pytest.mark.pure

PATTERN = reference_pattern(old.word for old in OLD_WORDS)


def _found(text: str) -> list[tuple[str, str]]:
    return [(match.group(1), match.group(2)) for match in PATTERN.finditer(text)]


@pytest.mark.parametrize("word", [old.word for old in OLD_WORDS])
def test_every_old_word_is_found(word):
    assert _found(f"see {word}@3F2A9C01B7.") == [(word, "3F2A9C01B7")]


@pytest.mark.parametrize(
    "text",
    [
        "TASK_NOTE@3F2A9C01B7",
        "TASK_GROUP@3F2A9C01B7",
        "TASK_STAGE@3F2A9C01B7",
        "TASK_JOURNAL@3F2A9C01B7",
        "HANDBOOK@3F2A9C01B7",
        "WEB_SEARCH@3F2A9C01B7",
        "WEB_PAGE@3F2A9C01B7",
        "RESEARCH_GROUP@3F2A9C01B7",
        "RESEARCH_AREA@3F2A9C01B7",
        "RESEARCH_QUERY@3F2A9C01B7",
        "RESEARCH_SOURCE@3F2A9C01B7",
        "RESEARCH_NOTE@3F2A9C01B7",
        "TASK@3F2A9C01B7",
        "WORKSPACE@3F2A9C01B7",
        "FILE@3F2A9C01B7",
        "IMAGE@3F2A9C01B7",
    ],
)
def test_a_current_word_is_not_an_old_one(text):
    """A current word that ends in an old one is read whole — its tail is not taken."""
    assert _found(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "SUBTASK@3F2A9C01B7",
        "SUBNOTE@3F2A9C01B7",
        "1NOTE@3F2A9C01B7",
        "заметкаNOTE@3F2A9C01B7",
        "MY_NOTE@3F2A9C01B7",
    ],
)
def test_a_word_glued_to_another_is_not_a_reference(text):
    assert _found(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "NOTE@3F2A9C01B7",
        "`NOTE@3F2A9C01B7`",
        "(NOTE@3F2A9C01B7)",
        "«NOTE@3F2A9C01B7»",
        "**NOTE@3F2A9C01B7**",
        "_NOTE@3F2A9C01B7_",
        "__NOTE@3F2A9C01B7__",
        "/tasks/task/TASK@0000000001/note/NOTE@3F2A9C01B7",
        "line\nNOTE@3F2A9C01B7",
        "заметка NOTE@3F2A9C01B7",
    ],
)
def test_a_reference_is_found_between_punctuation_and_markup(text):
    assert _found(text) == [("NOTE", "3F2A9C01B7")]


def test_the_longer_word_wins():
    """``TASKGROUP@`` is its own old word, not ``GROUP@`` after a ``TASK``."""
    assert _found("TASKGROUP@3F2A9C01B7 RESEARCHGROUP@3F2A9C01B8 RESEARCHNOTE@3F2A9C01B9") == [
        ("TASKGROUP", "3F2A9C01B7"),
        ("RESEARCHGROUP", "3F2A9C01B8"),
        ("RESEARCHNOTE", "3F2A9C01B9"),
    ]


def test_the_word_and_the_hash_are_found_in_any_case():
    assert _found("note@3f2a9c01b7 Note@3F2a9C01b7") == [
        ("note", "3f2a9c01b7"),
        ("Note", "3F2a9C01b7"),
    ]


@pytest.mark.parametrize("code", ["3F2A9C01B", "3F2A9C01B7A", "3F2A9C01B7ABC", "0" * 22])
def test_the_hash_is_taken_whole(code):
    """How long a hash is decides what it is — the resolver's call, so it gets all of it."""
    assert _found(f"NOTE@{code} and on") == [("NOTE", code)]


def test_the_hash_ends_at_the_first_character_that_is_not_hex():
    assert _found("NOTE@3F2A9C01B7xyz") == [("NOTE", "3F2A9C01B7")]


def test_rewrite_counts_what_it_changed_and_keeps_the_rest():
    def resolver(word: str, code: str) -> str | None:
        return f"TASK_NOTE@{code}" if code == "3F2A9C01B7" else None

    text, count = rewrite("NOTE@3F2A9C01B7 and NOTE@0000000000", PATTERN, resolver)

    assert text == "TASK_NOTE@3F2A9C01B7 and NOTE@0000000000"
    assert count == 1


def test_a_replacement_equal_to_the_reference_is_not_counted():
    text, count = rewrite("NOTE@3F2A9C01B7", PATTERN, lambda word, code: f"{word}@{code}")

    assert (text, count) == ("NOTE@3F2A9C01B7", 0)


def test_rewrite_is_one_pass():
    """A replacement is not looked at again: an answer that is itself an old word stays as given."""
    text, count = rewrite("NOTE@3F2A9C01B7", PATTERN, lambda word, code: f"CODEX@{code}")

    assert (text, count) == ("CODEX@3F2A9C01B7", 1)


def test_a_run_reads_the_old_words_and_every_word_the_installation_answers_for():
    """A current word is read too — its long code is shortened; a code of another service is not
    a reference here."""
    pattern = runs.references_read()
    text = (
        "TASK_NOTE@3F2A9C01B7 RESEARCH@3f2a9c01b70123456789ab NOTE@3F2A9C01B7 "
        "IMAGE@3F2A9C01B7 MAIL@CE747AFC74714B881822DC SUBTASK@3F2A9C01B7"
    )

    assert [match.group(1) for match in pattern.finditer(text)] == [
        "TASK_NOTE",
        "RESEARCH",
        "NOTE",
        "IMAGE",
    ]


def test_a_rewritten_text_holds_no_old_word():
    """The current words are not found again — a second run finds nothing to change."""
    rewritten = " ".join(
        f"{prefix}@3F2A9C01B7"
        for prefix in ("TASK_NOTE", "TASK_JOURNAL", "TASK_GROUP", "WEB_SEARCH", "RESEARCH_SOURCE")
    )

    assert _found(rewritten) == []
