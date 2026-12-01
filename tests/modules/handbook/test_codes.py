"""``HANDBOOK@`` codes at the boundary: the stored form, the prefix, case, and a foreign type."""

from __future__ import annotations

import re

import pytest

from src.modules.handbook.codes import bare_code, new_code, strip_prefix, tagged
from src.modules.handbook.constants import CODE_LEN, HANDBOOK_CODE_PREFIX

pytestmark = pytest.mark.pure


def test_a_drawn_code_is_bare_upper_hex_of_the_module_width():
    assert re.fullmatch(rf"[0-9A-F]{{{CODE_LEN}}}", new_code())


@pytest.mark.parametrize("given", ["HANDBOOK@24afda32ca", "handbook@24AFDA32CA", "24afda32ca"])
def test_any_case_and_form_folds_to_the_stored_code(given):
    assert bare_code(given, HANDBOOK_CODE_PREFIX) == "24AFDA32CA"


def test_a_foreign_type_is_refused_naming_both():
    with pytest.raises(ValueError, match="TASK_NOTE@ reference, but a HANDBOOK@ code is expected"):
        bare_code("TASK_NOTE@24AFDA32CA", HANDBOOK_CODE_PREFIX)


def test_the_former_codex_word_is_a_foreign_type_too():
    # The module's word before the rename: no alias keeps it, so an old reference is refused by
    # name instead of passing for a handbook code.
    with pytest.raises(ValueError, match="CODEX@ reference, but a HANDBOOK@ code is expected"):
        bare_code("CODEX@24AFDA32CA", HANDBOOK_CODE_PREFIX)


def test_the_boundary_round_trip():
    assert tagged(HANDBOOK_CODE_PREFIX, "24AFDA32CA") == "HANDBOOK@24AFDA32CA"
    assert strip_prefix(tagged(HANDBOOK_CODE_PREFIX, "24AFDA32CA")) == "24AFDA32CA"
    assert tagged(HANDBOOK_CODE_PREFIX, None) is None
