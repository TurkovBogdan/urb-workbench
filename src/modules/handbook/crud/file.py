"""CRUD for ``HandbookFile`` — which files a handbook page holds, under which title, in which order.

The rows only: putting the bytes into the storage and releasing its owner is ``handbook.files``
(the service) and ``handbook.file_owner``. Each function owns its session, except
``handbook_files_take``, which runs inside the transaction deleting the pages.

**The holder** is checked in the transaction that writes the row (``_require_page``) and read-only
before the service touches the storage (``handbook_file_check``): a live page of a live handbook,
and not a handbook — the two share ``HANDBOOK@``, and a handbook code is refused by name rather
than as "not found". A soft-deleted handbook keeps its pages' files as they are, so its pages take
no change.

**Order** is the tasks' (``tasks/crud/file.py``): a new file goes below every file of the page,
the person reorders the whole list. Rows are written and deleted through the ORM, so the change
feed carries each row's page.
"""

from __future__ import annotations

from sqlalchemy import func, select

from src.core.database import session_scope, write_scope
from src.core.utils.text import control_character
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.handbook.codes import tagged
from src.modules.handbook.constants import (
    FILE_DESCRIPTION_MAX,
    FILE_TITLE_MAX,
    HANDBOOK_CODE_PREFIX,
    SORT_DEFAULT,
    SORT_STEP,
)
from src.modules.handbook.errors import (
    FILE_ALREADY_ATTACHED,
    FILE_CONTROL_CHARACTER,
    FILE_HOLDER_IS_HANDBOOK,
    FILE_NOT_FOUND,
    HANDBOOK_DELETED,
    PAGE_DELETED,
    PAGE_NOT_FOUND,
    HandbookRuleError,
)
from src.modules.handbook.models import Handbook, HandbookFile, HandbookPage
from src.modules.handbook.text import fit

_ORDER = (HandbookFile.sort.desc(), HandbookFile.created_at.asc(), HandbookFile.file_code.asc())


def _file(code: str) -> str:
    return tagged(FILE_CODE_PREFIX, code) or ""


def _page(code: str) -> str:
    return tagged(HANDBOOK_CODE_PREFIX, code) or ""


def _fields(title: str | None, description: str | None) -> tuple[str, str]:
    refuse_control_characters(title=title, description=description)
    return (
        fit(title, FILE_TITLE_MAX, "File title"),
        fit(description, FILE_DESCRIPTION_MAX, "File description"),
    )


def refuse_control_characters(*, title: str | None = None, description: str | None = None) -> None:
    """A file's title is one line, its description is prose (``src.core.utils.text``) — the rule
    of every surface, as a task's files have it (``tasks.crud.file``). The file's name is the
    storage's to refuse."""
    for field, value, prose in (
        ("title", title, False),
        ("description", description, True),
    ):
        control = control_character(value, prose=prose)
        if control is not None:
            raise HandbookRuleError(
                FILE_CONTROL_CHARACTER,
                f"The file's {field} holds a control character ({control}) — remove it and send "
                "again",
                params={"field": field},
            )


async def _require_page(s, page_code: str) -> None:
    if await s.get(Handbook, page_code) is not None:
        raise HandbookRuleError(
            FILE_HOLDER_IS_HANDBOOK,
            f"{_page(page_code)} is a handbook, not a page — files are attached to the pages "
            "inside a handbook.",
        )
    page = await s.get(HandbookPage, page_code)
    if page is None:
        raise HandbookRuleError(PAGE_NOT_FOUND, f"No handbook page {_page(page_code)}.")
    if page.deleted_at is not None:
        raise HandbookRuleError(
            PAGE_DELETED, f"{_page(page_code)} is deleted — a file goes to a live page only."
        )
    handbook = await s.get(Handbook, page.handbook_code)
    if handbook is None or handbook.deleted_at is not None:
        raise HandbookRuleError(
            HANDBOOK_DELETED,
            f"The handbook of {_page(page_code)} is deleted — its pages keep their files as they "
            "are until it is restored.",
        )


async def _require_absent(s, page_code: str, file_code: str) -> None:
    if await s.get(HandbookFile, (page_code, file_code)) is not None:
        raise HandbookRuleError(
            FILE_ALREADY_ATTACHED,
            f"{_file(file_code)} is in {_page(page_code)} already — a file is in a page once.",
            params={"file": _file(file_code)},
        )


async def _sort_at_end(s, page_code: str) -> int:
    """A position below every file of the page; the first one gets ``SORT_DEFAULT``."""
    stmt = select(func.min(HandbookFile.sort)).where(HandbookFile.page_code == page_code)
    lowest = (await s.execute(stmt)).scalar_one_or_none()
    return SORT_DEFAULT if lowest is None else lowest - SORT_STEP


async def handbook_file_check(
    page_code: str,
    *,
    file_code: str | None = None,
    title: str | None = None,
    description: str | None = None,
) -> None:
    """Every refusal ``handbook_file_create`` would give that is known before the file is stored."""
    _fields(title, description)
    async with session_scope() as s:
        await _require_page(s, page_code)
        if file_code is not None:
            await _require_absent(s, page_code, file_code)


