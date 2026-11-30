"""The texts a run walks: a kind per table, its text columns, and how a rewritten text goes back.

A kind is one table of material — what a person, the agent or a search wrote — with every row,
deleted ones too, and every text column of it: the owner names its text columns (``TEXT_COLUMNS``
of its ``crud/texts.py``), the workspace and the web search are named here. Not walked: addresses
and hashes (rewriting one would break its page), the engines' error texts and snippets, colours,
icons, path segments, statuses, and the platform's own tables — settings, state, logs,
connections. A web page's text lies in a table of its own and is walked with the page.

**Writing goes through the owner.** The module's own update comes first, with the changed texts
only: it keeps whatever the module does on an edit. Where it refuses — a deleted row, a cap of the
service below the column, a control character — or the module has no update for the field (a
journal entry's title and resolution, a run's query, a page's text, a source's review), the
module's ``texts_put`` writes the texts as given. A text longer than its column never reaches
either: the run leaves the field as it is and names it in its outcome (``runs``), since a module's
own ``clip`` would cut the tail silently.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement
from sqlalchemy.orm import InstrumentedAttribute

from src.modules.content_repair.constants import PIECE_ROWS_LONG, PIECE_ROWS_SHORT
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.crud import file as handbook_file_crud
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import page as handbook_page_crud
from src.modules.handbook.crud import texts as handbook_texts
from src.modules.handbook.models import Handbook, HandbookFile, HandbookPage
from src.modules.research import constants as research
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as research_group_crud
from src.modules.research.crud import note as research_note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import texts as research_texts
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)
from src.modules.tasks import constants as tasks
from src.modules.tasks.crud import file as task_file_crud
from src.modules.tasks.crud import group as task_group_crud
from src.modules.tasks.crud import note as task_note_crud
from src.modules.tasks.crud import stage as stage_crud
from src.modules.tasks.crud import task as task_crud
from src.modules.tasks.crud import texts as tasks_texts
from src.modules.tasks.models import (
    TasksFile,
    TasksGroup,
    TasksJournal,
    TasksNote,
    TasksStage,
    TasksTask,
)
from src.modules.web_search import service as web_search
from src.modules.workspace.constants import WORKSPACE_CODE_PREFIX
from src.modules.workspace.crud import workspace as workspace_crud
from src.modules.workspace.models import Workspace

Key = tuple[str, ...]
Texts = Mapping[str, str]


class Written(StrEnum):
    """How a row's rewritten texts were written."""

    OWN_UPDATE = "own_update"
    TEXTS_PUT = "texts_put"
    # The row went away between the read and the write — purged meanwhile.
    GONE = "gone"


Writer = Callable[[Key, Texts], Awaitable[Written]]
# The module's own update: the row's key, then the texts by keyword; ``None`` — it refused the row.
OwnUpdate = Callable[..., Awaitable[Any]]
# The module's ``texts_put`` bound to a table: ``False`` — no such row.
TextsPut = Callable[[Key, Texts], Awaitable[bool]]
# A module's ``texts_put``: the table, its key (a code or the key's tuple) and the texts.
ModuleTextsPut = Callable[[type, Any, Texts], Awaitable[bool]]


def through(own_update: OwnUpdate | None, texts_put: TextsPut) -> Writer:
    """Write by the module's own update, and by its ``texts_put`` where the update refuses."""

    async def write(key: Key, texts: Texts) -> Written:
        if own_update is not None:
            try:
                if await own_update(*key, **texts) is not None:
                    return Written.OWN_UPDATE
            except ValueError:
                pass
        return Written.TEXTS_PUT if await texts_put(key, texts) else Written.GONE

    return write


def _bound(texts_put: ModuleTextsPut, model: type) -> TextsPut:
    """A module's ``texts_put`` bound to one of its tables; a one-column key goes as the code."""

    async def put(key: Key, texts: Texts) -> bool:
        return await texts_put(model, key[0] if len(key) == 1 else key, texts)

    return put


async def _workspace_put(key: Key, texts: Texts) -> bool:
    return await workspace_crud.workspace_texts_put(key[0], **texts)


async def _search_put(key: Key, texts: Texts) -> bool:
    return await web_search.search_query_put(key[0], texts["query"])


async def _page_put(key: Key, texts: Texts) -> bool:
    return await web_search.page_texts_put(key[0], **texts)


@dataclass(frozen=True)
class TextKind:
    """One table of texts and the way back for them.

    ``key`` names the kind to the page and the API. ``module`` is whose texts these are: when an
    old word could mean two entities and the map holds the code under both, the one of this module
    is taken. ``columns`` are the texts — the model's own, or a joined table's (``joins``).
    ``key_words`` are the words of the primary key's codes, in its order: a file of a task is
    named by its task and its file.
    """

    key: str
    module: str
    model: type
    columns: tuple[InstrumentedAttribute, ...]
    key_words: tuple[str, ...]
    write: Writer
    joins: tuple[tuple[type, ColumnElement[bool]], ...] = ()
    piece_rows: int = PIECE_ROWS_SHORT


def column_width(column: InstrumentedAttribute) -> int | None:
    """How many characters the column takes; ``None`` — no cap (``Text``)."""
    return getattr(column.expression.type, "length", None)


