"""The words codes were quoted with before, and what such a reference reads as now.

A code keeps its hash when its word changes, so a text written before still names its entity —
under a word the installation no longer reads. The words of the change are the module's own
reference: an old word and the current words it may stand for, each taken from its owner's
constants. Which of them a quoted code is, the map of codes tells — the table its hash lies in:

- ``NOTE@`` was a journal entry's word before it was a task note's — the live base still quotes
  hundreds of entries under it — and in urb-research it is a research note's; ``GROUP@`` is a task
  group's here and a research group's there;
- ``SEARCH@`` and ``PAGE@`` of urb-research carry 22 characters; a run and a page brought over keep
  the first 10, upper case.

A code the map does not hold under any of the meanings stays as it was: its entity may come later
(an import), and the next run will find it.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.modules.content_repair.code_map import CodeMap
from src.modules.content_repair.constants import CODE_LEN, URB_RESEARCH_CODE_LEN
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.research import constants as research
from src.modules.tasks import constants as tasks
from src.modules.web_search import service as web_search


@dataclass(frozen=True)
class OldWord:
    """A retired word, the current words it may mean, and whether it came with 22-character
    codes."""

    word: str
    meanings: tuple[str, ...]
    long_codes: bool = False


OLD_WORDS = (
    OldWord("GROUP", (tasks.GROUP_CODE_PREFIX, research.GROUP_CODE_PREFIX)),
    OldWord("TASKGROUP", (tasks.GROUP_CODE_PREFIX,)),
    OldWord("STAGE", (tasks.STAGE_CODE_PREFIX,)),
    OldWord("JOURNAL", (tasks.JOURNAL_CODE_PREFIX,)),
    OldWord(
        "NOTE", (tasks.NOTE_CODE_PREFIX, tasks.JOURNAL_CODE_PREFIX, research.NOTE_CODE_PREFIX)
    ),
    OldWord("CODEX", (HANDBOOK_CODE_PREFIX,)),
    OldWord("SEARCH", (web_search.SEARCH_CODE_PREFIX,), long_codes=True),
    OldWord("PAGE", (web_search.PAGE_CODE_PREFIX,), long_codes=True),
    OldWord("RESEARCHGROUP", (research.GROUP_CODE_PREFIX,)),
    OldWord("AREA", (research.AREA_CODE_PREFIX,)),
    OldWord("QUERY", (research.SOURCE_QUERY_CODE_PREFIX,)),
    OldWord("SOURCE", (research.SOURCE_DOCUMENT_CODE_PREFIX,)),
    OldWord("RESEARCHNOTE", (research.NOTE_CODE_PREFIX,)),
)

OLD_WORDS_BY_WORD = {old.word: old for old in OLD_WORDS}


def _stored_code(old: OldWord, code: str) -> str | None:
    """The code as an entity of the installation holds it; ``None`` — not a code of one."""
    stored = code.upper()
    if old.long_codes and len(stored) == URB_RESEARCH_CODE_LEN:
        return stored[:CODE_LEN]
    return stored if len(stored) == CODE_LEN else None


def resolve(word: str, code: str, *, home: str, code_map: CodeMap) -> str | None:
    """What the reference ``word@code`` reads as now — ``None`` keeps it as it is.

    ``home`` is the module whose text quotes it: of two meanings the map holds, its own is taken.
    """
    old = OLD_WORDS_BY_WORD.get(word.upper())
    if old is None:
        return None
    stored = _stored_code(old, code)
    if stored is None:
        return None
    holders = code_map.words_of(stored)
    meanings = [meaning for meaning in old.meanings if meaning in holders]
    if len(meanings) > 1:
        meanings = [meaning for meaning in meanings if code_map.module_of(meaning) == home]
    if len(meanings) != 1:
        return None
    return f"{meanings[0]}@{stored}"


__all__ = ["OLD_WORDS", "OLD_WORDS_BY_WORD", "OldWord", "resolve"]
