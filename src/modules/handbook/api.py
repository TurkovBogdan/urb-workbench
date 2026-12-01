"""HTTP API of the ``handbook`` module (mounted at ``/internal/handbook`` — see ``module.py``).

The person's surface: handbooks, their trees of pages, and mounting into workspaces. Every rule is
the service's (``crud/``, ``rules.py``); a route only translates:

- a code of a foreign type — 400 (a mixed-up argument, not a missing row);
- no such row — 404 with a code;
- a deleted row asked to change — 409 with a code; a broken tree rule — 409 with the service's
  text, which names the rule and the numbers;
- a page with children asked to go alone — 409 ``handbook.page.has_children`` with the children
  in ``params``, so the page can ask the person what to do with them.

**An unknown field in the body is a refusal, not silence** (``extra="forbid"`` on every body).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, StringConstraints

from src.core.api import ApiError
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.handbook import files as handbook_files
from src.modules.handbook.codes import bare_code
from src.modules.handbook.constants import (
    BODY_MAX,
    COLOR_MAX,
    DESCRIPTION_MAX,
    FILE_DESCRIPTION_MAX,
    FILE_TITLE_MAX,
    HANDBOOK_CODE_PREFIX,
    ICON_MAX,
    SEGMENT_MAX,
    TITLE_MAX,
)
from src.modules.handbook.crud import file as file_crud
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import mount as mount_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.handbook.crud.read import handbook_branch, page_node, search, subtree
from src.modules.handbook.dto import (
    HandbookCode,
    HandbookRow,
    HandbookSummaryRow,
    MountRow,
    PageFileRow,
    PageRow,
    TreeNode,
    WorkspaceHandbookRow,
)
from src.modules.handbook.errors import (
    FILE_HOLDER_IS_HANDBOOK,
    FILE_NOT_FOUND,
    HANDBOOK_DELETED,
    HANDBOOK_NOT_DELETED,
    HANDBOOK_NOT_FOUND,
    MOUNT_NOT_FOUND,
    PAGE_DELETED,
    PAGE_HAS_CHILDREN,
    PAGE_NOT_DELETED,
    PAGE_NOT_FOUND,
    HandbookRuleError,
)
from src.modules.handbook.models import Handbook, HandbookPage
from src.modules.handbook.transfer.api import router as transfer_router
from src.modules.workspace.codes import bare_code as workspace_bare_code
from src.modules.workspace.constants import WORKSPACE_CODE_PREFIX
from src.modules.workspace.crud.workspace import workspace_get
from src.modules.workspace.errors import WORKSPACE_NOT_FOUND

router = APIRouter()

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=DESCRIPTION_MAX)]
Body = Annotated[str, StringConstraints(max_length=BODY_MAX)]
Segment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=SEGMENT_MAX)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HandbookBody(_Body):
    """The whole handbook as its page saves it.

    The look is the one exception to "whole": the material page saves the text and does not carry
    the look, so ``None`` leaves it as it is. Colour and icon names are not checked against the
    palettes — only the frontend knows how to draw them, as with a workspace.
    """

    segment: Segment
    title: Title
    description: Description = ""
    body: Body = ""
    color: Annotated[str, StringConstraints(max_length=COLOR_MAX)] | None = None
    icon: Annotated[str, StringConstraints(max_length=ICON_MAX)] | None = None


class PageCreateBody(_Body):
    parent_code: str
    segment: Segment
    title: Title
    description: Description = ""
    body: Body = ""


class PageBody(_Body):
    """The whole page as its editor saves it; its place changes through ``/move``."""

    segment: Segment
    title: Title
    description: Description = ""
    body: Body = ""


class PageMoveBody(_Body):
    """``parent_code`` — under that handbook (its top level) or page; ``after_code`` — right after
    that sibling, ``null`` — first. Left out, each keeps its value: a move lands at the end of the
    row, a place alone does not move."""

    parent_code: str | None = None
    after_code: str | None = None


class MountBody(_Body):
    handbook_code: str
    agent_can_edit: bool = True


class MountPatchBody(_Body):
    agent_can_edit: bool


class MountReorderBody(_Body):
    after_code: str | None = None


def _code(value: str) -> str:
    try:
        return bare_code(value, HANDBOOK_CODE_PREFIX) or ""
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error


def _workspace_code(value: str) -> str:
    try:
        return workspace_bare_code(value, WORKSPACE_CODE_PREFIX) or ""
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error


def _refused(error: ValueError) -> ApiError:
    return ApiError.conflict(str(error))


async def _require_handbook(code: str) -> Handbook:
    row = await handbook_crud.handbook_get(code, include_deleted=True)
    if row is None:
        raise ApiError.not_found("Handbook not found", code=HANDBOOK_NOT_FOUND)
    return row


async def _require_page(code: str) -> HandbookPage:
    row = await page_crud.page_get(code, include_deleted=True)
    if row is None:
        raise ApiError.not_found("Page not found", code=PAGE_NOT_FOUND)
    return row


async def _require_workspace(code: str) -> None:
    if await workspace_get(code) is None:
        raise ApiError.not_found("Workspace not found", code=WORKSPACE_NOT_FOUND)


async def _page_row(row: HandbookPage) -> PageRow:
    node = await page_node(row.code) if row.deleted_at is None else None
    return PageRow.model_validate(row).model_copy(update={"path": node.path if node else ""})


# ── handbooks ─────────────────────────────────────────────────────────────────


async def _handbook_row(row: Handbook) -> HandbookRow:
    count = (await mount_crud.mount_counts()).get(row.code, 0)
    return HandbookRow.model_validate(row).model_copy(update={"mount_count": count})


@router.get("/handbooks")
async def list_handbooks(include_deleted: bool = False) -> list[HandbookSummaryRow]:
    rows = await handbook_crud.handbook_list(include_deleted=include_deleted)
    counts = await mount_crud.mount_counts()
    return [
        HandbookSummaryRow.model_validate(row).model_copy(
            update={"mount_count": counts.get(row.code, 0)}
        )
        for row in rows
    ]


@router.post("/handbooks", status_code=201)
async def create_handbook(payload: HandbookBody) -> HandbookRow:
    try:
        row = await handbook_crud.handbook_create(**payload.model_dump())
    except ValueError as error:
        raise _refused(error) from error
    return HandbookRow.model_validate(row)


@router.get("/handbooks/{code}")
async def get_handbook(code: str) -> HandbookRow:
    """One handbook whole — a deleted one too: its state shows in ``deleted_at``."""
    return await _handbook_row(await _require_handbook(_code(code)))


@router.put("/handbooks/{code}")
async def update_handbook(code: str, payload: HandbookBody) -> HandbookRow:
    bare = _code(code)
    if (await _require_handbook(bare)).deleted_at is not None:
        raise ApiError.conflict("Handbook is deleted — restore it first", code=HANDBOOK_DELETED)
    try:
        row = await handbook_crud.handbook_update(bare, **payload.model_dump())
    except ValueError as error:
        raise _refused(error) from error
    if row is None:
        raise ApiError.not_found("Handbook not found", code=HANDBOOK_NOT_FOUND)
    return await _handbook_row(row)


@router.delete("/handbooks/{code}", status_code=204)
async def delete_handbook(code: str) -> Response:
    """Soft: the handbook leaves every canvas with its pages and mounts kept for a restore."""
    if not await handbook_crud.handbook_delete(_code(code)):
        raise ApiError.not_found("Handbook not found", code=HANDBOOK_NOT_FOUND)
    return Response(status_code=204)


@router.post("/handbooks/{code}/restore")
async def restore_handbook(code: str) -> HandbookRow:
    bare = _code(code)
    if (await _require_handbook(bare)).deleted_at is None:
        raise ApiError.conflict(
            "Handbook is not deleted — nothing to restore", code=HANDBOOK_NOT_DELETED
        )
    try:
        await handbook_crud.handbook_restore(bare)
    except ValueError as error:
        raise _refused(error) from error
    return await _handbook_row(await _require_handbook(bare))


@router.get("/handbooks/{code}/trash")
async def get_handbook_trash(code: str) -> list[PageRow]:
    """The handbook's deleted pages — each deletion once, by the page it started at; restoring it
    brings back the branch that left with it."""
    bare = _code(code)
    await _require_handbook(bare)
    return [await _page_row(row) for row in await page_crud.page_deleted_roots(bare)]


@router.get("/handbooks/{code}/tree")
async def get_handbook_tree(code: str) -> TreeNode:
    """The handbook and its whole tree of live pages, mounted or not."""
    branch = await handbook_branch(_code(code))
    if branch is None:
        raise ApiError.not_found("Handbook not found", code=HANDBOOK_NOT_FOUND)
    return TreeNode.of(branch)


# ── pages ─────────────────────────────────────────────────────────────────────


@router.post("/pages", status_code=201)
async def create_page(payload: PageCreateBody) -> PageRow:
    try:
        row = await page_crud.page_create(
            parent_code=_code(payload.parent_code),
            **payload.model_dump(exclude={"parent_code"}),
        )
    except ValueError as error:
        raise _refused(error) from error
    return await _page_row(row)


@router.get("/pages/{code}")
async def get_page(code: str) -> PageRow:
    return await _page_row(await _require_page(_code(code)))


@router.put("/pages/{code}")
async def update_page(code: str, payload: PageBody) -> PageRow:
    bare = _code(code)
    if (await _require_page(bare)).deleted_at is not None:
        raise ApiError.conflict("Page is deleted — restore it first", code=PAGE_DELETED)
    try:
        row = await page_crud.page_update(bare, **payload.model_dump())
    except ValueError as error:
        raise _refused(error) from error
    if row is None:
        raise ApiError.not_found("Page not found", code=PAGE_NOT_FOUND)
    return await _page_row(row)


@router.post("/pages/{code}/move")
async def move_page(code: str, payload: PageMoveBody) -> PageRow:
    bare = _code(code)
    if (await _require_page(bare)).deleted_at is not None:
        raise ApiError.conflict("Page is deleted — restore it first", code=PAGE_DELETED)
    sent = payload.model_fields_set
    try:
        row = await page_crud.page_update(
            bare,
            parent_code=_code(payload.parent_code) if payload.parent_code else None,
            after_code=(
                (_code(payload.after_code) if payload.after_code else None)
                if "after_code" in sent
                else page_crud.KEEP
            ),
        )
    except ValueError as error:
        raise _refused(error) from error
    if row is None:
        raise ApiError.not_found("Page not found", code=PAGE_NOT_FOUND)
    return await _page_row(row)


@router.delete("/pages/{code}", status_code=204)
async def delete_page(code: str, branch: bool = False) -> Response:
    """Soft. A page with live children goes only with ``?branch=true`` — otherwise 409 naming them."""
    try:
        existed = await page_crud.page_delete(_code(code), with_branch=branch)
    except page_crud.PageHasChildren as error:
        raise ApiError.conflict(
            str(error),
            code=PAGE_HAS_CHILDREN,
            params={
                "count": len(error.children),
                "children": ", ".join(segment for _, segment in error.children),
            },
        ) from error
    if not existed:
        raise ApiError.not_found("Page not found", code=PAGE_NOT_FOUND)
    return Response(status_code=204)


@router.post("/pages/{code}/restore")
async def restore_page(code: str) -> PageRow:
    bare = _code(code)
    if (await _require_page(bare)).deleted_at is None:
        raise ApiError.conflict("Page is not deleted — nothing to restore", code=PAGE_NOT_DELETED)
    try:
        await page_crud.page_restore(bare)
    except ValueError as error:
        raise _refused(error) from error
    return await _page_row(await _require_page(bare))


# ── page files ────────────────────────────────────────────────────────────────
# The files a handbook page holds. Bytes and names are ``core_storage``'s; here the person reads
# the list, re-titles, reorders and detaches. The person uploads through ``core_storage_upload``
# (``POST /storage/upload?holder=HANDBOOK@…``), which answers with ``page_file_row``
# (``file_holders.py``); the agent's tools attach through ``handbook.files`` too. A handbook itself
# holds no files.


class PageFilePatchBody(_Body):
    """The fields the page changed — only those."""

    title: Annotated[str, StringConstraints(max_length=FILE_TITLE_MAX)] | None = None
    description: Annotated[str, StringConstraints(max_length=FILE_DESCRIPTION_MAX)] | None = None


class PageFileOrderBody(_Body):
    """The page's files top to bottom, as the person left them after a drag."""

    codes: list[str]