def owned(
    key: str,
    module: str,
    model: type,
    key_words: tuple[str, ...],
    *,
    text_columns: Mapping[type, tuple[str, ...]],
    own_update: OwnUpdate | None,
    texts_put: ModuleTextsPut,
    piece_rows: int = PIECE_ROWS_SHORT,
) -> TextKind:
    """A kind of a module that names its text columns and writes them with ``texts_put``."""
    return TextKind(
        key=key,
        module=module,
        model=model,
        columns=tuple(getattr(model, name) for name in text_columns[model]),
        key_words=key_words,
        write=through(own_update, _bound(texts_put, model)),
        piece_rows=piece_rows,
    )


def _tasks(
    key: str, model: type, key_words: tuple[str, ...], own_update: OwnUpdate | None, **options: int
) -> TextKind:
    return owned(
        key,
        "tasks",
        model,
        key_words,
        text_columns=tasks_texts.TEXT_COLUMNS,
        own_update=own_update,
        texts_put=tasks_texts.texts_put,
        **options,
    )


def _handbook(
    key: str, model: type, key_words: tuple[str, ...], own_update: OwnUpdate | None, **options: int
) -> TextKind:
    return owned(
        key,
        "handbook",
        model,
        key_words,
        text_columns=handbook_texts.TEXT_COLUMNS,
        own_update=own_update,
        texts_put=handbook_texts.texts_put,
        **options,
    )


def _research(
    key: str, model: type, key_words: tuple[str, ...], own_update: OwnUpdate | None, **options: int
) -> TextKind:
    return owned(
        key,
        "research",
        model,
        key_words,
        text_columns=research_texts.TEXT_COLUMNS,
        own_update=own_update,
        texts_put=research_texts.texts_put,
        **options,
    )


KINDS = (
    TextKind(
        "workspace.workspace",
        "workspace",
        Workspace,
        (Workspace.title, Workspace.description),
        (WORKSPACE_CODE_PREFIX,),
        through(workspace_crud.workspace_update, _workspace_put),
    ),
    # A run's query is never edited once it starts, and a page's text is the fetch's.
    TextKind(
        "web_search.search",
        "web_search",
        web_search.WebSearch,
        (web_search.WebSearch.query,),
        (web_search.SEARCH_CODE_PREFIX,),
        through(None, _search_put),
    ),
    TextKind(
        "web_search.page",
        "web_search",
        web_search.WebSearchPage,
        (web_search.WebSearchPage.title, web_search.WebSearchPageBody.body),
        (web_search.PAGE_CODE_PREFIX,),
        through(None, _page_put),
        joins=(
            (
                web_search.WebSearchPageBody,
                web_search.WebSearchPageBody.page_code == web_search.WebSearchPage.code,
            ),
        ),
        piece_rows=PIECE_ROWS_LONG,
    ),
    _tasks("tasks.group", TasksGroup, (tasks.GROUP_CODE_PREFIX,), task_group_crud.group_update),
    _tasks("tasks.task", TasksTask, (tasks.TASK_CODE_PREFIX,), task_crud.task_update),
    _tasks("tasks.stage", TasksStage, (tasks.STAGE_CODE_PREFIX,), stage_crud.stage_update),
    # The module has no edit of an entry: its title is set once and its resolution closes it.
    _tasks("tasks.journal", TasksJournal, (tasks.JOURNAL_CODE_PREFIX,), None),
    _tasks(
        "tasks.note",
        TasksNote,
        (tasks.NOTE_CODE_PREFIX,),
        task_note_crud.task_note_update,
        piece_rows=PIECE_ROWS_LONG,
    ),
    _tasks(
        "tasks.file",
        TasksFile,
        (tasks.TASK_CODE_PREFIX, FILE_CODE_PREFIX),
        task_file_crud.task_file_update,
    ),
    _handbook(
        "handbook.handbook",
        Handbook,
        (HANDBOOK_CODE_PREFIX,),
        handbook_crud.handbook_update,
        piece_rows=PIECE_ROWS_LONG,
    ),
    _handbook(
        "handbook.page",
        HandbookPage,
        (HANDBOOK_CODE_PREFIX,),
        handbook_page_crud.page_update,
        piece_rows=PIECE_ROWS_LONG,
    ),
    _handbook(
        "handbook.file",
        HandbookFile,
        (HANDBOOK_CODE_PREFIX, FILE_CODE_PREFIX),
        handbook_file_crud.handbook_file_update,
    ),
    _research(
        "research.group",
        ResearchGroup,
        (research.GROUP_CODE_PREFIX,),
        research_group_crud.group_update,
    ),
    _research(
        "research.research",
        Research,
        (research.RESEARCH_CODE_PREFIX,),
        research_crud.research_update,
        piece_rows=PIECE_ROWS_LONG,
    ),
    _research(
        "research.area",
        ResearchArea,
        (research.AREA_CODE_PREFIX,),
        area_crud.area_update,
        piece_rows=PIECE_ROWS_LONG,
    ),
    # A search's query and a source's review have no edit in the module.
    _research(
        "research.query", ResearchSourceQuery, (research.SOURCE_QUERY_CODE_PREFIX,), None
    ),
    _research(
        "research.source",
        ResearchSourceDocument,
        (research.SOURCE_DOCUMENT_CODE_PREFIX,),
        None,
        piece_rows=PIECE_ROWS_LONG,
    ),
    _research(
        "research.note",
        ResearchNote,
        (research.NOTE_CODE_PREFIX,),
        research_note_crud.note_update,
        piece_rows=PIECE_ROWS_LONG,
    ),
)

KINDS_BY_KEY = {kind.key: kind for kind in KINDS}

__all__ = [
    "KINDS",
    "KINDS_BY_KEY",
    "Key",
    "TextKind",
    "Texts",
    "Writer",
    "Written",
    "column_width",
    "owned",
    "through",
]
