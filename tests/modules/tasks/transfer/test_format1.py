"""Format 1 of ``.utsk`` after notes moved into ``tasks_note``: a note still travels as two halves.

``fixtures/rich_task_format1.utsk`` was exported from ``make_rich_task`` by the code before the
move, when a note was a document of a module of its own linked to its task. It imports now with
every note in its task, at its place, with its text and dates; and an archive exported now carries
the halves with the same keys in the same order — so an archive of either version reads in the
other.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pytest

from src.core.utils.date import datetime_to_agent
from src.modules.tasks.crud import note as note_crud
from src.modules.tasks.crud import transfer as transfer_crud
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


async def test_an_archive_of_the_code_before_the_move_imports_every_note(db, tmp_path):
    path = shutil.copy(FORMAT_1, tmp_path / "format1.utsk")
    workspace = (await workspace_create(title="Сюда")).code
    archived = read_rows(path, "rows/notes.jsonl")

    plan, report = await run_import(path, workspace)

    assert plan.conflicts == [] and report.recoded == []
    with zipfile.ZipFile(path) as archive:
        for row in archived:
            link, document = row["link"], row["note"]
            note = await note_crud.task_note_get(document["code"])
            assert (note.task_code, note.sort, note.title, note.description) == (
                link["task_code"], link["sort"], document["title"], document["description"]
            )
            assert note.body == archive.read(f"bodies/notes/{note.code}.md").decode()
            assert datetime_to_agent(note.created_at) == document["created_at"]
    archived_places = {
        (row["binding"]["task_code"], row["binding"]["file_code"]): row["binding"]["note_code"]
        for row in read_rows(path, "rows/files.jsonl")
    }
    bindings = await transfer_crud.bindings_of({task for task, _ in archived_places})
    files_at_notes = [note for note in archived_places.values() if note]
    assert files_at_notes
    assert {key: binding.note_code for key, binding in bindings.items()} == archived_places


async def test_an_archive_exported_now_keeps_the_halves_of_format_1(rich, tmp_path):
    exported = await export_task(rich.root, tmp_path / "now.utsk")

    assert _halves(exported.path) == _halves(FORMAT_1)
    with zipfile.ZipFile(exported.path) as now, zipfile.ZipFile(FORMAT_1) as before:
        manifests = [json.loads(archive.read("manifest.json")) for archive in (now, before)]
    assert [(m["format"], m["format_version"]) for m in manifests] == [("uroboros.task", 1)] * 2
