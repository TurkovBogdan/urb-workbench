"""A handbook page as an owner in ``core_storage`` — and releasing it once its files are let go.

A page holds its files as ``("HANDBOOK", <page code>, "")``; one binding row in ``handbook_file``
stands for exactly one live owner row. The release runs after the transaction that removed the
rows has committed: the storage opens a write transaction of its own, and a nested writer on SQLite
waits on the lock until the timeout.

Imports nothing of this module but its constants, so the CRUD's hard deletions can call it.
"""

from __future__ import annotations

from collections.abc import Iterable
from contextlib import AbstractAsyncContextManager

from src.modules.core_storage.dto import Owner
from src.modules.core_storage.errors import FileNotFound
from src.modules.core_storage.services.holder_lock import holder_lock
from src.modules.core_storage.services.ownership import file_release, owner_release_everywhere
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX


def page_owner(page_code: str) -> Owner:
    return Owner(type=HANDBOOK_CODE_PREFIX, id=page_code)


def page_files_lock(page_code: str) -> AbstractAsyncContextManager[None]:
    """One file operation of the page at a time — attach, detach, retitle
    (``core_storage.services.holder_lock``). Not reentrant: take it once, at the top."""
    return holder_lock(HANDBOOK_CODE_PREFIX, page_code)


async def release_page_file(page_code: str, file_code: str) -> bool:
    """Release the page's hold on one file; ``False`` — it held none. A file already gone from the
    storage holds nobody, which is what releasing was for."""
    try:
        return await file_release(file_code, page_owner(page_code))
    except FileNotFound:
        return False


async def release_pages_everywhere(page_codes: Iterable[str]) -> None:
    """Release pages deleted for good from every file they held."""
    for page_code in page_codes:
        await owner_release_everywhere(HANDBOOK_CODE_PREFIX, page_code)


__all__ = ["page_files_lock", "page_owner", "release_page_file", "release_pages_everywhere"]
