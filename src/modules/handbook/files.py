"""Files of a handbook page — the service the agent's tools and the uploads build on.

The bytes arrive through ``core_storage_upload``, already spooled
(``handbook_file_attach_spooled``, called by the holder this module registers there —
``file_holders.py``); a file stored already is bound by its code.

The same two steps as a task's files (``tasks/files.py``), in two transactions, the storage never
called from inside a ``write_scope`` of ours: every refusal known up front first — a handbook code
instead of a page's, a page that is deleted or absent, a page of a deleted handbook, an over-long
title, a file the page holds already, a file of another store — then the storage takes the file
for the page, then the binding row is written. A refusal at the row gives the owner back, unless
the page does hold the file.

Each operation runs under the page's lock (``file_owner.page_files_lock``), so nothing else of
the same page removes the row or releases the owner between the steps; the lock serialises
within the backend process — the one process there is. An upload's bytes arrive before the lock is
taken: the lock covers the storage and the row, never the network. The same bytes again behave as
in a task: a page holding the file refuses and nothing changes; a page whose binding stayed while
the file manager deleted the file gets it back, and the answer is the binding as it was.

Whether the agent may write in this handbook at all is the mount's
(``handbook.rules.agent_may_write``) and is asked by the agent surface before it calls here; the
person's interface needs no mount. Codes are bare on the way in and out.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.core_storage.dto import FileOwner, SpooledFile, StoredFile
from src.modules.core_storage.errors import FileNotFound
from src.modules.core_storage.services.files import file_get, file_get_many
from src.modules.core_storage.services.ownership import file_attach, file_owners_many
from src.modules.core_storage.services.registration import file_register_spooled
from src.modules.handbook.codes import tagged
from src.modules.handbook.constants import FILE_STORE
from src.modules.handbook.crud import file as file_crud
from src.modules.handbook.errors import FILE_FOREIGN_STORE, FILE_NOT_STORED, HandbookRuleError
from src.modules.handbook.file_owner import page_files_lock, page_owner, release_page_file
from src.modules.handbook.models import HandbookFile


@dataclass(frozen=True)
class HandbookFileView:
    """A file as the page shows it: the binding, the stored bytes, the name it came under here."""

    binding: HandbookFile
    stored: StoredFile
    original_filename: str
    original_extension: str


async def handbook_file_attach_spooled(
    page_code: str,
    spooled: SpooledFile,
    *,
    filename: str = "",
    title: str = "",
    description: str = "",
) -> HandbookFile:
    """Store a file ``core_storage.file_spool`` wrote and bind it to the page, at the end of its
    files.

    The bytes were written before this call, OUTSIDE the page's lock, as a task's are
    (``tasks.files.task_file_attach_spooled``): the page's other file operations do not wait on a
    slow client. Under the lock the checks run, the file is registered by the counts the spool
    made, and bound.
    """
    async with page_files_lock(page_code):
        await file_crud.handbook_file_check(page_code, title=title, description=description)
        hidden = await _hidden_files(page_code)
        stored = await file_register_spooled(
            spooled, store=FILE_STORE, owner=page_owner(page_code), filename=filename
        )
        return await _bind(page_code, stored.code, title, description, hidden=hidden)


async def handbook_file_attach_existing(
    page_code: str,
    file_code: str,
    *,
    filename: str | None = None,
    title: str = "",
    description: str = "",
) -> HandbookFile:
    """Bind a file the storage already holds; ``filename=None`` takes the name it came under
    elsewhere. A deleted file, like an absent one, is refused; so is a file of a store other
    than the handbook's — it would be bound and never served."""
    try:
        stored = await file_get(file_code)
    except FileNotFound as error:
        raise HandbookRuleError(
            FILE_NOT_STORED, f"No stored file {tagged(FILE_CODE_PREFIX, file_code)}."
        ) from error
    if stored.store != FILE_STORE:
        raise HandbookRuleError(
            FILE_FOREIGN_STORE,
            f"{tagged(FILE_CODE_PREFIX, stored.code)} lies in the {stored.store!r} store — "
            f"a handbook page holds files of {FILE_STORE!r} only.",
        )
    async with page_files_lock(page_code):
        await file_crud.handbook_file_check(
            page_code, file_code=stored.code, title=title, description=description
        )
        await file_attach(stored.code, page_owner(page_code), filename=filename)
        return await _bind(page_code, stored.code, title, description)


