"""The type words of the agent surface: the installation's vocabulary and what lies outside it.

``TYPE_WORDS`` is every word a module of the installation hands out; a code under any other word —
a retired one, a typo — names nothing and is answered as a code that does not exist, with no hint
of a current word. The vocabulary is a list kept by hand, so it is held equal to the words the
assembled app registers in ``core_lookup``: a new type missing from it would be refused on every
shared tool.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from src.core.config import Config
from src.modules.core_lookup import registry
from src.modules.workbench.codes import TYPE_WORDS, bare_code, code_prefix, known_code

pytestmark = pytest.mark.pure

BARE = "A" * 10


def test_the_vocabulary_is_every_word_the_assembled_app_registers(config: Config, monkeypatch):
    from src.apps.app.modules import build_modules

    monkeypatch.setattr(registry, "_BY_WORD", {})
    app = FastAPI()
    for module in build_modules():
        module.configure(app, config)

    assert TYPE_WORDS == {kind.prefix for kind in registry.registered_types()}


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