def _file_code(value: str) -> str:
    try:
        return bare_code(value, FILE_CODE_PREFIX) or ""
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error


async def _file_holder(code: str, *, live: bool) -> str:
    """The bare code of a page that may hold files; a handbook is refused by name, not as missing.

    ``live`` — the files are about to change: the page and its handbook must both be live, since a
    soft deletion of either keeps the files as they are for the restore.
    """
    bare = _code(code)
    if await handbook_crud.handbook_get(bare, include_deleted=True) is not None:
        raise ApiError.bad_request(
            "A handbook holds no files — they are attached to the pages inside it",
            code=FILE_HOLDER_IS_HANDBOOK,
        )
    page = await _require_page(bare)
    if live and page.deleted_at is not None:
        raise ApiError.conflict("Page is deleted — restore it first", code=PAGE_DELETED)
    if live and await handbook_crud.handbook_get(page.handbook_code) is None:
        raise ApiError.conflict("Handbook is deleted — restore it first", code=HANDBOOK_DELETED)
    return bare


def page_file_row(view: handbook_files.HandbookFileView) -> PageFileRow:
    """A file as the page's list shows it — the list's rows and the answer to an upload."""
    binding, stored = view.binding, view.stored
    return PageFileRow(
        code=binding.file_code,
        page_code=binding.page_code,
        title=binding.title,
        description=binding.description,
        original_filename=view.original_filename,
        original_extension=view.original_extension,
        mime=stored.mime,
        type=stored.type,
        size=stored.size,
        sort=binding.sort,
        created_at=binding.created_at,
        updated_at=binding.updated_at,
    )


