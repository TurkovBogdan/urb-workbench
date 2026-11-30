"""The words codes were quoted with before, and what a reference reads as now.

A code keeps its hash when its word changes, so a text written before still names its entity —
under a word the installation no longer reads. The words of the change are the module's own
reference: an old word and the current words it may stand for, each taken from its owner's
constants. Which of them a quoted code is, the map of codes tells — the table its hash lies in:
``NOTE@`` was a journal entry's word before it was a task note's — the live base still quotes
hundreds of entries under it — and in urb-research it is a research note's; ``GROUP@`` is a task
group's here and a research group's there.

**A long code is shortened under any word.** urb-research gave its codes 22 characters, and the
import brings texts over as they are, shortening only the codes of the rows: a code of exactly
that length is read by its first ten, upper case, under an old word and a current one alike. A
run of hex of any other length past ten is a code with text stuck to it (``TASK@…Added``) — cut
to ten, it would take the text with it — and stays as it is, as does a code shorter than ten.

A code the map does not hold under any meaning stays as it was: its entity may come later (an
import), and the next run will find it.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.modules.content_repair.code_map import CodeMap
from src.modules.content_repair.constants import CODE_LEN, LONG_CODE_LEN
from src.modules.core_storage.constants import FILE_CODE_PREFIX, IMAGE_CODE_PREFIX
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.research import constants as research
from src.modules.tasks import constants as tasks
from src.modules.web_search import service as web_search


@dataclass(frozen=True)
class OldWord:
    """A retired word and the current words it may mean."""

    word: str
    meanings: tuple[str, ...]


OLD_WORDS = (
    OldWord("GROUP", (tasks.GROUP_CODE_PREFIX, research.GROUP_CODE_PREFIX)),
    OldWord("TASKGROUP", (tasks.GROUP_CODE_PREFIX,)),
    OldWord("STAGE", (tasks.STAGE_CODE_PREFIX,)),
    OldWord("JOURNAL", (tasks.JOURNAL_CODE_PREFIX,)),
    OldWord(
        "NOTE", (tasks.NOTE_CODE_PREFIX, tasks.JOURNAL_CODE_PREFIX, research.NOTE_CODE_PREFIX)
    ),
    OldWord("CODEX", (HANDBOOK_CODE_PREFIX,)),
    OldWord("SEARCH", (web_search.SEARCH_CODE_PREFIX,)),
    OldWord("PAGE", (web_search.PAGE_CODE_PREFIX,)),
    OldWord("RESEARCHGROUP", (research.GROUP_CODE_PREFIX,)),
    OldWord("AREA", (research.AREA_CODE_PREFIX,)),
    OldWord("QUERY", (research.SOURCE_QUERY_CODE_PREFIX,)),
    OldWord("SOURCE", (research.SOURCE_DOCUMENT_CODE_PREFIX,)),
    OldWord("RESEARCHNOTE", (research.NOTE_CODE_PREFIX,)),
)

OLD_WORDS_BY_WORD = {old.word: old for old in OLD_WORDS}

# A picture is a file quoted another way: the map holds its code under the file's word.
_HELD_AS = {IMAGE_CODE_PREFIX: FILE_CODE_PREFIX}


def resolve(word: str, code: str, *, home: str, code_map: CodeMap) -> str | None:
    """What the reference ``word@code`` reads as now — ``None`` keeps it as it is.

    An old word is read as the meaning the map holds the code under; a current word stays itself
    and changes only when its code is a long one. ``home`` is the module whose text quotes the
    reference: of two meanings the map holds, its own is taken.
    """
    word, code = word.upper(), code.upper()
    is_long = len(code) == LONG_CODE_LEN
    if len(code) != CODE_LEN and not is_long:
        return None
    short = code[:CODE_LEN]
    old = OLD_WORDS_BY_WORD.get(word)
    if old is not None:
        meanings = old.meanings
    elif is_long:
        meanings = (word,)
    else:
        return None
    holders = code_map.words_of(short)
    held = [meaning for meaning in meanings if _HELD_AS.get(meaning, meaning) in holders]
    if len(held) > 1:
        held = [meaning for meaning in held if code_map.module_of(meaning) == home]
    if len(held) != 1:
        return None
    return f"{held[0]}@{short}"


__all__ = ["OLD_WORDS", "OLD_WORDS_BY_WORD", "OldWord", "resolve"]
