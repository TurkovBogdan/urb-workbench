"""Files of a handbook page through the service, and what each deletion does to them in the
storage.

The holder is a page, never a handbook — their codes share ``HANDBOOK@``. A soft deletion of a
page or a handbook keeps the files for a restore; the CRUD's hard deletions (no surface reaches
them) still release the storage owners. Every test reads the binding rows and the storage owners
back. A file from bytes goes the uploads' way — spooled, then ``handbook_file_attach_spooled``
(``file_support.py``).
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import func, select

from src.core.database import session_scope
from src.modules.core_storage.dto import Owner
from src.modules.core_storage.models import CoreStorageFile
from src.modules.core_storage.services.files import file_delete, file_get
from src.modules.core_storage.services.ownership import file_owners
from src.modules.core_storage.services.registration import file_register_bytes
from src.modules.core_storage_upload.services import holders as upload_holders
from src.modules.core_storage_upload.services.intake import upload_stream
from src.modules.handbook import files as handbook_files
from src.modules.handbook.constants import SORT_DEFAULT, SORT_STEP
from src.modules.handbook.crud import file as file_crud
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.handbook.errors import (
    FILE_ALREADY_ATTACHED,
    FILE_FOREIGN_STORE,
    FILE_HOLDER_IS_HANDBOOK,
    FILE_NOT_FOUND,
    FILE_NOT_STORED,
    HANDBOOK_DELETED,
    PAGE_DELETED,
    HandbookRuleError,
)
from src.modules.handbook.file_holders import register_file_holders
from tests.modules.handbook.file_support import handbook_file_attach_bytes

pytestmark = pytest.mark.db

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture
async def handbook(db, storage):
    return await handbook_crud.handbook_create(segment="python", title="Python")


@pytest.fixture
async def page(handbook):
    return await page_crud.page_create(parent_code=handbook.code, segment="test", title="Тесты")


async def _stored_count() -> int:
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(CoreStorageFile))).scalar_one()


async def _owners(code: str) -> list[Owner]:
    return [place.owner for place in await file_owners(code)]


async def _released(code: str) -> bool:
    return await _owners(code) == [] and (await file_get(code, include_deleted=True)).deleted_at is not None


def _owner(page) -> Owner:
    return Owner(type="HANDBOOK", id=page.code)


async def test_attach_stores_the_file_for_the_page_at_the_end(page):
    first = await handbook_file_attach_bytes(page.code, PNG, filename="flow.PNG")
    second = await handbook_file_attach_bytes(
        page.code, b"# x", filename="x.md", title="Пример", description="Как писать"
    )

    assert (first.sort, second.sort) == (SORT_DEFAULT, SORT_DEFAULT - SORT_STEP)
    assert await _owners(first.file_code) == [_owner(page)]
    assert (await file_get(first.file_code)).store == "public"
    views = await handbook_files.handbook_file_views(page.code)
    assert [(v.binding.title, v.original_filename, v.original_extension) for v in views] == [
        ("", "flow", ".PNG"),
        ("Пример", "x", ".md"),
    ]


async def test_a_handbook_code_is_refused_by_name_and_nothing_is_stored(handbook, page):
    with pytest.raises(HandbookRuleError) as refused:
        await handbook_file_attach_bytes(handbook.code, PNG, filename="x.png")

    assert refused.value.code == FILE_HOLDER_IS_HANDBOOK
    assert await _stored_count() == 0


async def test_a_deleted_page_takes_no_file(page):
    await page_crud.page_delete(page.code)

    with pytest.raises(HandbookRuleError) as refused:
        await handbook_file_attach_bytes(page.code, PNG, filename="x.png")

    assert refused.value.code == PAGE_DELETED
    assert await _stored_count() == 0


async def test_the_same_content_twice_is_refused_and_keeps_the_owner(page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png")

    with pytest.raises(HandbookRuleError) as refused:
        await handbook_file_attach_bytes(page.code, PNG, filename="b.png")

    assert refused.value.code == FILE_ALREADY_ATTACHED
    assert [row.file_code for row in await file_crud.handbook_file_list(page.code)] == [bound.file_code]
    assert await _owners(bound.file_code) == [_owner(page)]
    names = {p.owner: (p.original_filename, p.original_extension) for p in await file_owners(bound.file_code)}
    assert names == {_owner(page): ("a", ".png")}


async def test_the_same_content_after_the_file_manager_deleted_it_brings_the_binding_back(page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png", title="Схема")
    await file_delete(bound.file_code)
    assert await handbook_files.handbook_file_views(page.code) == []

    back = await handbook_file_attach_bytes(page.code, PNG, filename="b.png", title="Новая")

    assert (back.file_code, back.title) == (bound.file_code, "Схема")
    assert [v.binding.file_code for v in await handbook_files.handbook_file_views(page.code)] == [
        bound.file_code
    ]
    assert await _owners(bound.file_code) == [_owner(page)]


async def test_one_file_in_two_pages_has_two_owners(handbook, page):
    other = await page_crud.page_create(parent_code=handbook.code, segment="style", title="Стиль")
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png")

    again = await handbook_files.handbook_file_attach_existing(other.code, bound.file_code)

    assert again.file_code == bound.file_code
    assert {o.id for o in await _owners(bound.file_code)} == {page.code, other.code}
    with pytest.raises(HandbookRuleError) as refused:
        await handbook_files.handbook_file_attach_existing(other.code, bound.file_code)
    assert refused.value.code == FILE_ALREADY_ATTACHED
    with pytest.raises(HandbookRuleError) as missing:
        await handbook_files.handbook_file_attach_existing(other.code, "ABCDEF0123")
    assert missing.value.code == FILE_NOT_STORED


async def test_a_binding_refused_after_the_storage_gives_the_owner_back(page, monkeypatch):
    async def refuse(**_):
        raise HandbookRuleError(PAGE_DELETED, "deleted meanwhile")

    monkeypatch.setattr(file_crud, "handbook_file_create", refuse)

    with pytest.raises(HandbookRuleError):
        await handbook_file_attach_bytes(page.code, PNG, filename="x.png")

    async with session_scope() as s:
        stored = (await s.execute(select(CoreStorageFile))).scalars().all()
    assert len(stored) == 1 and await _released(stored[0].code)


async def test_edit_reorder_and_detach(page):
    codes = [
        (await handbook_file_attach_bytes(page.code, bytes([n]), filename=f"{n}.txt")).file_code
        for n in range(3)
    ]

    row = await file_crud.handbook_file_update(page.code, codes[0], description="Что внутри")
    await file_crud.handbook_file_reorder(page.code, [codes[2]])
    with pytest.raises(HandbookRuleError) as refused:
        await file_crud.handbook_file_reorder(page.code, ["0000000000"])

    assert (row.title, row.description) == ("", "Что внутри")
    assert refused.value.code == FILE_NOT_FOUND
    assert [r.file_code for r in await file_crud.handbook_file_list(page.code)] == [codes[2], codes[0], codes[1]]

    assert await handbook_files.handbook_file_detach(page.code, codes[1]) is True
    assert await handbook_files.handbook_file_detach(page.code, codes[1]) is False
    assert await _released(codes[1])
    assert {r.page_code for r in await file_crud.handbook_file_list_by_file(codes[0])} == {page.code}


# ── deletions ─────────────────────────────────────────────────────────────────


async def test_a_soft_deleted_page_keeps_its_files_and_comes_back_with_them(page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png")

    await page_crud.page_delete(page.code)

    assert await _owners(bound.file_code) == [_owner(page)]
    await page_crud.page_restore(page.code)
    assert [row.file_code for row in await file_crud.handbook_file_list(page.code)] == [bound.file_code]


async def test_a_soft_deleted_handbook_keeps_its_pages_files(handbook, page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png")

    await handbook_crud.handbook_delete(handbook.code)

    assert await _owners(bound.file_code) == [_owner(page)]


async def test_a_page_of_a_soft_deleted_handbook_takes_and_gives_up_no_file(handbook, page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png")
    await handbook_crud.handbook_delete(handbook.code)

    with pytest.raises(HandbookRuleError) as attach_refused:
        await handbook_file_attach_bytes(page.code, b"new", filename="b.txt")
    with pytest.raises(HandbookRuleError) as detach_refused:
        await handbook_files.handbook_file_detach(page.code, bound.file_code)

    assert attach_refused.value.code == detach_refused.value.code == HANDBOOK_DELETED
    assert await _stored_count() == 1
    assert [row.file_code for row in await file_crud.handbook_file_list(page.code)] == [bound.file_code]
    assert await _owners(bound.file_code) == [_owner(page)]


async def test_a_file_of_another_store_is_refused_and_nothing_is_written(page):
    private = await file_register_bytes(b"secret", store="private", owner=Owner("other", "1"))

    with pytest.raises(HandbookRuleError) as refused:
        await handbook_files.handbook_file_attach_existing(page.code, private.code)

    assert refused.value.code == FILE_FOREIGN_STORE
    assert await file_crud.handbook_file_list(page.code) == []
    assert await _owners(private.code) == [Owner("other", "1")]


async def test_an_attach_racing_a_detach_of_the_same_file_leaves_pairs(page, monkeypatch):
    """The attach is stopped after the storage took the file and before its row; the detach
    started then must wait for it, or it releases the owner the attach's row would stand on."""
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png")
    reached, go = asyncio.Event(), asyncio.Event()
    real_create = file_crud.handbook_file_create

    async def paused(**kwargs):
        reached.set()
        await go.wait()
        return await real_create(**kwargs)

    monkeypatch.setattr(file_crud, "handbook_file_create", paused)
    attaching = asyncio.create_task(
        handbook_file_attach_bytes(page.code, PNG, filename="b.png")
    )
    await reached.wait()
    detaching = asyncio.create_task(handbook_files.handbook_file_detach(page.code, bound.file_code))
    await asyncio.wait([detaching], timeout=0.5)
    go.set()
    attached, detached = await asyncio.gather(attaching, detaching, return_exceptions=True)

    bound_now = bool(await file_crud.handbook_file_list(page.code))
    held_now = bool(await _owners(bound.file_code))
    assert bound_now == held_now
    assert isinstance(attached, HandbookRuleError) and detached is True and not bound_now


