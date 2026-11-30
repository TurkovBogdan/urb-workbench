"""The reconciliation of the handbook pages' storage owners with their binding rows.

The rules are the tasks' (``tasks/reconcile.py``), for owners ``("HANDBOOK", <page code>, "")``:
a live owner with no ``handbook_file`` row is released under the page's file lock, after the row
is looked for again inside it, and only when it was taken longer than ``FILE_OWNER_GRACE`` ago — an
attach in flight in another process is not held off by this process's lock; a row whose file is
live and whose owner is not is reported and left as it is. Soft-deleted pages and handbooks keep
their rows, and with them their owners.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.core.loggers import get_logger
from src.core.utils.date import utc_now
from src.modules.core_storage.errors import FileNotFound
from src.modules.core_storage.services.files import file_get_many
from src.modules.core_storage.services.ownership import file_release, held_by_type
from src.modules.handbook.constants import FILE_OWNER_GRACE, HANDBOOK_CODE_PREFIX
from src.modules.handbook.crud import file as file_crud
from src.modules.handbook.file_owner import page_files_lock

_LOG = get_logger("handbook")


@dataclass(frozen=True)
class OwnerReconcileReport:
    released: int
    """Live owners with no binding row, released."""

    unheld: list[tuple[str, str]]
    """``(page_code, file_code)`` of rows whose file is live and whose owner is not — reported."""


async def reconcile_page_owners() -> OwnerReconcileReport:
    settled = utc_now() - FILE_OWNER_GRACE
    bound = await file_crud.handbook_file_pairs()
    released = 0
    for place in await held_by_type(HANDBOOK_CODE_PREFIX, taken_before=settled):
        page_code = place.owner.id
        if (page_code, place.file_code) in bound:
            continue
        async with page_files_lock(page_code):
            if await file_crud.handbook_file_get(page_code, place.file_code) is not None:
                continue
            try:
                if not await file_release(place.file_code, place.owner):
                    continue
            except FileNotFound:
                continue
        released += 1
        _LOG.info(
            "handbook: released %s of page %s — no binding row held it", place.file_code, page_code
        )
    return OwnerReconcileReport(released=released, unheld=await _unheld())


async def _unheld() -> list[tuple[str, str]]:
    held = {
        (place.owner.id, place.file_code) for place in await held_by_type(HANDBOOK_CODE_PREFIX)
    }
    missing = sorted(pair for pair in await file_crud.handbook_file_pairs() if pair not in held)
    live = await file_get_many([file_code for _, file_code in missing])
    unheld = [pair for pair in missing if pair[1] in live]
    for page_code, file_code in unheld:
        _LOG.warning(
            "handbook: page %s binds %s and the storage counts no owner for it — left as is",
            page_code,
            file_code,
        )
    return unheld


__all__ = ["OwnerReconcileReport", "reconcile_page_owners"]
