"""Rows for the ``content_repair`` tests, written straight into the tables.

A run reads tables and decides by codes, so a test needs codes it chooses: ``World`` is one row of
every kind under fixed codes, with neutral texts. ``set_texts`` and ``texts_of`` put and read a
row's texts by kind — a web page's text in its own table — and ``delete`` sends a row to the trash
the way the modules mark it.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.database import session_scope, write_scope
from src.core.utils.date import utc_now
from src.modules.content_repair.kinds import KINDS_BY_KEY
from src.modules.core_storage.models import CoreStorageFile
from src.modules.handbook.models import Handbook, HandbookFile, HandbookPage
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)
from src.modules.tasks.models import (
    TasksFile,
    TasksGroup,
    TasksJournal,
    TasksNote,
    TasksStage,
    TasksTask,
)
from src.modules.web_search.service import WebSearch, WebSearchPage, WebSearchPageBody
from src.modules.workspace.models import Workspace


@dataclass(frozen=True)
class World:
    """The codes of the world's rows — one of every kind."""

    workspace: str = "A000000001"
    task: str = "A000000002"
    group: str = "A000000003"
    stage: str = "A000000004"
    journal: str = "A000000005"
    note: str = "A000000006"
    file: str = "A000000007"
    handbook: str = "A000000008"
    page: str = "A000000009"
    search: str = "A00000000A"
    web_page: str = "A00000000B"
    research_group: str = "A00000000C"
    research: str = "A00000000D"
    area: str = "A00000000E"
    query: str = "A00000000F"
    source: str = "A000000010"
    research_note: str = "A000000011"

    def key(self, kind: str) -> tuple[str, ...]:
        """The key of the world's row of ``kind``."""
        return {
            "workspace.workspace": (self.workspace,),
            "tasks.group": (self.group,),
            "tasks.task": (self.task,),
            "tasks.stage": (self.stage,),
            "tasks.journal": (self.journal,),
            "tasks.note": (self.note,),
            "tasks.file": (self.task, self.file),
            "handbook.handbook": (self.handbook,),
            "handbook.page": (self.page,),
            "handbook.file": (self.page, self.file),
            "web_search.search": (self.search,),
            "web_search.page": (self.web_page,),
            "research.group": (self.research_group,),
            "research.research": (self.research,),
            "research.area": (self.area,),
            "research.query": (self.query,),
            "research.source": (self.source,),
            "research.note": (self.research_note,),
        }[kind]


async def add(*rows: object) -> None:
    async with write_scope() as s:
        for row in rows:
            s.add(row)
            await s.flush()


async def build_world() -> World:
    world = World()
    await add(
        Workspace(code=world.workspace, title="Workspace"),
        TasksGroup(code=world.group, workspace_code=world.workspace, title="Group"),
        TasksTask(code=world.task, workspace_code=world.workspace, title="Task", type="standard"),
        TasksStage(code=world.stage, task_code=world.task, number=1, title="Stage"),
        TasksJournal(code=world.journal, task_code=world.task, type="decision", title="Entry"),
        TasksNote(code=world.note, task_code=world.task, title="Note"),
        CoreStorageFile(
            code=world.file,
            store="public",
            sha256="0" * 64,
            type="image",
            size=1,
            mime="image/png",
            extension="png",
        ),
        TasksFile(task_code=world.task, file_code=world.file, title="Picture"),
        Handbook(code=world.handbook, segment="rules", title="Handbook"),
        HandbookPage(
            code=world.page, handbook_code=world.handbook, segment="page", title="Page"
        ),
        HandbookFile(page_code=world.page, file_code=world.file, title="Picture"),
        WebSearch(code=world.search, search_engine="engine", query="query"),
        WebSearchPage(
            code=world.web_page,
            url_hash="h" * 22,
            url="https://example.test/page",
            host="example.test",
            title="Page",
            status="done",
            body_hash="b" * 22,
            body_size=4,
        ),
        WebSearchPageBody(page_code=world.web_page, body="text"),
        ResearchGroup(code=world.research_group, title="Research group"),
        Research(code=world.research, title="Research"),
        ResearchArea(code=world.area, research_code=world.research, title="Area"),
        ResearchSourceQuery(
            code=world.query,
            research_code=world.research,
            area_code=world.area,
            search_code=world.search,
            query="query",
        ),
        ResearchSourceDocument(
            code=world.source,
            research_code=world.research,
            area_code=world.area,
            query_code=world.query,
            page_code=world.web_page,
        ),
        ResearchNote(
            code=world.research_note, research_code=world.research, kind="idea", title="Note"
        ),
    )
    return world


def _identity(key: tuple[str, ...]) -> str | tuple[str, ...]:
    """The key as ``Session.get`` takes it: a code, or the tuple of a two-column key."""
    return key[0] if len(key) == 1 else key


async def set_texts(kind: str, key: tuple[str, ...], **texts: str) -> None:
    """Put texts into a row of ``kind`` as they are — around every module's rules."""
    columns = {column.key: column for column in KINDS_BY_KEY[kind].columns}
    async with write_scope() as s:
        for field, text in texts.items():
            row = await s.get(columns[field].class_, _identity(key))
            setattr(row, field, text)


async def texts_of(kind: str, key: tuple[str, ...]) -> dict[str, str | None]:
    """A row's texts by column; a text whose row is gone is ``None``."""
    found: dict[str, str | None] = {}
    async with session_scope() as s:
        for column in KINDS_BY_KEY[kind].columns:
            row = await s.get(column.class_, _identity(key))
            found[column.key] = None if row is None else getattr(row, column.key)
    return found


async def delete(kind: str, key: tuple[str, ...]) -> None:
    """Mark a row deleted the way its module does."""
    async with write_scope() as s:
        row = await s.get(KINDS_BY_KEY[kind].model, _identity(key))
        row.deleted_at = utc_now()


__all__ = ["World", "add", "build_world", "delete", "set_texts", "texts_of"]
