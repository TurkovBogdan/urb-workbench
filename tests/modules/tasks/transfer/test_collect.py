"""The export: what a ``.utsk`` holds of a task «with everything», what it leaves behind, and
which references out of it the manifest names — under any word the installation registers."""

from __future__ import annotations

import hashlib
import json
import zipfile

import pytest

from src.modules.core_lookup import LookupType, Miss, register_type, registered_types
from src.modules.core_storage.services.files import file_get, file_path
from src.modules.tasks.crud import task as task_crud
from src.modules.tasks.transfer.collect import export_task
from src.modules.workspace.crud.workspace import workspace_create

pytestmark = pytest.mark.db

# One word of each module that registers some: the registry the export reads is the app's.
WORDS_OF_EVERY_MODULE = {"WORKSPACE", "WEB_PAGE", "TASK_NOTE", "HANDBOOK", "RESEARCH_AREA", "IMAGE"}


def _rows(archive: zipfile.ZipFile, entity: str) -> list[dict]:
    return [json.loads(line) for line in archive.read(f"rows/{entity}.jsonl").decode().split("\n") if line]


async def _no_preview(codes, filters):
    return {code: Miss.NOT_FOUND for code in codes}


async def _named_out(tmp_path, context: str) -> list[str]:
    """The references out of the archive its manifest names, for a task with this context."""
    workspace = (await workspace_create(title="Работа")).code
    task = await task_crud.task_create(workspace_code=workspace, title="Ссылки", context=context)
    exported = await export_task(task.code, tmp_path / "refs.utsk")
    return exported.manifest.dangling_refs


async def test_the_archive_holds_the_task_with_everything(rich, tmp_path):
    exported = await export_task(rich.root, tmp_path / "a.utsk")

    with zipfile.ZipFile(exported.path) as archive:
        names = set(archive.namelist())
        tasks = _rows(archive, "tasks")
        links = _rows(archive, "links")
        stages = _rows(archive, "stages")
        journal = _rows(archive, "journal")
        notes = _rows(archive, "notes")
        files = _rows(archive, "files")
        manifest = json.loads(archive.read("manifest.json"))

    assert [row["code"] for row in tasks] == [rich.root, rich.child]
    assert links == [{**links[0], "task_code": rich.child, "parent_code": rich.root}]
    assert {row["code"] for row in stages} == {*rich.stages, rich.child_stage}
    assert {row["code"] for row in journal} == set(rich.entries)
    assert {row["note"]["code"] for row in notes} == {*rich.notes, rich.child_note}
    # One binding per task: the shared file is held by both, its bytes travel once.
    assert sorted((row["binding"]["task_code"], row["binding"]["file_code"]) for row in files) == sorted([
        (rich.root, rich.task_file), (rich.root, rich.note_file), (rich.root, rich.stage_file),
        (rich.root, rich.shared_file), (rich.child, rich.shared_file),
    ])
    assert sum(1 for name in names if name.startswith("files/")) == 4
    assert manifest["root"]["code"] == rich.root
    assert manifest["counts"] == {"tasks": 2, "stages": 3, "journal": 3, "notes": 3, "files": 5}
    assert manifest["dangling_refs"] == [f"TASK@{rich.outside}"]


async def test_a_research_area_and_a_web_page_are_named_as_references_out(db, tmp_path):
    named = await _named_out(
        tmp_path, "Разбор в RESEARCH_AREA@0123456789, страница WEB_PAGE@ABCDEF0123"
    )

    assert named == ["RESEARCH_AREA@0123456789", "WEB_PAGE@ABCDEF0123"]


async def test_every_registered_word_is_named_and_a_picture_as_its_file(db, tmp_path):
    words = [kind.prefix for kind in registered_types()]
    assert WORDS_OF_EVERY_MODULE <= set(words)
    codes = {word: f"{number:010X}" for number, word in enumerate(words, start=1)}
    named_as = {word: "FILE" if word == "IMAGE" else word for word in words}

    named = await _named_out(tmp_path, " ".join(f"{word}@{code}" for word, code in codes.items()))

    assert named == sorted(f"{named_as[word]}@{code}" for word, code in codes.items())


async def test_a_word_registered_after_the_modules_were_imported_is_named(db, tmp_path):
    register_type(LookupType("WIDGET", _no_preview))

    named = await _named_out(tmp_path, "Внешний WIDGET@0123456789")

    assert named == ["WIDGET@0123456789"]


async def test_a_word_nobody_registered_is_not_a_reference(db, tmp_path):
    named = await _named_out(
        tmp_path, "Старые AREA@0123456789 и PAGE@ABCDEF0123, новая research_area@abcdef0123"
    )

    assert named == ["RESEARCH_AREA@ABCDEF0123"]


async def test_neither_the_group_nor_the_workspace_travels(rich, tmp_path):
    exported = await export_task(rich.root, tmp_path / "a.utsk")

    with zipfile.ZipFile(exported.path) as archive:
        tasks = _rows(archive, "tasks")
        raw = b"".join(archive.read(name) for name in archive.namelist() if name.startswith("rows/"))

    assert all("group_code" not in row and "workspace_code" not in row for row in tasks)
    assert rich.group.encode() not in raw


async def test_deleted_subtasks_and_notes_stay_behind(rich, tmp_path):
    exported = await export_task(rich.root, tmp_path / "a.utsk")

    with zipfile.ZipFile(exported.path) as archive:
        content = b"".join(archive.read(name) for name in archive.namelist())

    assert rich.deleted_child.encode() not in content
    assert rich.deleted_note.encode() not in content


async def test_the_bytes_travel_whole(rich, tmp_path):
    exported = await export_task(rich.root, tmp_path / "a.utsk")
    stored = await file_get(rich.task_file)

    with zipfile.ZipFile(exported.path) as archive:
        payload = archive.read(f"files/{rich.task_file}{stored.extension}")

    assert hashlib.sha256(payload).hexdigest() == stored.sha256
    assert payload == file_path(stored).read_bytes()


async def test_a_subtask_travels_alone(rich, tmp_path):
    exported = await export_task(rich.child, tmp_path / "a.utsk")

    with zipfile.ZipFile(exported.path) as archive:
        tasks = _rows(archive, "tasks")
        links = _rows(archive, "links")

    assert [row["code"] for row in tasks] == [rich.child]
    assert links == []


async def test_the_file_is_named_by_the_title(rich, tmp_path):
    exported = await export_task(rich.root, tmp_path / "a.utsk")

    assert exported.file_name == "Перенос задачи.utsk"