async def _file_rows(page: str) -> list[PageFileRow]:
    return [page_file_row(view) for view in await handbook_files.handbook_file_views(page)]


@router.get("/pages/{code}/files")
async def list_page_files(code: str) -> list[PageFileRow]:
    """The page's files top to bottom — of a deleted page too: they are kept for its restore."""
    return await _file_rows(await _file_holder(code, live=False))


def _refuse_control_characters(*, title: str | None = None, description: str | None = None) -> None:
    """The service's rule (``file_crud.refuse_control_characters``), worded for the page."""
    try:
        file_crud.refuse_control_characters(title=title, description=description)
    except HandbookRuleError as error:
        raise ApiError.bad_request(str(error), code=error.code, params=error.params) from error


@router.put("/pages/{code}/files/order")
async def reorder_page_files(code: str, payload: PageFileOrderBody) -> list[PageFileRow]:
    bare = await _file_holder(code, live=True)
    try:
        await file_crud.handbook_file_reorder(bare, [_file_code(value) for value in payload.codes])
    except HandbookRuleError as error:
        raise ApiError.bad_request(str(error), code=error.code) from error
    return await _file_rows(bare)


@router.patch("/pages/{code}/files/{file}")
async def update_page_file(code: str, file: str, payload: PageFilePatchBody) -> PageFileRow:
    _refuse_control_characters(title=payload.title, description=payload.description)
    bare, file_bare = await _file_holder(code, live=True), _file_code(file)
    try:
        view = await handbook_files.handbook_file_retitle(
            bare, file_bare, title=payload.title, description=payload.description
        )
    except HandbookRuleError as error:
        raise ApiError.conflict(str(error), code=error.code) from error
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error
    if view is None:
        raise ApiError.not_found("The file is not in this page", code=FILE_NOT_FOUND)
    return page_file_row(view)


