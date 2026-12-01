"""A handbook page's file from bytes, for the tests that need one in place before what they check.

The application takes bytes only through ``core_storage_upload``, which spools them and hands the
spooled file to ``handbook_file_attach_spooled``; this does the same two steps without a holder
registry, so a test of detaching or listing does not depend on the upload module.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from src.modules.core_storage.services.registration import file_spool
from src.modules.handbook import files as handbook_files
from src.modules.handbook.models import HandbookFile


async def _chunks(data: bytes) -> AsyncIterator[bytes]:
    yield data


async def handbook_file_attach_bytes(
    page_code: str, data: bytes, *, filename: str = "", title: str = "", description: str = ""
) -> HandbookFile:
    async with file_spool(_chunks(data)) as spooled:
        return await handbook_files.handbook_file_attach_spooled(
            page_code, spooled, filename=filename, title=title, description=description
        )


__all__ = ["handbook_file_attach_bytes"]