async def test_an_upload_still_streaming_does_not_hold_the_page(page, storage, monkeypatch):
    """A lock held over the stream would keep the detach waiting until the upload ends — here
    never, the gate is still shut. The upload goes the application's way: through the holder this
    module registers in ``core_storage_upload``."""
    monkeypatch.setattr(upload_holders, "_holders", {})
    register_file_holders()
    other = await handbook_file_attach_bytes(page.code, b"other", filename="o.txt")
    started, gate = asyncio.Event(), asyncio.Event()

    async def slow_body():
        yield b"first part "
        started.set()
        await gate.wait()
        yield b"the rest"

    uploading = asyncio.create_task(
        upload_stream(f"HANDBOOK@{page.code}", slow_body(), payload={}, filename="slow.txt")
    )
    await started.wait()

    detached = await asyncio.wait_for(handbook_files.handbook_file_detach(page.code, other.file_code), 2.0)
    gate.set()
    uploaded = (await uploading)["code"].removeprefix("FILE@")

    assert detached is True
    assert [row.file_code for row in await file_crud.handbook_file_list(page.code)] == [uploaded]
    assert await _owners(uploaded) == [_owner(page)]
    assert [path for path in storage.tmp.rglob("*") if path.is_file()] == []


@pytest.mark.parametrize(
    ("field", "value"),
    [("title", "Схема\x00"), ("title", "две\nстроки"), ("description", "звонок\x07")],
)
async def test_a_control_character_is_refused_by_the_service_before_the_storage(
    page, field, value
):
    from src.modules.handbook.errors import FILE_CONTROL_CHARACTER

    with pytest.raises(HandbookRuleError) as refused:
        await handbook_file_attach_bytes(page.code, PNG, filename="x.png", **{field: value})

    assert refused.value.code == FILE_CONTROL_CHARACTER
    assert refused.value.params == {"field": field}
    assert await _stored_count() == 0
    assert await file_crud.handbook_file_list(page.code) == []


