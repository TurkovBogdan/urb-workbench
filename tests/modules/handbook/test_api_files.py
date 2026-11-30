"""HTTP API of a handbook page's files: the list, re-titling, the order, detaching.

The files here are attached through the service, as the uploads do; the person's upload is
``test_upload_holder.py``. A handbook code is refused by name: a handbook holds no files. Every
refusal is checked by the state after it.
"""

from __future__ import annotations

import pytest

from src.modules.core_storage.services.files import file_delete
from src.modules.core_storage.services.ownership import file_owners
from src.modules.handbook.constants import FILE_TITLE_MAX
from src.modules.handbook.crud import file as file_crud
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import page as page_crud
from tests.modules.handbook.file_support import handbook_file_attach_bytes

pytestmark = pytest.mark.db

PAGES = "/internal/handbook/pages"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
async def handbook(client, storage):
    return await handbook_crud.handbook_create(segment="python", title="Python")


@pytest.fixture
async def page(handbook):
    return await page_crud.page_create(parent_code=handbook.code, segment="test", title="Тесты")


async def _order(page_code: str) -> list[str]:
    return [row.file_code for row in await file_crud.handbook_file_list(page_code)]


async def test_the_list_carries_the_binding_and_what_the_storage_knows(client, page):
    image = await handbook_file_attach_bytes(
        page.code, PNG, filename="Схема.png", title="Поток", description="Как идёт запрос"
    )
    text = await handbook_file_attach_bytes(page.code, b"x", filename="x.md")

    response = await client.get(f"{PAGES}/handbook@{page.code.lower()}/files")

    assert response.status_code == 200, response.text
    rows = response.json()
    assert [row["code"] for row in rows] == [f"FILE@{image.file_code}", f"FILE@{text.file_code}"]
    assert {key: rows[0][key] for key in (
        "page_code", "title", "description", "original_filename", "original_extension",
        "mime", "type", "size", "sort",
    )} == {
        "page_code": f"HANDBOOK@{page.code}",
        "title": "Поток",
        "description": "Как идёт запрос",
        "original_filename": "Схема",
        "original_extension": ".png",
        "mime": "image/png",
        "type": "image",
        "size": len(PNG),
        "sort": image.sort,
    }


async def test_a_handbook_code_is_refused_by_name(client, handbook):
    response = await client.get(f"{PAGES}/{handbook.code}/files")

    assert response.status_code == 400
    assert response.json()["code"] == "handbook.file.holder_is_handbook"


async def test_an_unknown_page_is_404(client, handbook):
    response = await client.get(f"{PAGES}/0000000000/files")

    assert response.status_code == 404
    assert response.json()["code"] == "handbook.page.not_found"


async def test_patch_order_and_delete(client, page):
    codes = [
        (await handbook_file_attach_bytes(page.code, bytes([n]), filename=f"{n}.txt")).file_code
        for n in range(2)
    ]

    patched = await client.patch(f"{PAGES}/{page.code}/files/FILE@{codes[0]}", json={"title": "Первый"})
    ordered = await client.put(f"{PAGES}/{page.code}/files/order", json={"codes": [codes[1], codes[0]]})
    foreign = await client.put(f"{PAGES}/{page.code}/files/order", json={"codes": ["0000000000"]})
    detached = await client.delete(f"{PAGES}/{page.code}/files/{codes[1]}")
    missing = await client.patch(f"{PAGES}/{page.code}/files/{codes[1]}", json={"title": "x"})

    assert patched.status_code == 200 and patched.json()["title"] == "Первый"
    assert [row["code"] for row in ordered.json()] == [f"FILE@{codes[1]}", f"FILE@{codes[0]}"]
    assert foreign.status_code == 400 and foreign.json()["code"] == "handbook.file.not_found"
    assert detached.status_code == 204
    assert missing.status_code == 404 and missing.json()["code"] == "handbook.file.not_found"
    assert await _order(page.code) == [codes[0]]
    assert await file_owners(codes[1]) == []


@pytest.mark.parametrize("body", [{"title": "т" * (FILE_TITLE_MAX + 1)}, {"name": "x"}])
async def test_patch_over_the_limit_or_with_an_extra_field_is_422(client, page, body):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="x.png", title="Было")

    response = await client.patch(f"{PAGES}/{page.code}/files/{bound.file_code}", json=body)

    assert response.status_code == 422
    assert (await file_crud.handbook_file_get(page.code, bound.file_code)).title == "Было"


async def test_a_deleted_page_s_files_are_read_but_not_changed(client, page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="x.png")
    await page_crud.page_delete(page.code)

    listed = await client.get(f"{PAGES}/{page.code}/files")
    detached = await client.delete(f"{PAGES}/{page.code}/files/{bound.file_code}")

    assert listed.status_code == 200 and len(listed.json()) == 1
    assert detached.status_code == 409 and detached.json()["code"] == "handbook.page.deleted"
    assert len(await file_owners(bound.file_code)) == 1


async def test_a_soft_deleted_handbook_s_page_files_are_read_but_not_changed(client, handbook, page):
    """The page itself is live, its handbook is not: the soft deletion keeps the files for the
    restore, so no route changes them — and the storage owner stays."""
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="x.png", title="Было")
    await handbook_crud.handbook_delete(handbook.code)

    listed = await client.get(f"{PAGES}/{page.code}/files")
    patched = await client.patch(f"{PAGES}/{page.code}/files/{bound.file_code}", json={"title": "x"})
    ordered = await client.put(f"{PAGES}/{page.code}/files/order", json={"codes": [bound.file_code]})
    detached = await client.delete(f"{PAGES}/{page.code}/files/{bound.file_code}")

    assert listed.status_code == 200 and len(listed.json()) == 1
    for response in (patched, ordered, detached):
        assert response.status_code == 409
        assert response.json()["code"] == "handbook.handbook.deleted"
    assert (await file_crud.handbook_file_get(page.code, bound.file_code)).title == "Было"
    assert len(await file_owners(bound.file_code)) == 1


async def test_patch_of_a_file_the_file_manager_deleted_is_404_and_writes_nothing(client, page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="x.png", title="Было")
    await file_delete(bound.file_code)

    response = await client.patch(f"{PAGES}/{page.code}/files/{bound.file_code}", json={"title": "Стало"})

    assert response.status_code == 404
    assert response.json()["code"] == "handbook.file.not_found"
    assert (await file_crud.handbook_file_get(page.code, bound.file_code)).title == "Было"
