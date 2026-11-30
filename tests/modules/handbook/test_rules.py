"""The handbook rules as pure answers: a segment that fits a path, a depth that fits the limit."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.modules.handbook.rules import DEPTH_MAX, agent_may_write, depth_problem, segment_problem

pytestmark = pytest.mark.pure


@pytest.mark.parametrize("segment", ["python", "vue-3", "2fa", "unit_tests", "a" * 64])
def test_what_can_be_a_path_segment_has_no_problem(segment):
    assert segment_problem(segment) is None


@pytest.mark.parametrize(
    ("segment", "says"),
    [
        ("", "empty"),
        ("a" * 65, "65 characters long, the limit is 64"),
        ("Python", "only a-z"),
        ("-python", "must start"),
        ("_python", "must start"),
        ("py thon", "only a-z"),
        ("тесты", "only a-z"),
        ("py/thon", "only a-z"),
    ],
)
def test_what_cannot_be_a_path_segment_says_why(segment, says):
    assert says in segment_problem(segment)


def test_the_fourth_level_fits_and_the_fifth_does_not():
    assert DEPTH_MAX == 4
    assert depth_problem(parent_depth=3) is None
    assert "reach 5 levels, the limit is 4" in depth_problem(parent_depth=4)


def test_a_moved_branch_counts_its_own_height():
    assert depth_problem(parent_depth=2, branch_height=2) is None
    assert "1 too deep" in depth_problem(parent_depth=2, branch_height=3)


def test_the_agent_writes_only_through_a_mount_that_allows_it():
    assert agent_may_write(SimpleNamespace(agent_can_edit=True))
    assert not agent_may_write(SimpleNamespace(agent_can_edit=False))
    assert not agent_may_write(None)
