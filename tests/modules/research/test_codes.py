"""Codes of the research entities: 10 hex in upper case, the type word only at the boundary."""

from __future__ import annotations

import re

import pytest
from pydantic import BaseModel

from src.modules.research.codes import bare_code, code_prefix, new_code, prefixed, strip_prefix, tagged
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    CODE_LEN,
    GROUP_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_QUERY_CODE_PREFIX,
)

pytestmark = pytest.mark.pure


def test_the_type_words_are_the_agreed_ones():
    """The words are a contract with every text that quotes a code: each names the research system
    before the entity, as ``TASK_GROUP@`` and ``TASK_NOTE@`` name the tasks', so no word is shared
    between modules of the installation."""
    assert (
        GROUP_CODE_PREFIX,
        RESEARCH_CODE_PREFIX,
        AREA_CODE_PREFIX,
        NOTE_CODE_PREFIX,
        SOURCE_QUERY_CODE_PREFIX,
        SOURCE_DOCUMENT_CODE_PREFIX,
    ) == (
        "RESEARCH_GROUP",
        "RESEARCH",
        "RESEARCH_AREA",
        "RESEARCH_NOTE",
        "RESEARCH_QUERY",
        "RESEARCH_SOURCE",
    )


def test_a_fresh_code_is_ten_upper_hex():
    assert re.fullmatch(rf"[0-9A-F]{{{CODE_LEN}}}", new_code())


def test_any_form_of_a_code_reaches_the_store_bare_and_upper_case():
    assert strip_prefix("research_area@3f1a9c0b2d") == "3F1A9C0B2D"
    assert bare_code("3f1a9c0b2d", AREA_CODE_PREFIX) == "3F1A9C0B2D"
    assert bare_code("RESEARCH_AREA@3F1A9C0B2D", AREA_CODE_PREFIX) == "3F1A9C0B2D"
    assert bare_code("research_note@3f1a9c0b2d", NOTE_CODE_PREFIX) == "3F1A9C0B2D"


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("TASK_GROUP@3F1A9C0B2D", RESEARCH_CODE_PREFIX),
        ("RESEARCH@3F1A9C0B2D", GROUP_CODE_PREFIX),
        ("TASK_NOTE@3F1A9C0B2D", NOTE_CODE_PREFIX),
        ("WEB_SEARCH@3F1A9C0B2D", SOURCE_QUERY_CODE_PREFIX),
        ("WEB_PAGE@3F1A9C0B2D", SOURCE_DOCUMENT_CODE_PREFIX),
    ],
)
def test_a_code_of_another_type_is_a_wrong_argument_naming_both_types(code, expected):
    """A code that differs by a word — a task group's ``TASK_GROUP@``, a task note's
    ``TASK_NOTE@``, a run's ``WEB_SEARCH@`` — is a mixed-up argument, not a missing row."""
    with pytest.raises(ValueError) as caught:
        bare_code(code, expected)

    assert f"{code.split('@')[0]}@" in str(caught.value) and f"{expected}@" in str(caught.value)


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("RESEARCHGROUP@3F1A9C0B2D", GROUP_CODE_PREFIX),
        ("AREA@3F1A9C0B2D", AREA_CODE_PREFIX),
        ("RESEARCHNOTE@3F1A9C0B2D", NOTE_CODE_PREFIX),
        ("QUERY@3F1A9C0B2D", SOURCE_QUERY_CODE_PREFIX),
        ("SOURCE@3F1A9C0B2D", SOURCE_DOCUMENT_CODE_PREFIX),
    ],
)
def test_a_retired_word_is_never_read_as_the_entity_it_named(code, expected):
    """The words before ``RESEARCH_`` are gone without a reading: the module knows only its own
    words, so a code under a retired one is refused as a word of another type — HTTP answers it 400 —
    and never reaches the row it once named."""
    word = code.split("@")[0]

    with pytest.raises(ValueError, match=f"names {word}@, while this argument takes {expected}@"):
        bare_code(code, expected)


def test_an_empty_code_stays_empty_and_an_empty_tail_is_refused():
    """An empty string is "no group"; ``RESEARCH_GROUP@`` with nothing after it is a truncated code,
    and reading it as "no group" would silently take a research out of its group."""
    assert bare_code(None, GROUP_CODE_PREFIX) is None
    assert bare_code("", GROUP_CODE_PREFIX) == ""
    with pytest.raises(ValueError, match="holds no code after RESEARCH_GROUP@"):
        bare_code("RESEARCH_GROUP@", GROUP_CODE_PREFIX)


def test_the_type_word_is_read_in_any_case():
    assert code_prefix("research_group@x") == "RESEARCH_GROUP"
    assert code_prefix("3F1A9C0B2D") == ""


def test_tagged_and_strip_prefix_are_inverse():
    assert tagged(AREA_CODE_PREFIX, "3F1A9C0B2D") == "RESEARCH_AREA@3F1A9C0B2D"
    assert strip_prefix(tagged(AREA_CODE_PREFIX, "3F1A9C0B2D")) == "3F1A9C0B2D"
    assert tagged(AREA_CODE_PREFIX, None) is None


def test_the_prefix_is_added_only_in_json():
    class Row(BaseModel):
        code: prefixed(NOTE_CODE_PREFIX)

    row = Row(code="3F1A9C0B2D")

    assert row.model_dump() == {"code": "3F1A9C0B2D"}
    assert row.model_dump(mode="json") == {"code": "RESEARCH_NOTE@3F1A9C0B2D"}
