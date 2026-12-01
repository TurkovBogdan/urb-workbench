"""The edges of the body editor — input nobody had in mind when the transforms were written.

``test_body_ops`` pins the happy path; here: an empty ``find``, an unclosed fence, CRLF, headings
markdown never promised, and a replacement holding what was looked for. All pure functions of
``services/body.py``, no database.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from src.modules.research.services import body

pytestmark = pytest.mark.pure

REPO_ROOT = Path(__file__).resolve().parents[3]

PLACEHOLDER = body.SEAM_TEXT_PLACEHOLDER

# The seam window is a number promised to the agent in the description of every body tool
# («128 characters either side»), so it is a literal here: the constant parting from it is the
# breakage of the contract, not a detail.
PROMISED_WINDOW = 128

# An empty ``find`` sent the walk over the occurrences into a loop that never moves the cursor:
# ``body.find("", at)`` returns ``at`` for any ``at``. A test cannot check that in its own runtime —
# the process would never come back — so the call goes to a child with a memory ceiling: it dies
# in a second instead of eating the machine.
_EMPTY_FIND_PROBE = """
import resource
resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024,) * 2)
from src.modules.research.services import body
try:
    body.{op}({body!r}, find="", text="X")
except BaseException as exc:
    print("RESULT:" + type(exc).__name__)
else:
    print("RESULT:returned")
"""


def _outcome_of_an_empty_find(op: str, source: str) -> str:
    """How a transform with an empty ``find`` ends — the exception's name or ``returned``."""
    probe = subprocess.run(
        [sys.executable, "-c", _EMPTY_FIND_PROBE.format(op=op, body=source)],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=REPO_ROOT,
    )
    marker = "RESULT:"
    for line in probe.stdout.splitlines():
        if line.startswith(marker):
            return line[len(marker):]
    return f"no result (rc={probe.returncode}): {probe.stderr[-200:]}"


@pytest.mark.parametrize(
    ("op", "source"),
    [("op_replace_all", "abc"), ("op_replace", "")],
    ids=["all-mode-any-body", "single-mode-empty-body"],
)
def test_an_empty_find_is_refused_instead_of_looping_forever(op: str, source: str):
    """In the ``all`` mode on any body, in the ``single`` one on an empty body (there
    ``"".count("") == 1`` — «the single occurrence»), an empty ``find`` would never return and grow
    its list of seams until the memory runs out."""
    assert _outcome_of_an_empty_find(op, source) == "ValueError"


def test_an_empty_find_is_refused_by_name_not_by_its_count():
    """The count of an empty string's occurrences is true (``abc`` holds four), but it tells the
    agent «narrow the query» when there is nothing to narrow: the argument is empty."""
    with pytest.raises(ValueError, match="must not be empty"):
        body.op_replace("abc", find="", text="X")


# ── headings markdown never promised ──────────────────────────────────────────
def test_a_seventh_level_heading_is_still_a_section():
    """The level is the count of ``#`` without a ceiling: the promise is «the line matches whole,
    level included», and it holds."""
    edited, cut = body.op_set_section("####### deep\nx\n# top\ny", heading="####### deep", text="####### d2")

    assert edited == "####### d2\n# top\ny"
    assert cut.stopped_at == "# top"


def test_a_seventh_level_heading_does_not_end_a_sixth_level_section():
    _, cut = body.op_set_section("###### six\na\n####### seven\nb\n## two\nc", heading="###### six", text="R")

    assert cut.removed == "###### six\na\n####### seven\nb"
    assert cut.stopped_at == "## two"


def test_a_heading_closed_with_hashes_is_matched_as_it_stands():
    """``## A ##`` is a heading too, but it is looked for by that same line: ``## A`` does not find it."""
    edited, _ = body.op_set_section("## A ##\nx\n## B\ny", heading="## A ##", text="Z")
    assert edited == "Z\n## B\ny"

    with pytest.raises(ValueError, match="not found"):
        body.op_set_section("## A ##\nx\n## B\ny", heading="## A", text="Z")


def test_a_hash_without_a_space_is_not_a_heading():
    with pytest.raises(ValueError, match="not a markdown heading"):
        body.op_set_section("#hashtag\nx", heading="#hashtag", text="z")


def test_a_setext_heading_neither_names_a_section_nor_ends_one():
    """An accepted limit: an underlined heading (``===``) is no heading to the editor. It cannot
    name a section, and — what matters more — it does not end the one above: the cut runs through it
    to the end of the body."""
    with pytest.raises(ValueError, match="not a markdown heading"):
        body.op_set_section("Title\n=====\nx", heading="Title", text="z")

    _, cut = body.op_set_section("# A\nx\nSetext\n======\ny", heading="# A", text="Z")

    assert cut.stopped_at is None
    assert cut.removed == "# A\nx\nSetext\n======\ny"


