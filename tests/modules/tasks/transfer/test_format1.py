"""Format 1 of ``.utsk``: refused since version 2, whose note still travels as format 1's two halves.

``fixtures/rich_task_format1.utsk`` was exported from ``make_rich_task`` by the code before notes
moved into ``tasks_note``; its texts quote the retired code words. Version 2 is the version of the
current words: the import refuses an archive of version 1 before anything is written, and an
archive exported now carries the note halves with the same keys in the same order as version 1.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import func, select

from src.core.database import session_scope
from src.modules.core_storage.models import CoreStorageFile
from src.modules.core_transfer.errors import OLDER_FORMAT, TransferError
from src.modules.tasks.models import TasksJournal, TasksNote, TasksStage, TasksTask
from src.modules.tasks.transfer.collect import export_task
from src.modules.workspace.crud.workspace import workspace_create

from .support import read_rows, run_import

pytestmark = pytest.mark.db

FORMAT_1 = Path(__file__).parent / "fixtures" / "rich_task_format1.utsk"


def _halves(path: Path) -> tuple[set, set, set]:
    """The keys of every ``rows/notes.jsonl`` row: of the row, of its link half, of its note half."""
    rows = read_rows(path, "rows/notes.jsonl")
    return (
        {tuple(row) for row in rows},
        {tuple(row["link"]) for row in rows},
        {tuple(row["note"]) for row in rows},
    )


async def _row_counts() -> dict[str, int]:
    tables = (TasksTask, TasksStage, TasksJournal, TasksNote, CoreStorageFile)
    async with session_scope() as s:
        return {
            table.__tablename__: (await s.execute(select(func.count()).select_from(table))).scalar_one()
            for table in tables
        }


async def test_an_archive_of_format_1_is_refused_and_writes_nothing(db, tmp_path):
    path = shutil.copy(FORMAT_1, tmp_path / "format1.utsk")
    workspace = (await workspace_create(title="Сюда")).code
    before = await _row_counts()

    with pytest.raises(TransferError) as refused:
        await run_import(path, workspace)

    assert refused.value.code == OLDER_FORMAT
    assert refused.value.params == {"version": 1, "supported": 2}
    assert await _row_counts() == before


async def test_an_archive_exported_now_is_of_version_2_with_the_halves_of_format_1(rich, tmp_path):
    exported = await export_task(rich.root, tmp_path / "now.utsk")

    assert _halves(exported.path) == _halves(FORMAT_1)
    with zipfile.ZipFile(exported.path) as now, zipfile.ZipFile(FORMAT_1) as before:
        manifests = [json.loads(archive.read("manifest.json")) for archive in (now, before)]
    assert [(m["format"], m["format_version"]) for m in manifests] == [
        ("uroboros.task", 2),
        ("uroboros.task", 1),
    ]
