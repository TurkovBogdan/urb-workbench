"""The editor's list marker stays on one line and hangs from its right edge.

In the editor a list is a flat row of items, and its number or bullet is a decoration drawn by
``li::before`` in ``components/markdown/shared/document.css``. The editable root sets
``overflow-wrap: break-word`` and the pseudo-element inherits it, so a marker in a box of fixed
width broke a number wider than the indent digit by digit: «1» over «0.». The marker has no width
of its own: it is anchored by its right edge, in the column of the viewer's ``::marker``, and does
not wrap, so a wider number grows to the left.

Sources are read as text, as in the neighbouring ``test_web_*`` checks: no build, hence ``pure``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.pure

MARKDOWN = Path(__file__).resolve().parents[2] / "web" / "src" / "components" / "markdown"
DOCUMENT_CSS = MARKDOWN / "shared" / "document.css"

MARKER_SELECTOR = ".md-body ul[data-list] li::before"

CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
MARKER_RULE = re.compile(rf"^{re.escape(MARKER_SELECTOR)}\s*\{{(?P<body>[^}}]*)\}}", re.MULTILINE)


def marker_declarations(css: str) -> dict[str, str]:
    """Return the declarations of the editor's marker rule, by property name."""
    rule = MARKER_RULE.search(CSS_COMMENT.sub("", css))
    assert rule, f"{MARKER_SELECTOR} is gone from document.css"
    declarations = (line.split(":", 1) for line in rule["body"].split(";") if ":" in line)
    return {name.strip(): value.strip() for name, value in declarations}


def test_the_marker_stays_on_one_line():
    declarations = marker_declarations(DOCUMENT_CSS.read_text(encoding="utf-8"))
    assert declarations.get("white-space") == "nowrap"


def test_the_marker_hangs_from_its_right_edge_without_a_width_of_its_own():
    declarations = marker_declarations(DOCUMENT_CSS.read_text(encoding="utf-8"))
    assert "right" in declarations
    assert not {"width", "left"} & declarations.keys()