# ── fences ────────────────────────────────────────────────────────────────────
def test_an_unclosed_fence_hides_every_heading_below_it():
    """An accepted limit: a fence never closed silences the headings to the end of the body."""
    with pytest.raises(ValueError, match="not found"):
        body.op_set_section("## A\n```\ncode\n## B\ny", heading="## B", text="Z")


def test_a_section_holding_an_unclosed_fence_runs_to_the_end_of_the_body():
    _, cut = body.op_set_section("## A\n```\ncode\n## B\ny", heading="## A", text="Z")

    assert cut.stopped_at is None
    assert cut.removed_length == len("## A\n```\ncode\n## B\ny")


def test_a_shorter_fence_does_not_close_a_longer_one():
    src = "## A\n````\n```\n# inner\n```\n````\ntail\n## B\nb"

    edited, cut = body.op_set_section(src, heading="## A", text="Z")

    assert edited == "Z\n## B\nb"
    assert cut.removed.endswith("tail")


def test_a_tilde_fence_does_not_close_a_backtick_one():
    edited, _ = body.op_set_section("## A\n```\n~~~\n# x\n~~~\n```\n## B\nb", heading="## A", text="Z")

    assert edited == "Z\n## B\nb"


def test_a_fence_that_carries_a_language_does_not_close_anything():
    _, cut = body.op_set_section("## A\n```\n```python\n# x\n```\ntail\n## B\nb", heading="## A", text="Z")

    assert cut.removed.endswith("tail")


# ── line endings ──────────────────────────────────────────────────────────────
def test_a_crlf_body_is_cut_at_the_right_heading():
    """CRLF comes from the person's editors; ``\\r`` does not shift the boundary — a heading is
    compared after ``strip``."""
    edited, cut = body.op_set_section("## A\r\nx\r\n## B\r\ny", heading="## A", text="## A2")

    assert cut.stopped_at == "## B"
    assert edited == "## A2\n## B\r\ny"


def test_a_crlf_fence_still_hides_the_heading_inside_it():
    _, cut = body.op_set_section(
        "## A\r\n```\r\n# not a heading\r\n```\r\ntail\r\n## B\r\nb", heading="## A", text="Z"
    )

    assert cut.stopped_at == "## B"
    assert "# not a heading" in cut.removed


def test_a_crlf_body_loses_the_carriage_return_of_the_lines_the_edit_rewrites():
    """An accepted limit: the splice joins by ``\\n``, so the written text goes with LF and the
    untouched lines keep CRLF — the body becomes mixed."""
    edited, _ = body.op_set_section("# A\r\nx\r\n# B\r\ny", heading="# A", text="# A2\r\nnew")

    assert edited == "# A2\r\nnew\n# B\r\ny"


# ── paths ─────────────────────────────────────────────────────────────────────
def test_a_path_whose_segments_do_not_nest_is_refused_naming_the_parent():
    with pytest.raises(ValueError, match=r"not found inside '### B'"):
        body.op_set_section("## A\nx\n### B\ny", heading="### B > ## A", text="z")


def test_a_path_segment_outside_its_parents_block_is_refused():
    with pytest.raises(ValueError, match=r"'# C' not found inside '## D'"):
        body.op_set_section("# A\n## B\nb\n# C\n## D\nd", heading="## D > # C", text="z")


# ── replacement ───────────────────────────────────────────────────────────────
def test_a_replacement_containing_the_find_is_not_replaced_again():
    """The replacement goes over the original body, not over its result."""
    assert body.op_replace("aXa", find="X", text="XX") == ("aXXa", [f"a{PLACEHOLDER}a"])
    assert body.op_replace_all("a a", find="a", text="aa")[0] == "aa aa"


def test_overlapping_occurrences_count_as_one():
    """``aa`` in ``aaa`` is one occurrence, not two: overlaps are not counted, so the ``single``
    mode does not refuse here and replaces the left one."""
    assert body.op_replace("aaa", find="aa", text="b") == ("ba", [f"{PLACEHOLDER}a"])
    assert body.op_replace_all("aaa", find="aa", text="b")[0] == "ba"


# ── degenerate bodies ─────────────────────────────────────────────────────────
def test_an_empty_body_has_no_sections():
    with pytest.raises(ValueError, match="not found in the body"):
        body.op_set_section("", heading="# A", text="x")