@router.delete("/pages/{code}/files/{file}", status_code=204)
async def detach_page_file(code: str, file: str) -> Response:
    """Take the file out of the page. The file itself goes once nothing else holds it."""
    bare = await _file_holder(code, live=True)
    try:
        detached = await handbook_files.handbook_file_detach(bare, _file_code(file))
    except HandbookRuleError as error:
        raise ApiError.conflict(str(error), code=error.code) from error
    if not detached:
        raise ApiError.not_found("The file is not in this page", code=FILE_NOT_FOUND)
    return Response(status_code=204)


# ── mounts ────────────────────────────────────────────────────────────────────


async def _mount_rows(workspace_code: str) -> list[MountRow]:
    counts = await mount_crud.mount_counts()
    return [
        MountRow(
            handbook=HandbookSummaryRow.model_validate(handbook).model_copy(
                update={"mount_count": counts.get(handbook.code, 0)}
            ),
            workspace_code=mount.workspace_code,
            sort=mount.sort,
            agent_can_edit=mount.agent_can_edit,
            created_at=mount.created_at,
        )
        for mount, handbook in await mount_crud.mount_list(workspace_code)
    ]


async def _mount_row(workspace_code: str, handbook_code: str) -> MountRow:
    found = [m for m in await _mount_rows(workspace_code) if m.handbook.code == handbook_code]
    if not found:
        raise ApiError.not_found("Handbook is not mounted here", code=MOUNT_NOT_FOUND)
    return found[0]


@router.get("/workspaces/{workspace}/tree")
async def get_canvas_tree(workspace: str, include_deleted: bool = False) -> list[TreeNode]:
    """The workspace's canvas as one tree — every mounted handbook and its pages, as the agent sees
    it; ``include_deleted`` adds the deleted pages in their places, marked ``deleted``."""
    bare = _workspace_code(workspace)
    await _require_workspace(bare)
    branches = await subtree(bare, include_deleted=include_deleted)
    return [TreeNode.of(branch) for branch in branches or []]


