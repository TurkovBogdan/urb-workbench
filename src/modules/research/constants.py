"""Constants of the ``research`` module — codes, widths, the states of a source, the kinds of a note.

A single source for the ORM models (``String(n)``, ``CHECK``), the CRUD (the length refusals) and
the HTTP bodies. A migration spells the same numbers and lists out as of its date — a revision is
a snapshot — and the schema test holds the two in step.
"""

from __future__ import annotations

# The database holds the bare hex code; the type word is added on output and stripped on input
# (``research.codes``). A word names its system before the entity, as ``WEB_SEARCH@`` and
# ``TASK_GROUP@`` do: one installation reads every code of every module in one vocabulary, and an
# agent connected to several servers tells a research's group or note from a task's by the word.
GROUP_CODE_PREFIX = "RESEARCH_GROUP"
RESEARCH_CODE_PREFIX = "RESEARCH"
AREA_CODE_PREFIX = "RESEARCH_AREA"
NOTE_CODE_PREFIX = "RESEARCH_NOTE"
SOURCE_QUERY_CODE_PREFIX = "RESEARCH_QUERY"
SOURCE_DOCUMENT_CODE_PREFIX = "RESEARCH_SOURCE"
# The width every entity code of the project has: an agent retypes a code into every body it
# writes, and ten hex chars are where a one-char typo stops landing on a live row.
CODE_LEN = 10
# A fresh code is checked against the table, deleted rows included; a collision at 40 bits is
# rare enough that the loop costs nothing, and the bound makes a broken generator fail loudly.
CODE_ATTEMPTS = 8

# The names the change feed carries — a public contract with the interface, like an address.
GROUP_ENTITY = "research.group"
RESEARCH_ENTITY = "research.research"
AREA_ENTITY = "research.area"
NOTE_ENTITY = "research.note"
SOURCE_QUERY_ENTITY = "research.query"
SOURCE_DOCUMENT_ENTITY = "research.source"

# What becomes of a group's researches when the group is deleted. A group is a layout, so by
# default its researches outlive it (``detach``); the other two the person picks explicitly.
GROUP_RESEARCHES_DETACH = "detach"
GROUP_RESEARCHES_MOVE = "move"
GROUP_RESEARCHES_DELETE = "delete"
GROUP_RESEARCHES_ACTIONS: tuple[str, ...] = (
    GROUP_RESEARCHES_DETACH,
    GROUP_RESEARCHES_MOVE,
    GROUP_RESEARCHES_DELETE,
)

# ── widths ────────────────────────────────────────────────────────────────────
# A title and a description are what a person and an agent scan a list by, so they are short
# lines of one width on every entity; the text itself lives in ``body`` without a limit. A longer
# value is refused by the CRUD, never cut.
RESEARCH_TITLE_MAX = 96
RESEARCH_DESCRIPTION_MAX = 512

GROUP_TITLE_MAX = 96
GROUP_DESCRIPTION_MAX = 512
GROUP_ICON_MAX = 64
GROUP_COLOR_MAX = 32
# Non-zero, so a new group can be moved both up and down without renumbering its neighbours: a
# bigger ``sort`` stands higher.
GROUP_SORT_DEFAULT = 500
# The range of ``INTEGER`` on PostgreSQL: SQLite would keep a wider value, PostgreSQL would refuse
# the row — the bound keeps the two providers answering alike.
GROUP_SORT_MIN = -(2**31)
GROUP_SORT_MAX = 2**31 - 1

AREA_TITLE_MAX = 96
AREA_DESCRIPTION_MAX = 512
# Each field of an area's brief: ``objective``, ``scope``, ``expectations``.
AREA_BRIEF_MAX = 1024

NOTE_TITLE_MAX = 96
NOTE_DESCRIPTION_MAX = 512
NOTE_KIND_MAX = 16

SOURCE_STATUS_MAX = 16

# ── a source: its state in the review ─────────────────────────────────────────
# ``error`` — the material did not come, there is nothing to judge it by; ``pending`` — the
# material is there and waits for a review; ``kept`` / ``filtered`` — the verdict.
DOC_ERROR = "error"
DOC_PENDING = "pending"
DOC_KEPT = "kept"
DOC_FILTERED = "filtered"
DOC_STATUSES: tuple[str, ...] = (DOC_ERROR, DOC_PENDING, DOC_KEPT, DOC_FILTERED)
# What a review may set: a verdict, never the state of the material.
DOC_VERDICTS: tuple[str, ...] = (DOC_KEPT, DOC_FILTERED)
RELEVANCE_MIN = 1
RELEVANCE_MAX = 10

# ── a note: the kind makes the agent tell a conclusion from a guess from a question ──
NOTE_RESULT = "result"
NOTE_IDEA = "idea"
NOTE_QUESTION = "question"
NOTE_MEMORY = "memory"
NOTE_DECISION = "decision"
NOTE_CLARIFICATION = "clarification"
NOTE_KINDS: tuple[str, ...] = (
    NOTE_RESULT,
    NOTE_IDEA,
    NOTE_QUESTION,
    NOTE_MEMORY,
    NOTE_DECISION,
    NOTE_CLARIFICATION,
)


def sql_in(values: tuple[str, ...]) -> str:
    """``('a', 'b')`` → ``"'a', 'b'"`` for a ``CHECK`` constraint."""
    return ", ".join(f"'{value}'" for value in values)


__all__ = [
    "AREA_BRIEF_MAX",
    "AREA_CODE_PREFIX",
    "AREA_DESCRIPTION_MAX",
    "AREA_ENTITY",
    "AREA_TITLE_MAX",
    "CODE_ATTEMPTS",
    "CODE_LEN",
    "DOC_ERROR",
    "DOC_FILTERED",
    "DOC_KEPT",
    "DOC_PENDING",
    "DOC_STATUSES",
    "DOC_VERDICTS",
    "GROUP_CODE_PREFIX",
    "GROUP_COLOR_MAX",
    "GROUP_DESCRIPTION_MAX",
    "GROUP_ENTITY",
    "GROUP_ICON_MAX",
    "GROUP_RESEARCHES_ACTIONS",
    "GROUP_RESEARCHES_DELETE",
    "GROUP_RESEARCHES_DETACH",
    "GROUP_RESEARCHES_MOVE",
    "GROUP_SORT_DEFAULT",
    "GROUP_SORT_MAX",
    "GROUP_SORT_MIN",
    "GROUP_TITLE_MAX",
    "NOTE_CLARIFICATION",
    "NOTE_CODE_PREFIX",
    "NOTE_DECISION",
    "NOTE_DESCRIPTION_MAX",
    "NOTE_ENTITY",
    "NOTE_IDEA",
    "NOTE_KINDS",
    "NOTE_KIND_MAX",
    "NOTE_MEMORY",
    "NOTE_QUESTION",
    "NOTE_RESULT",
    "NOTE_TITLE_MAX",
    "RELEVANCE_MAX",
    "RELEVANCE_MIN",
    "RESEARCH_CODE_PREFIX",
    "RESEARCH_DESCRIPTION_MAX",
    "RESEARCH_ENTITY",
    "RESEARCH_TITLE_MAX",
    "SOURCE_DOCUMENT_CODE_PREFIX",
    "SOURCE_DOCUMENT_ENTITY",
    "SOURCE_QUERY_CODE_PREFIX",
    "SOURCE_QUERY_ENTITY",
    "SOURCE_STATUS_MAX",
    "sql_in",
]
