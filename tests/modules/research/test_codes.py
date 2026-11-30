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
    """The words are a contract with every text that quotes a code: a group and a note of research
    carry the module's name, as ``TASK_GROUP@`` and ``TASK_NOTE@`` carry the tasks'."""
    assert (
        GROUP_CODE_PREFIX,
        RESEARCH_CODE_PREFIX,
        AREA_CODE_PREFIX,
        NOTE_CODE_PREFIX,
        SOURCE_QUERY_CODE_PREFIX,
        SOURCE_DOCUMENT_CODE_PREFIX,
    ) == ("RESEARCHGROUP", "RESEARCH", "AREA", "RESEARCHNOTE", "QUERY", "SOURCE")


def test_a_fresh_code_is_ten_upper_hex():
    assert re.fullmatch(rf"[0-9A-F]{{{CODE_LEN}}}", new_code())


def test_any_form_of_a_code_reaches_the_store_bare_and_upper_case():
    assert strip_prefix("area@3f1a9c0b2d") == "3F1A9C0B2D"
    assert bare_code("3f1a9c0b2d", AREA_CODE_PREFIX) == "3F1A9C0B2D"
    assert bare_code("AREA@3F1A9C0B2D", AREA_CODE_PREFIX) == "3F1A9C0B2D"
    assert bare_code("researchnote@3f1a9c0b2d", NOTE_CODE_PREFIX) == "3F1A9C0B2D"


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


def test_an_empty_code_stays_empty_and_an_empty_tail_is_refused():
    """An empty string is "no group"; ``RESEARCHGROUP@`` with nothing after it is a truncated code,
    and reading it as "no group" would silently take a research out of its group."""
    assert bare_code(None, GROUP_CODE_PREFIX) is None
    assert bare_code("", GROUP_CODE_PREFIX) == ""
    with pytest.raises(ValueError, match="holds no code after RESEARCHGROUP@"):
        bare_code("RESEARCHGROUP@", GROUP_CODE_PREFIX)


def test_the_type_word_is_read_in_any_case():
    assert code_prefix("researchgroup@x") == "RESEARCHGROUP"
    assert code_prefix("3F1A9C0B2D") == ""


def test_tagged_and_strip_prefix_are_inverse():
    assert tagged(AREA_CODE_PREFIX, "3F1A9C0B2D") == "AREA@3F1A9C0B2D"
    assert strip_prefix(tagged(AREA_CODE_PREFIX, "3F1A9C0B2D")) == "3F1A9C0B2D"
    assert tagged(AREA_CODE_PREFIX, None) is None


def test_the_prefix_is_added_only_in_json():
    class Row(BaseModel):
        code: prefixed(NOTE_CODE_PREFIX)

    row = Row(code="3F1A9C0B2D")

    assert row.model_dump() == {"code": "3F1A9C0B2D"}
    assert row.model_dump(mode="json") == {"code": "RESEARCHNOTE@3F1A9C0B2D"}