async def test_a_retitle_with_a_control_character_changes_nothing(page):
    from src.modules.handbook.errors import FILE_CONTROL_CHARACTER

    bound = await handbook_file_attach_bytes(page.code, PNG, filename="x.png", title="Было")

    with pytest.raises(HandbookRuleError) as refused:
        await handbook_files.handbook_file_retitle(page.code, bound.file_code, title="Ста\x00ло")

    assert refused.value.code == FILE_CONTROL_CHARACTER
    assert (await file_crud.handbook_file_get(page.code, bound.file_code)).title == "Было"


async def test_an_upload_is_hashed_once(page, storage, monkeypatch):
    import hashlib
    from types import SimpleNamespace

    from src.modules.core_storage.services import registration

    made: list[object] = []

    def counted(*args):
        digest = hashlib.sha256(*args)
        made.append(digest)
        return digest

    monkeypatch.setattr(registration, "hashlib", SimpleNamespace(sha256=counted))

    bound = await handbook_file_attach_bytes(page.code, b"part one, part two", filename="two.txt")

    assert len(made) == 1
    assert (await file_get(bound.file_code)).sha256 == hashlib.sha256(b"part one, part two").hexdigest()


async def test_the_files_list_costs_the_same_statements_for_any_number_of_files(handbook, page):
    from sqlalchemy import event

    from src.core.database import get_engine

    other = await page_crud.page_create(parent_code=handbook.code, segment="many", title="Много")
    for n in range(2):
        await handbook_file_attach_bytes(page.code, PNG + bytes([n]), filename=f"{n}.png")
    for n in range(12):
        await handbook_file_attach_bytes(other.code, PNG + bytes([100 + n]), filename=f"{n}.png")

    async def statements(page_code: str) -> tuple[int, int]:
        seen: list[str] = []

        def count(conn, cursor, statement, *args):
            seen.append(statement)

        sync_engine = get_engine().sync_engine
        event.listen(sync_engine, "before_cursor_execute", count)
        try:
            views = await handbook_files.handbook_file_views(page_code)
        finally:
            event.remove(sync_engine, "before_cursor_execute", count)
        return len(seen), len(views)

    few_statements, few_views = await statements(page.code)
    many_statements, many_views = await statements(other.code)

    assert (few_views, many_views) == (2, 12)
    assert few_statements == many_statements
    names = [view.original_filename for view in await handbook_files.handbook_file_views(other.code)]
    assert names == [str(n) for n in range(12)]


async def test_a_hard_deleted_branch_releases_the_files_of_every_page_in_it(handbook, page):
    child = await page_crud.page_create(parent_code=page.code, segment="fixtures", title="Фикстуры")
    sibling = await page_crud.page_create(parent_code=handbook.code, segment="style", title="Стиль")
    on_page = await handbook_file_attach_bytes(page.code, b"1", filename="1.txt")
    on_child = await handbook_file_attach_bytes(child.code, b"2", filename="2.txt")
    kept = await handbook_file_attach_bytes(sibling.code, b"3", filename="3.txt")

    assert await page_crud.page_delete(page.code, with_branch=True, hard=True) is True

    assert await _released(on_page.file_code)
    assert await _released(on_child.file_code)
    assert await _owners(kept.file_code) == [_owner(sibling)]


async def test_a_hard_deleted_handbook_releases_its_pages_files(handbook, page):
    bound = await handbook_file_attach_bytes(page.code, PNG, filename="a.png")

    assert await handbook_crud.handbook_delete(handbook.code, hard=True) is True

    assert await _released(bound.file_code)
    assert await file_crud.handbook_file_list(page.code) == []
