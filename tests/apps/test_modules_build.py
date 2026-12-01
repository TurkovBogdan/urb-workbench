"""build_modules: the contents of the application's module list, and the texts that describe it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.apps.app.modules import build_modules
from src.core.module import Module

ROOT = Path(__file__).resolve().parents[2]

# A module that left the build: a text naming it among the modules sends the reader after code that
# is gone. Its documents are task notes now, in ``tasks``.
LEFT_THE_BUILD = {"notes"}
# The texts that describe the modules, besides the README's paragraph.
DESCRIPTIONS = (
    "src/modules/workbench/module.py",
    "tests/apps/test_python_layer_boundaries.py",
    "tests/modules/handbook/test_boundaries.py",
    "tools/seed_demo.py",
)


def _quoted_names(text: str) -> set[str]:
    """The names a text quotes as code, in Markdown's backticks or reStructuredText's."""
    return set(re.findall(r"`{1,2}([a-z][a-z_]*)`{1,2}", text))


def _built() -> set[str]:
    return {module.name for module in build_modules()}


@pytest.mark.pure
def test_core_setup_is_wired():
    names = [m.name for m in build_modules()]
    assert "core_setup" in names


@pytest.mark.pure
def test_all_entries_are_modules_with_unique_names():
    modules = build_modules()
    assert all(isinstance(m, Module) for m in modules)
    names = [m.name for m in modules]
    assert len(names) == len(set(names))


@pytest.mark.pure
def test_the_readme_names_the_modules_of_the_build():
    """The paragraph under the tree of «Structure» lists the modules the application is built of."""
    structure = (ROOT / "README.md").read_text(encoding="utf-8").split("\n## Structure\n", 1)[1]
    paragraph = structure.split("\n## ", 1)[0].split("```", 2)[2]

    assert _quoted_names(paragraph) == _built()


@pytest.mark.pure
@pytest.mark.parametrize("path", DESCRIPTIONS)
def test_no_description_of_the_modules_names_one_that_left_the_build(path):
    named = _quoted_names((ROOT / path).read_text(encoding="utf-8"))

    assert named & _built()
    assert not named & LEFT_THE_BUILD