async def handbook_file_detach(page_code: str, file_code: str) -> bool:
    """Take the file out of the page; ``True`` — the page held it. The row goes first, then the
    page's storage owner. A deleted page, or a page of a deleted handbook, is refused: a soft
    deletion keeps the files for the restore."""
    async with page_files_lock(page_code):
        await file_crud.handbook_file_check(page_code)
        if not await file_crud.handbook_file_delete(page_code, file_code):
            return False
        await release_page_file(page_code, file_code)
        return True


async def handbook_file_retitle(
    page_code: str,
    file_code: str,
    *,
    title: str | None = None,
    description: str | None = None,
) -> HandbookFileView | None:
    """Change the binding's title and description (``None`` = leave as is). ``None`` — the page
    does not show the file: no binding, or the file manager deleted the file; nothing is written.
    A deleted page, or a page of a deleted handbook, is refused."""
    async with page_files_lock(page_code):
        await file_crud.handbook_file_check(page_code, title=title, description=description)
        if await handbook_file_view(page_code, file_code) is None:
            return None
        if await file_crud.handbook_file_update(
            page_code, file_code, title=title, description=description
        ) is None:
            return None
        return await handbook_file_view(page_code, file_code)


async def handbook_file_views(page_code: str) -> list[HandbookFileView]:
    """The page's files top to bottom, each with its stored data and the name it came under; a
    file the file manager deleted is left out. Three statements whatever the number of files: the
    rows, the stored files, their owners."""
    return await _views(await file_crud.handbook_file_list(page_code))


async def handbook_file_view(page_code: str, file_code: str) -> HandbookFileView | None:
    row = await file_crud.handbook_file_get(page_code, file_code)
    if row is None:
        return None
    views = await _views([row])
    return views[0] if views else None


async def _views(rows: list[HandbookFile]) -> list[HandbookFileView]:
    codes = [row.file_code for row in rows]
    stored = await file_get_many(codes)
    owners = await file_owners_many([code for code in codes if code in stored])
    return [
        _view(row, stored[row.file_code], owners.get(row.file_code, []))
        for row in rows
        if row.file_code in stored
    ]


def _view(row: HandbookFile, stored: StoredFile, owners: list[FileOwner]) -> HandbookFileView:
    owner = page_owner(row.page_code)
    place = next((p for p in owners if p.owner == owner), None)
    return HandbookFileView(
        binding=row,
        stored=stored,
        original_filename=place.original_filename if place else "",
        original_extension=place.original_extension if place else "",
    )


async def _hidden_files(page_code: str) -> frozenset[str]:
    """The page's bound files the file manager deleted — taken before a registration, which may
    bring one of them back."""
    codes = [row.file_code for row in await file_crud.handbook_file_list(page_code)]
    live = await file_get_many(codes)
    return frozenset(code for code in codes if code not in live)


async def _bind(
    page_code: str,
    file_code: str,
    title: str,
    description: str,
    *,
    hidden: frozenset[str] = frozenset(),
) -> HandbookFile:
    if file_code in hidden:
        revived = await file_crud.handbook_file_get(page_code, file_code)
        if revived is not None:
            return revived
    try:
        return await file_crud.handbook_file_create(
            page_code=page_code, file_code=file_code, title=title, description=description
        )
    except Exception:
        if await file_crud.handbook_file_get(page_code, file_code) is None:
            await release_page_file(page_code, file_code)
        raise


__all__ = [
    "HandbookFileView",
    "handbook_file_attach_existing",
    "handbook_file_attach_spooled",
    "handbook_file_detach",
    "handbook_file_retitle",
    "handbook_file_view",
    "handbook_file_views",
]
