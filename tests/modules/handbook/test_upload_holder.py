"""The person's upload into a handbook page: ``POST /storage/upload?holder=HANDBOOK@…`` with the
file as the body.

The route is ``core_storage_upload``'s; the holder ``HANDBOOK@`` is this module's
(``file_holders.py``), registered as ``HandbookModule.configure`` does. Only a live page of a live
handbook takes a file; a handbook code is refused by name. Every refusal is checked by the state
after it — no stored file, no binding, no spare bytes in the storage's temporary folder.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from src.core.api import register_exception_handlers
from src.core.database import session_scope
from src.core.router.storage import STORAGE_PREFIX
from src.modules.core_storage import settings as storage_settings
from src.modules.core_storage.models import CoreStorageFile
from src.modules.core_storage_upload.api import router as upload_router
from src.modules.core_storage_upload.constants import ROUTER_PREFIX as UPLOAD_PREFIX
from src.modules.core_storage_upload.services import holders as upload_holders
from src.modules.handbook.api import router as handbook_router
from src.modules.handbook.crud import file as file_crud
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.handbook.file_holders import register_file_holders

pytestmark = pytest.mark.db

PAGES = "/internal/handbook/pages"
UPLOAD = f"{STORAGE_PREFIX}{UPLOAD_PREFIX}/upload"
# The app's own page, as the test client's host names it: the upload takes a browser's request
# only from there.
OWN_PAGE = {"Origin": "http://test"}
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
MB = 1024 * 1024


@pytest.fixture
async def client(db, monkeypatch: pytest.MonkeyPatch):
    """The module's routes and the upload's, and the holder the module registers, in fresh
    registries — as the assembled app has them."""
    monkeypatch.setattr(upload_holders, "_holders", {})
    register_file_holders()
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(handbook_router, prefix="/internal/handbook")
    app.include_router(upload_router, prefix=f"{STORAGE_PREFIX}{UPLOAD_PREFIX}")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def handbook(client, storage):
    return await handbook_crud.handbook_create(segment="python", title="Python")


@pytest.fixture
async def page(handbook):
    return await page_crud.page_create(parent_code=handbook.code, segment="test", title="Тесты")


async def _stored_count() -> int:
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(CoreStorageFile))).scalar_one()


def _spare_files(storage) -> list[str]:
    return [path.name for path in storage.tmp.rglob("*") if path.is_file()]


class _UnreadBody:
    """A request body that must not be read: a refusal due before the body pulls nothing."""

    def __init__(self) -> None:
        self.pulled = False

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        self.pulled = True
        raise AssertionError("the body was read before the refusal")


async def _upload(client, page_code: str, data, *, headers=None, **query):
    return await client.post(
        UPLOAD,
        params={"holder": f"HANDBOOK@{page_code}", **query},
        content=data,
        headers={**OWN_PAGE, **(headers or {})},
    )


async def test_the_body_becomes_a_file_of_the_page_under_its_own_name(client, page, storage):
    response = await _upload(client, page.code, PNG, filename="Схема потока.png", title="Поток")

    assert response.status_code == 201, response.text
    row = response.json()
    assert {key: row[key] for key in (
        "page_code", "title", "original_filename", "original_extension", "type", "size",
    )} == {
        "page_code": f"HANDBOOK@{page.code}",
        "title": "Поток",
        "original_filename": "Схема потока",
        "original_extension": ".png",
        "type": "image",
        "size": len(PNG),
    }
    assert [f"FILE@{one.file_code}" for one in await file_crud.handbook_file_list(page.code)] == [row["code"]]
    assert _spare_files(storage) == []


async def test_the_same_bytes_again_are_refused_with_the_file_they_are(client, page):
    first = await _upload(client, page.code, PNG, filename="схема.png")

    again = await _upload(client, page.code, PNG, filename="копия.png")

    assert again.status_code == 409
    body = again.json()
    assert body["code"] == "handbook.file.already_attached"
    assert body["params"] == {"file": first.json()["code"], "name": "схема.png", "type": "image"}
    assert len(await file_crud.handbook_file_list(page.code)) == 1
    assert await _stored_count() == 1


async def test_a_handbook_takes_no_file(client, handbook):
    response = await _upload(client, handbook.code, PNG, filename="x.png")

    assert response.status_code == 400
    assert response.json()["code"] == "handbook.file.holder_is_handbook"
    assert await _stored_count() == 0


async def test_a_deleted_page_takes_no_file(client, page):
    await page_crud.page_delete(page.code)

    response = await _upload(client, page.code, PNG, filename="x.png")

    assert response.status_code == 409
    assert response.json()["code"] == "handbook.page.deleted"
    assert await file_crud.handbook_file_list(page.code) == []
    assert await _stored_count() == 0


async def test_a_page_of_a_deleted_handbook_takes_no_file(client, handbook, page):
    await handbook_crud.handbook_delete(handbook.code)

    response = await _upload(client, page.code, PNG, filename="x.png")

    assert response.status_code == 409
    assert response.json()["code"] == "handbook.handbook.deleted"
    assert await _stored_count() == 0


async def test_an_unknown_page_is_404(client, handbook):
    response = await _upload(client, "0000000000", PNG, filename="x.png")

    assert response.status_code == 404
    assert response.json()["code"] == "handbook.page.not_found"
    assert await _stored_count() == 0


async def test_the_person_needs_no_mount_to_upload(client, page, workspace):
    """The agent writes only where a mount lets it; the person's page needs none."""
    response = await _upload(client, page.code, b"x", filename="x.txt")

    assert response.status_code == 201, response.text


