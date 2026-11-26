"""Codes of runs and pages: 10 hex in upper case, the prefix only at the boundary."""

from __future__ import annotations

import re

import pytest
from pydantic import BaseModel

from src.modules.content_search.codes import bare_code, new_code, prefixed, strip_prefix
from src.modules.content_search.constants import CODE_LEN, PAGE_CODE_PREFIX, SEARCH_CODE_PREFIX


@pytest.mark.pure
def test_a_fresh_code_is_ten_upper_hex():
    assert re.fullmatch(rf"[0-9A-F]{{{CODE_LEN}}}", new_code())


@pytest.mark.pure
def test_any_form_of_a_code_reaches_the_store_bare_and_upper_case():
    assert strip_prefix("page@3f1a9c0b2d") == "3F1A9C0B2D"
    assert bare_code("3f1a9c0b2d", PAGE_CODE_PREFIX) == "3F1A9C0B2D"
    assert bare_code("PAGE@3F1A9C0B2D", PAGE_CODE_PREFIX) == "3F1A9C0B2D"


@pytest.mark.pure
def test_a_code_of_the_other_type_is_a_wrong_argument_naming_both_types():
    with pytest.raises(ValueError) as caught:
        bare_code("SEARCH@3F1A9C0B2D", PAGE_CODE_PREFIX)

    assert "SEARCH@" in str(caught.value) and "PAGE@" in str(caught.value)


@pytest.mark.pure
def test_the_prefix_is_added_only_in_json():
    class Row(BaseModel):
        code: prefixed(SEARCH_CODE_PREFIX)

    row = Row(code="3F1A9C0B2D")

    assert row.model_dump() == {"code": "3F1A9C0B2D"}
    assert row.model_dump(mode="json") == {"code": "SEARCH@3F1A9C0B2D"}