@router.get("/workspaces/{workspace}/search")
async def search_canvas(workspace: str, query: str) -> list[HandbookCode]:
    """Codes of the canvas records whose title, description or text holds ``query`` in any case —
    the tree's "search the contents too". The tree itself carries no texts, so the depth is
    asked here; the same search the agent's ``handbook_search`` runs. An empty query finds
    nothing."""
    bare = _workspace_code(workspace)
    await _require_workspace(bare)
    if not query.strip():
        return []
    return [hit.node.code for hit in await search(bare, [query]) or []]


@router.get("/workspaces/{workspace}/mounts")
async def list_mounts(workspace: str) -> list[MountRow]:
    """The workspace's canvas: its live mounted handbooks in order."""
    bare = _workspace_code(workspace)
    await _require_workspace(bare)
    return await _mount_rows(bare)


@router.post("/workspaces/{workspace}/mounts", status_code=201)
async def add_mount(workspace: str, payload: MountBody) -> MountRow:
    bare, handbook = _workspace_code(workspace), _code(payload.handbook_code)
    await _require_workspace(bare)
    await _require_handbook(handbook)
    try:
        await mount_crud.mount_add(handbook, bare, agent_can_edit=payload.agent_can_edit)
    except ValueError as error:
        raise _refused(error) from error
    return await _mount_row(bare, handbook)


@router.patch("/workspaces/{workspace}/mounts/{code}")
async def patch_mount(workspace: str, code: str, payload: MountPatchBody) -> MountRow:
    bare, handbook = _workspace_code(workspace), _code(code)
    if await mount_crud.mount_set_agent_can_edit(handbook, bare, payload.agent_can_edit) is None:
        raise ApiError.not_found("Handbook is not mounted here", code=MOUNT_NOT_FOUND)
    return await _mount_row(bare, handbook)


async def _workspace_handbook_rows(
    workspace_code: str, *, include_deleted: bool = False
) -> list[WorkspaceHandbookRow]:
    counts = await mount_crud.mount_counts()
    return [
        WorkspaceHandbookRow(
            handbook=HandbookSummaryRow.model_validate(handbook).model_copy(
                update={"mount_count": counts.get(handbook.code, 0)}
            ),
            mounted=bool(row and row.enabled),
            agent_can_edit=bool(row and row.enabled and row.agent_can_edit),
        )
        for handbook, row in await mount_crud.workspace_handbooks(
            workspace_code, include_deleted=include_deleted
        )
    ]


@router.get("/workspaces/{workspace}/handbooks")
async def list_workspace_handbooks(
    workspace: str, include_deleted: bool = False
) -> list[WorkspaceHandbookRow]:
    """Every handbook in this workspace's order, switched on or not — the order a switch never
    moves."""
    bare = _workspace_code(workspace)
    await _require_workspace(bare)
    return await _workspace_handbook_rows(bare, include_deleted=include_deleted)


@router.post("/workspaces/{workspace}/handbooks/{code}/reorder")
async def reorder_workspace_handbook(
    workspace: str, code: str, payload: MountReorderBody
) -> list[WorkspaceHandbookRow]:
    """Place a handbook right after ``after_code`` in this workspace's order (``null`` — first),
    switched on or not."""
    bare, handbook = _workspace_code(workspace), _code(code)
    await _require_workspace(bare)
    try:
        order = await mount_crud.mount_reorder(
            handbook, bare, after_code=_code(payload.after_code) if payload.after_code else None
        )
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error
    if order is None:
        raise ApiError.not_found("Handbook not found", code=HANDBOOK_NOT_FOUND)
    return await _workspace_handbook_rows(bare)


@router.delete("/workspaces/{workspace}/mounts/{code}", status_code=204)
async def remove_mount(workspace: str, code: str) -> Response:
    if not await mount_crud.mount_remove(_code(code), _workspace_code(workspace)):
        raise ApiError.not_found("Handbook is not mounted here", code=MOUNT_NOT_FOUND)
    return Response(status_code=204)


# ── transfer between installations ─────────────────────────────────────────────
# Last, so that ``/handbooks/{code}/export`` is only reached once nothing above has claimed the
# path.
router.include_router(transfer_router)


__all__ = ["page_file_row", "router"]