async def test_a_body_announced_over_the_ceiling_is_413_before_a_byte_is_read(
    client, page, storage, monkeypatch
):
    monkeypatch.setattr(storage_settings, "_current", SimpleNamespace(max_file_size_mb=1))
    body = _UnreadBody()

    response = await _upload(
        client, page.code, body, filename="big.bin", headers={"Content-Length": str(MB + 1)}
    )

    assert body.pulled is False
    assert response.status_code == 413
    assert response.json()["code"] == "core_storage_upload.file.too_large"
    assert response.json()["params"] == {"limit": MB, "limit_mb": 1}
    assert await file_crud.handbook_file_list(page.code) == []
    assert await _stored_count() == 0
    assert _spare_files(storage) == []


async def test_a_stream_running_past_the_ceiling_is_413_and_nothing_is_stored(
    client, page, storage, monkeypatch
):
    monkeypatch.setattr(storage_settings, "_current", SimpleNamespace(max_file_size_mb=1))

    async def chunks():
        for _ in range(3):
            yield b"x" * (MB // 2 + 1)

    response = await _upload(client, page.code, chunks(), filename="big.bin")

    assert response.status_code == 413
    assert response.json()["code"] == "core_storage_upload.file.too_large"
    assert await file_crud.handbook_file_list(page.code) == []
    assert await _stored_count() == 0
    assert _spare_files(storage) == []


@pytest.mark.parametrize(
    ("field", "value", "code", "params"),
    [
        ("filename", "схема\x00.png", "core_storage_upload.filename.control_character", None),
        ("filename", "схема\r.png", "core_storage_upload.filename.control_character", None),
        ("title", "Поток\x00", "handbook.file.control_character", {"field": "title"}),
        ("description", "как\x00идёт", "handbook.file.control_character", {"field": "description"}),
    ],
)
async def test_a_control_character_is_400_before_the_body(
    client, page, storage, field, value, code, params
):
    body = _UnreadBody()

    response = await _upload(
        client,
        page.code,
        body,
        headers={"Content-Length": "16"},
        **{"filename": "x.png", field: value},
    )

    assert body.pulled is False
    assert response.status_code == 400
    assert response.json()["code"] == code
    assert response.json()["params"] == params
    assert await file_crud.handbook_file_list(page.code) == []
    assert await _stored_count() == 0
    assert _spare_files(storage) == []


async def test_a_retitle_with_a_nul_is_400_and_changes_nothing(client, page):
    first = await _upload(client, page.code, PNG, filename="схема.png", title="Было")
    file_code = first.json()["code"]

    response = await client.patch(f"{PAGES}/{page.code}/files/{file_code}", json={"description": "x\x00"})

    assert response.status_code == 400
    assert response.json()["code"] == "handbook.file.control_character"
    rows = await file_crud.handbook_file_list(page.code)
    assert [(row.title, row.description) for row in rows] == [("Было", "")]


async def test_a_page_of_another_site_is_refused_before_the_body(client, page):
    response = await _upload(
        client, page.code, PNG, filename="x.png", headers={"Origin": "http://evil.example"}
    )

    assert response.status_code == 403
    assert response.json()["code"] == "origin_refused"
    assert await _stored_count() == 0


async def test_a_request_with_no_page_and_no_token_is_401_and_stores_nothing(client, page):
    response = await client.post(
        UPLOAD, params={"holder": f"HANDBOOK@{page.code}", "filename": "x.png"}, content=PNG
    )

    assert response.status_code == 401
    assert response.json()["code"] == "core_storage_upload.request.unauthorized"
    assert await file_crud.handbook_file_list(page.code) == []
    assert await _stored_count() == 0
