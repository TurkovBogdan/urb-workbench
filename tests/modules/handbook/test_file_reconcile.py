"""The reconciliation of the handbook's storage owners with its binding rows — the same rules as the
tasks' (``tests/modules/tasks/test_file_reconcile.py``), for owners of type ``HANDBOOK``."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import delete, update

from src.core.database import write_scope
from src.core.scheduler.registry import get_registry
from src.core.utils.date import utc_now
from src.modules.core_storage.dto import Owner
from src.modules.core_storage.models import CoreStorageFileOwner
from src.modules.core_storage.services.files import file_get
from src.modules.core_storage.services.ownership import file_owners, file_release
from src.modules.core_storage.services.registration import file_register_bytes
from src.modules.handbook.constants import FILE_OWNER_GRACE
from src.modules.handbook.crud import file as file_crud
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.handbook.models import HandbookFile
from src.modules.handbook.reconcile import reconcile_page_owners
from tests.modules.handbook.file_support import handbook_file_attach_bytes

pytestmark = pytest.mark.db


@pytest.fixture
async def handbook(db, storage):
    return await handbook_crud.handbook_create(segment="python", title="Python")


@pytest.fixture
async def page(handbook):
    return await page_crud.page_create(parent_code=handbook.code, segment="test", title="Тесты")


async def _owners(code: str) -> list[Owner]:
    return [place.owner for place in await file_owners(code)]


async def test_an_owner_without_a_row_is_released_and_the_bound_ones_stay(page):
    orphan = await handbook_file_attach_bytes(page.code, b"orphan", filename="o.txt")
    bound = await handbook_file_attach_bytes(page.code, b"bound", filename="b.txt")
    async with write_scope() as s:
        await s.execute(
            delete(HandbookFile).where(
                HandbookFile.page_code == page.code, HandbookFile.file_code == orphan.file_code
            )
        )
        await s.execute(
            update(CoreStorageFileOwner).values(
                created_at=utc_now() - FILE_OWNER_GRACE - timedelta(minutes=1)
            )
        )

    report = await reconcile_page_owners()

    assert report.released == 1
    assert await _owners(orphan.file_code) == []
    assert (await file_get(orphan.file_code, include_deleted=True)).deleted_at is not None
    assert await _owners(bound.file_code) == [Owner("HANDBOOK", page.code)]


async def test_an_owner_younger_than_the_grace_is_kept(page):
    """An attach in another process has taken its owner and not yet written its row."""
    stored = await file_register_bytes(b"fresh", store="public", owner=Owner("HANDBOOK", page.code))

    assert (await reconcile_page_owners()).released == 0
    assert await _owners(stored.code) == [Owner("HANDBOOK", page.code)]


async def test_soft_deleted_pages_and_handbooks_keep_their_files(handbook, page):
    other = await page_crud.page_create(parent_code=handbook.code, segment="style", title="Стиль")
    on_page = await handbook_file_attach_bytes(page.code, b"page", filename="n.txt")
    on_other = await handbook_file_attach_bytes(other.code, b"other", filename="o.txt")
    await page_crud.page_delete(page.code)
    await handbook_crud.handbook_delete(handbook.code)

    assert (await reconcile_page_owners()).released == 0
    assert await _owners(on_page.file_code) == [Owner("HANDBOOK", page.code)]
    assert await _owners(on_other.file_code) == [Owner("HANDBOOK", other.code)]


async def test_a_task_owner_is_not_ours_to_release(page):
    stored = await file_register_bytes(b"task", store="public", owner=Owner("TASK", "AAAAAAAAAA"))

    assert (await reconcile_page_owners()).released == 0
    assert await _owners(stored.code) == [Owner("TASK", "AAAAAAAAAA")]


async def test_a_row_whose_owner_is_gone_is_reported_not_repaired(page):
    bound = await handbook_file_attach_bytes(page.code, b"unheld", filename="u.txt")
    await file_release(bound.file_code, Owner("HANDBOOK", page.code))
    await file_register_bytes(b"unheld", store="public", owner=Owner("TASK", "AAAAAAAAAA"))

    report = await reconcile_page_owners()

    assert report.unheld == [(page.code, bound.file_code)]
    assert await file_crud.handbook_file_get(page.code, bound.file_code) is not None


def test_the_reconciliation_is_scheduled_hourly():
    from fastapi import FastAPI

    from src.core.config import Config
    from src.modules.handbook.module import HandbookModule

    HandbookModule().configure(FastAPI(), Config())

    task = get_registry().get("handbook", "file_owners")
    assert task is not None and task.schedule == "30 * * * *"