async def handbook_file_create(
    *,
    page_code: str,
    file_code: str,
    title: str | None = None,
    description: str | None = None,
) -> HandbookFile:
    """Bind a stored file to a live page, at the end of its files. A refusal writes nothing."""
    title, description = _fields(title, description)
    async with write_scope() as s:
        await _require_page(s, page_code)
        await _require_absent(s, page_code, file_code)
        row = HandbookFile(
            page_code=page_code,
            file_code=file_code,
            title=title,
            description=description,
            sort=await _sort_at_end(s, page_code),
        )
        s.add(row)
        await s.flush()
        await s.refresh(row)
    return row


async def handbook_file_get(page_code: str, file_code: str) -> HandbookFile | None:
    async with session_scope() as s:
        return await s.get(HandbookFile, (page_code, file_code))


async def handbook_file_list(page_code: str) -> list[HandbookFile]:
    """The page's files top to bottom."""
    stmt = select(HandbookFile).where(HandbookFile.page_code == page_code).order_by(*_ORDER)
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


async def handbook_file_list_by_file(file_code: str) -> list[HandbookFile]:
    """Every page holding the file — where a ``FILE@`` code is bound."""
    stmt = (
        select(HandbookFile)
        .where(HandbookFile.file_code == file_code)
        .order_by(HandbookFile.created_at.asc(), HandbookFile.page_code.asc())
    )
    async with session_scope() as s:
        return list((await s.execute(stmt)).scalars().all())


async def handbook_file_pairs() -> set[tuple[str, str]]:
    """``(page_code, file_code)`` of every binding row — the reconciliation's side of the pairs."""
    stmt = select(HandbookFile.page_code, HandbookFile.file_code)
    async with session_scope() as s:
        return {(page_code, file_code) for page_code, file_code in await s.execute(stmt)}


async def handbook_file_update(
    page_code: str,
    file_code: str,
    *,
    title: str | None = None,
    description: str | None = None,
) -> HandbookFile | None:
    """Change the given fields (``None`` = leave as is); ``None`` — the file is not in the page."""
    checked_title, checked_description = _fields(title, description)
    async with write_scope() as s:
        row = await s.get(HandbookFile, (page_code, file_code))
        if row is None:
            return None
        if title is not None:
            row.title = checked_title
        if description is not None:
            row.description = checked_description
        await s.flush()
        await s.refresh(row)
    return row


async def handbook_file_reorder(page_code: str, codes: list[str]) -> None:
    """Put the named files of a page in this order, top to bottom; the rest keep their order
    below. A code that is not this page's file is refused, and nothing moves."""
    wanted = list(dict.fromkeys(codes))
    async with write_scope() as s:
        stmt = select(HandbookFile).where(HandbookFile.page_code == page_code)
        rows = {row.file_code: row for row in (await s.execute(stmt)).scalars().all()}
        foreign = [code for code in wanted if code not in rows]
        if foreign:
            raise HandbookRuleError(
                FILE_NOT_FOUND,
                f"Not files of {_page(page_code)}: {', '.join(_file(code) for code in foreign)}.",
            )
        top = SORT_DEFAULT + (len(wanted) - 1) * SORT_STEP
        for position, code in enumerate(wanted):
            rows[code].sort = top - position * SORT_STEP
        rest = sorted(
            (row for code, row in rows.items() if code not in wanted),
            key=lambda row: (-row.sort, row.created_at, row.file_code),
        )
        for position, row in enumerate(rest, start=len(wanted)):
            row.sort = top - position * SORT_STEP


async def handbook_file_delete(page_code: str, file_code: str) -> bool:
    """Remove the binding row; ``True`` — the page held the file. The storage owner is the
    caller's to release (``handbook.files.handbook_file_detach``)."""
    async with write_scope() as s:
        row = await s.get(HandbookFile, (page_code, file_code))
        if row is None:
            return False
        await s.delete(row)
    return True


async def handbook_files_take(s, page_codes: list[str]) -> list[tuple[str, str]]:
    """Delete the binding rows of pages about to go for good, in their transaction; return
    ``(page_code, file_code)`` of each — the owners to release once it commits."""
    stmt = select(HandbookFile).where(HandbookFile.page_code.in_(page_codes))
    rows = list((await s.execute(stmt)).scalars().all())
    taken = [(row.page_code, row.file_code) for row in rows]
    for row in rows:
        await s.delete(row)
    await s.flush()
    return taken


__all__ = [
    "handbook_file_check",
    "handbook_file_create",
    "refuse_control_characters",
    "handbook_file_delete",
    "handbook_file_get",
    "handbook_file_list",
    "handbook_file_list_by_file",
    "handbook_file_pairs",
    "handbook_file_reorder",
    "handbook_file_update",
    "handbook_files_take",
]
