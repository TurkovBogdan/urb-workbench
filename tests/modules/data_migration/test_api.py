"""The HTTP side: the archive goes up as the request body, a run answers its copy, its archive and
its plan, pieces walk it to the end; refusals come with their codes and write nothing; a page of
another site is refused."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select

from src.core.database import session_scope
from src.modules.core_transfer.errors import UPLOAD_NOT_FOUND
from src.modules.data_migration import errors
from src.modules.data_migration.tables import TABLES
from src.modules.research.models import Research
from src.modules.web_search.models import WebSearchPage

from tests.modules.data_migration import snapshots
from tests.modules.data_migration.conftest import BASE

pytestmark = pytest.mark.db

FOREIGN = {"Origin": "https://elsewhere.example"}


async def _upload(client, path: Path) -> dict:
    answer = await client.post(
        f"{BASE}/uploads", params={"filename": path.name}, content=path.read_bytes()
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _walk(client, code: str) -> list[dict]:
    pieces = []
    while True:
        answer = await client.post(f"{BASE}/runs/{code}/pieces")
        assert answer.status_code == 200, answer.text
        pieces.append(answer.json())
        if answer.json()["finished"]:
            return pieces


async def _count(model) -> int:
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()


def _files(uploads_folder: Path) -> list[Path]:
    folder = uploads_folder / "data_migration" / "import"
    return sorted(folder.iterdir()) if folder.is_dir() else []


async def test_an_upload_lands_in_the_module_s_folder_and_starts_nothing(
    client, copies, world_archive, uploads_folder
):
    path, _ = world_archive

    body = await _upload(client, path)

    assert body["file_name"] == path.name
    assert body["size"] == path.stat().st_size
    stored = uploads_folder / "data_migration" / "import" / f"{body['upload_id']}.urbk"
    assert stored.read_bytes() == path.read_bytes()
    assert copies.taken == []
    assert await _count(WebSearchPage) == 0


async def test_an_import_runs_from_its_upload_to_the_end(
    client, copies, world_archive, uploads_folder
):
    path, _ = world_archive
    upload = await _upload(client, path)

    answer = await client.post(f"{BASE}/runs", json={"upload_id": upload["upload_id"]})

    assert answer.status_code == 200, answer.text
    run = answer.json()
    assert run["backup"] == str(copies.taken[0])
    assert run["archive"] == {
        "file_name": path.name,
        "archive_id": "01JDZ6K3W7Y4R2M5N8P0Q1S3T5",
        "created_at": "2026-11-30 01:33:53",
        "install_id": "01M2QQD2K9AABQ4FMZVHW6CF8H",
        "app_version": "1.2.0",
    }
    build, _ = snapshots.world()
    assert run["tables"] == [
        {"table": table.name, "total": len(build.rows[table.name])} for table in TABLES
    ]

    pieces = await _walk(client, run["code"])

    assert pieces[-1]["finished"] is True
    assert sum(piece["added"] for piece in pieces) == 31
    assert sum(piece["skipped"] for piece in pieces) == 3
    assert await _count(Research) == 3
    assert _files(uploads_folder) == []


async def test_a_refused_archive_is_a_bad_request_with_its_code_and_writes_nothing(
    client, copies, tmp_path, uploads_folder
):
    build, _ = snapshots.world()
    first = build.rows["web_search_query"][0]
    build.rows["web_search_query"].append({**first, "code": first["code"][:10] + "f" * 12})
    upload = await _upload(client, snapshots.write(tmp_path / "twins.urbk", build))

    answer = await client.post(f"{BASE}/runs", json={"upload_id": upload["upload_id"]})

    assert answer.status_code == 400
    assert answer.json()["code"] == errors.ARCHIVE_CODE_COLLISION
    assert answer.json()["params"]["table"] == "web_search_query"
    assert copies.taken == []
    assert await _count(WebSearchPage) == 0
    assert _files(uploads_folder) == []


async def test_a_snapshot_cut_short_is_refused_as_damaged_and_writes_nothing(
    client, copies, world_archive, tmp_path, uploads_folder
):
    path, _ = world_archive
    cut = tmp_path / "cut.urbk"
    cut.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    upload = await _upload(client, cut)

    answer = await client.post(f"{BASE}/runs", json={"upload_id": upload["upload_id"]})

    assert answer.status_code == 400
    assert answer.json()["code"] == errors.ARCHIVE_DAMAGED
    assert copies.taken == []
    assert await _count(WebSearchPage) == 0
    assert _files(uploads_folder) == []


async def test_an_inventory_mismatch_answers_with_string_params(client, copies, tmp_path):
    build, _ = snapshots.world()
    breakage = snapshots.Breakage(extra_entries={"pages/planted.md": b"planted"})
    path = snapshots.write(tmp_path / "planted.urbk", build, breakage=breakage)
    upload = await _upload(client, path)

    answer = await client.post(f"{BASE}/runs", json={"upload_id": upload["upload_id"]})

    assert answer.status_code == 400
    assert answer.json()["code"] == errors.ARCHIVE_INVENTORY_MISMATCH
    assert answer.json()["params"] == {"missing": "", "extra": "pages/planted.md", "twice": ""}


async def test_a_refused_copy_is_a_conflict_and_keeps_the_upload(
    client, copies, world_archive, uploads_folder
):
    path, _ = world_archive
    upload = await _upload(client, path)
    copies.refusal = "no room on the disk"

    answer = await client.post(f"{BASE}/runs", json={"upload_id": upload["upload_id"]})

    assert answer.status_code == 409
    assert answer.json()["code"] == errors.BACKUP_REFUSED
    assert answer.json()["params"] == {"reason": "no room on the disk"}
    assert await _count(WebSearchPage) == 0
    assert len(_files(uploads_folder)) == 2


async def test_an_unknown_upload_is_not_found(client, copies):
    answer = await client.post(f"{BASE}/runs", json={"upload_id": "01JDZ6K3W7Y4R2M5N8P0Q1S3T5"})

    assert answer.status_code == 404
    assert answer.json()["code"] == UPLOAD_NOT_FOUND


async def test_a_piece_of_a_run_that_is_gone_is_not_found(client, copies):
    answer = await client.post(f"{BASE}/runs/0123456789/pieces")

    assert answer.status_code == 404
    assert answer.json()["code"] == errors.RUN_NOT_FOUND


async def test_an_upload_given_back_is_removed(client, copies, world_archive, uploads_folder):
    path, _ = world_archive
    upload = await _upload(client, path)

    answer = await client.delete(f"{BASE}/uploads/{upload['upload_id']}")

    assert answer.status_code == 204
    assert _files(uploads_folder) == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/uploads"),
        ("delete", "/uploads/01JDZ6K3W7Y4R2M5N8P0Q1S3T5"),
        ("post", "/runs"),
        ("post", "/runs/0123456789/pieces"),
    ],
)
async def test_a_page_of_another_site_is_refused(
    client, copies, world_archive, uploads_folder, method, path
):
    archive, _ = world_archive
    options = {"headers": FOREIGN}
    if path == "/uploads":
        options["content"] = archive.read_bytes()
    if path == "/runs":
        options["json"] = {"upload_id": "01JDZ6K3W7Y4R2M5N8P0Q1S3T5"}

    answer = await getattr(client, method)(f"{BASE}{path}", **options)

    assert answer.status_code == 403
    assert answer.json()["code"] == "origin_refused"
    assert _files(uploads_folder) == []