def test_a_body_that_is_only_a_heading_is_cut_whole():
    edited, cut = body.op_set_section("# A", heading="# A", text="")

    assert edited == ""
    assert (cut.removed, cut.stopped_at) == ("# A", None)


def test_a_one_line_body_without_a_trailing_newline_gets_the_text_glued_on():
    """No separator is added — the seam shows exactly the joint."""
    assert body.op_append("line", text="tail", position="end") == ("linetail", f"line{PLACEHOLDER}")


def test_an_empty_text_removes_the_section_and_its_gap():
    """``text=""`` leaves no empty line behind: the gap above the section is the one that stays."""
    assert body.op_set_section("# A\nx\n# B\ny", heading="# A", text="")[0] == "# B\ny"
    assert body.op_set_section("## A\nx\n\n## B\ny\n\n## C\nz", heading="## B", text="")[0] == "## A\nx\n\n## C\nz"
    assert body.op_set_section("## A\nx\n\n## B\ny\n", heading="## B", text="\n\n")[0] == "## A\nx\n"


# ── the gap after a section ───────────────────────────────────────────────────
def test_the_blank_lines_ending_the_text_do_not_add_to_the_gap():
    """The old description told the agent to end the text with the blank line before the next
    heading, and the gap doubled: the gap is the body's and stays, the text's own is dropped."""
    for text in ("## A2\nnew", "## A2\nnew\n", "## A2\nnew\n\n", "## A2\nnew  \n \n\n"):
        edited, _ = body.op_set_section("## A\nx\n\n## B\ny", heading="## A", text=text)
        assert edited == "## A2\nnew\n\n## B\ny"


def test_a_section_without_a_gap_gets_none():
    edited, _ = body.op_set_section("## A\nx\n## B\ny", heading="## A", text="## A2\nnew\n\n")

    assert edited == "## A2\nnew\n## B\ny"


def test_the_same_call_twice_leaves_the_same_body_and_cuts_the_same_length():
    """Two identical calls gave ``removed_length`` 336, then 337: the line break of the first
    insertion fell into the second cut, and the body gathered blank lines."""
    source = "## A\nold\n\n## B\ny\n"
    first, cut_one = body.op_set_section(source, heading="## A", text="## A\nnew\n\n")
    second, cut_two = body.op_set_section(first, heading="## A", text="## A\nnew\n\n")

    assert first == second == "## A\nnew\n\n## B\ny\n"
    assert cut_two.removed == "## A\nnew" and cut_two.removed_length == len("## A\nnew")
    assert cut_one.removed == "## A\nold"


def test_the_cut_leaves_out_the_blank_lines_ending_the_section():
    _, cut = body.op_set_section("## A\nx\n\n\n## B", heading="## A", text="## A2")

    assert (cut.removed, cut.removed_length, cut.stopped_at) == ("## A\nx", 6, "## B")


@pytest.mark.parametrize(
    ("source", "edited"),
    [("## A\nx\n\n## B\ny\n", "## A\nx\n\n## B2\nnew\n"), ("## A\nx\n\n## B\ny", "## A\nx\n\n## B2\nnew")],
    ids=["with-final-newline", "without-it"],
)
def test_the_last_section_keeps_the_end_of_the_body(source, edited):
    assert body.op_set_section(source, heading="## B", text="## B2\nnew\n\n")[0] == edited


def test_a_crlf_gap_stays_as_it_was():
    edited, _ = body.op_set_section("## A\r\nx\r\n\r\n## B\r\ny", heading="## A", text="## A2\r\nnew\r\n\r\n")

    assert edited == "## A2\r\nnew\n\r\n## B\r\ny"


def test_an_empty_anchor_is_unique_in_an_empty_body():
    assert body.op_insert("", text="T", anchor="", position="before") == ("T", PLACEHOLDER)


# ── the seam window ───────────────────────────────────────────────────────────
def test_a_window_filled_exactly_to_the_promised_size_carries_no_truncation_mark():
    _, seam = body.op_append("z" * PROMISED_WINDOW, text="A", position="end")

    assert seam == f"{'z' * PROMISED_WINDOW}{PLACEHOLDER}"


def test_one_character_over_the_window_starts_being_marked():
    _, seam = body.op_append("z" * (PROMISED_WINDOW + 1), text="A", position="end")

    assert seam == f"…{'z' * PROMISED_WINDOW}{PLACEHOLDER}"


def test_a_body_shorter_than_the_window_comes_whole_on_both_sides():
    _, seam = body.op_insert("ab|cd", text="_", anchor="|", position="after")

    assert seam == f"ab|{PLACEHOLDER}cd"
