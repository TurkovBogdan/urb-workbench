"""Constants of the ``handbook`` module — code length, prefix, field sizes and list positions.

A single source for the ORM models (``String(n)``) and, later, the services and HTTP bodies. The
migrations write the numbers out as of their date; agreement is guarded by the tests comparing the
models with the schema. A drift would surface only on PostgreSQL: SQLite does not check
``VARCHAR`` width at all.
"""

from __future__ import annotations

from datetime import timedelta

# One type word for both entities. A handbook and its page are found by the same code, and the
# tools that take one take the other: the agent reads a handbook as the root of its tree, and two
# words for one tree would be a choice it has to get right on every call.
HANDBOOK_CODE_PREFIX = "HANDBOOK"

# The same width as every other entity's code; a handbook code lands in ``handbook_mount`` next to
# a workspace code.
CODE_LEN = 10

# The triad is the same as a task note's: a page is a document of the same size.
TITLE_MAX = 128
# "When to read this" — the line an agent decides by whether to open the record at all.
DESCRIPTION_MAX = 512
BODY_MAX = 65536

# A path segment: ``python``, ``test``. The path itself is never stored — it is assembled from the
# parents' segments on read, so a rename or a move rewrites one row.
SEGMENT_MAX = 64

# A handbook's look — names from the frontend's palettes, the same widths as a workspace's and a
# task group's. Only the handbook root has one: a page lives inside it, not as an object of its own.
COLOR_MAX = 32
ICON_MAX = 64

# Higher ``sort`` = higher up, the same convention as ``tasks``: a non-zero start lets the first
# row move both ways, and a step of 5 leaves room for four insertions between neighbours.
SORT_DEFAULT = 500
SORT_STEP = 5

# A file of ``core_storage``, as it is written in a text and sent to the change feed; the storage
# hands out bare codes and leaves the type word to its consumers.
FILE_CODE_PREFIX = "FILE"
# A file's title in the page (not its name — the name the file came under is the storage's) and
# what is inside it; the same as a task file's.
FILE_TITLE_MAX = 256
FILE_DESCRIPTION_MAX = 256
# The ``core_storage`` store handbook files go to — the tasks' store: one image in a task and in a
# handbook page is one file on disk.
FILE_STORE = "public"
# The reconciliation releases only owners taken longer ago than this — the tasks' rule
# (``tasks.constants.FILE_OWNER_GRACE``): in another process the page's file lock does not hold
# an attach in flight off, the owner's age does.
FILE_OWNER_GRACE = timedelta(minutes=10)


__all__ = [
    "BODY_MAX",
    "CODE_LEN",
    "COLOR_MAX",
    "DESCRIPTION_MAX",
    "FILE_CODE_PREFIX",
    "FILE_DESCRIPTION_MAX",
    "FILE_OWNER_GRACE",
    "FILE_STORE",
    "FILE_TITLE_MAX",
    "HANDBOOK_CODE_PREFIX",
    "ICON_MAX",
    "SEGMENT_MAX",
    "SORT_DEFAULT",
    "SORT_STEP",
    "TITLE_MAX",
]
