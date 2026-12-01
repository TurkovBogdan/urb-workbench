"""The map of codes: every code of every entity the installation holds, and the word it carries now.

A run builds it once, before its first piece: which hash lies in which table is what tells an old
word's meanings apart (``words.resolve``). Deleted rows are in it too — a text may quote an entity
in the trash, and its word changed all the same; a row purged for good is not, and a reference to
it stays as it is.

The tables are listed here with their owners' words, since the lookup knows the words, not the
tables. A source whose word the lookup does not answer for is left out, the way a module the
installation does not run is; ``tests/modules/content_repair/test_code_map.py`` holds the sources
and the lookup's words equal.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from src.modules.content_repair.crud.codes import code_list_by_model
from src.modules.core_lookup import type_for
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.core_storage.models import CoreStorageFile
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.models import Handbook, HandbookPage
from src.modules.research import constants as research
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)
from src.modules.tasks import constants as tasks
from src.modules.tasks.models import TasksGroup, TasksJournal, TasksNote, TasksStage, TasksTask
from src.modules.web_search import service as web_search
from src.modules.workspace.constants import WORKSPACE_CODE_PREFIX
from src.modules.workspace.models import Workspace


@dataclass(frozen=True)
class CodeSource:
    """A table whose rows are entities: the word their codes carry and the module that owns them."""

    word: str
    module: str
    model: type


CODE_SOURCES = (
    CodeSource(WORKSPACE_CODE_PREFIX, "workspace", Workspace),
    CodeSource(web_search.SEARCH_CODE_PREFIX, "web_search", web_search.WebSearch),
    CodeSource(web_search.PAGE_CODE_PREFIX, "web_search", web_search.WebSearchPage),
    CodeSource(tasks.GROUP_CODE_PREFIX, "tasks", TasksGroup),
    CodeSource(tasks.TASK_CODE_PREFIX, "tasks", TasksTask),
    CodeSource(tasks.STAGE_CODE_PREFIX, "tasks", TasksStage),
    CodeSource(tasks.JOURNAL_CODE_PREFIX, "tasks", TasksJournal),
    CodeSource(tasks.NOTE_CODE_PREFIX, "tasks", TasksNote),
    CodeSource(HANDBOOK_CODE_PREFIX, "handbook", Handbook),
    CodeSource(HANDBOOK_CODE_PREFIX, "handbook", HandbookPage),
    CodeSource(FILE_CODE_PREFIX, "core_storage", CoreStorageFile),
    CodeSource(research.GROUP_CODE_PREFIX, "research", ResearchGroup),
    CodeSource(research.RESEARCH_CODE_PREFIX, "research", Research),
    CodeSource(research.AREA_CODE_PREFIX, "research", ResearchArea),
    CodeSource(research.SOURCE_QUERY_CODE_PREFIX, "research", ResearchSourceQuery),
    CodeSource(research.SOURCE_DOCUMENT_CODE_PREFIX, "research", ResearchSourceDocument),
    CodeSource(research.NOTE_CODE_PREFIX, "research", ResearchNote),
)


@dataclass(frozen=True)
class CodeMap:
    """Which words a hash is held under (more than one only by chance), and whose each word is."""

    holders: Mapping[str, frozenset[str]]
    modules: Mapping[str, str]

    def words_of(self, code: str) -> frozenset[str]:
        """The words of the entities holding ``code`` — upper case, as codes are stored."""
        return self.holders.get(code.upper(), frozenset())

    def module_of(self, word: str) -> str | None:
        return self.modules.get(word)


def active_sources() -> list[CodeSource]:
    """The sources whose word the installation answers for."""
    return [source for source in CODE_SOURCES if type_for(source.word) is not None]


async def build_code_map() -> CodeMap:
    """Read every code of every source — deleted rows too."""
    holders: dict[str, set[str]] = defaultdict(set)
    modules: dict[str, str] = {}
    for source in active_sources():
        modules[source.word] = source.module
        for code in await code_list_by_model(source.model):
            holders[code.upper()].add(source.word)
    return CodeMap(
        holders={code: frozenset(words) for code, words in holders.items()},
        modules=modules,
    )


__all__ = ["CODE_SOURCES", "CodeMap", "CodeSource", "active_sources", "build_code_map"]
