"""DTOs of the ``handbook`` module — what the person's pages receive.

A code goes out as ``HANDBOOK@…`` (``prefixed``: the type word only in JSON). Dates are the core's
``DatetimeUTCStr``. Lists carry no ``body``: a handbook's rules and a page's text are read one at
a time, never a list of them at once.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from src.core.utils.date import DatetimeUTCStr
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.handbook.codes import prefixed
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX, SORT_DEFAULT
from src.modules.handbook.crud.read import Branch
from src.modules.workspace.constants import WORKSPACE_CODE_PREFIX

HandbookCode = prefixed(HANDBOOK_CODE_PREFIX)
WorkspaceCode = prefixed(WORKSPACE_CODE_PREFIX)
FileCode = prefixed(FILE_CODE_PREFIX)


class HandbookSummaryRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: HandbookCode
    segment: str
    title: str
    description: str = ""
    color: str = ""
    icon: str = ""
    sort: int
    # How many live workspaces see this handbook — it is shared, and an edit lands in all.
    mount_count: int = 0
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class HandbookRow(HandbookSummaryRow):
    """A handbook whole — with its rules."""

    body: str = ""


class PageRow(BaseModel):
    """A handbook page whole, with its place: the handbook, the parent and the path from the
    handbook.

    ``path`` is empty for a deleted page or one cut off under a deleted ancestor — it has no
    place in any tree until it is restored.
    """

    model_config = ConfigDict(from_attributes=True)

    code: HandbookCode
    handbook_code: HandbookCode
    parent_code: HandbookCode | None = None
    segment: str
    title: str
    description: str = ""
    body: str = ""
    sort: int
    path: str = ""
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class TreeNode(BaseModel):
    """One node of a tree view: enough to draw and to open it, no text."""

    code: HandbookCode
    segment: str
    title: str
    description: str = ""
    # The handbook's look on its root; a page has none and leaves both empty.
    color: str = ""
    icon: str = ""
    path: str
    # A deleted page — present only in a tree read with its deleted pages; a handbook never is.
    deleted: bool = False
    children: list[TreeNode] = []

    @classmethod
    def of(cls, branch: Branch) -> TreeNode:
        page, handbook = branch.node.page, branch.node.handbook
        row = page or handbook
        return cls(
            code=branch.node.code,
            segment=row.segment,
            title=row.title,
            description=row.description,
            color="" if page else handbook.color,
            icon="" if page else handbook.icon,
            path=branch.node.path,
            deleted=page is not None and page.deleted_at is not None,
            children=[cls.of(child) for child in branch.children],
        )


class WorkspaceHandbookRow(BaseModel):
    """A handbook as a workspace orders it: switched on there or not, and the agent's right (false
    while off). The list of these is in the workspace's order, the same for both states."""

    handbook: HandbookSummaryRow
    mounted: bool
    agent_can_edit: bool


class PageFileRow(BaseModel):
    """A file in a page's list: the binding, and what the storage knows of the file.

    ``title`` empty — the file is shown under the name it came in with,
    ``original_filename + original_extension``.
    """

    code: FileCode
    page_code: HandbookCode
    title: str = ""
    description: str = ""
    original_filename: str = ""
    original_extension: str = ""
    mime: str
    type: str
    size: int
    sort: int = SORT_DEFAULT
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr


class MountRow(BaseModel):
    """A handbook in a workspace's canvas: the handbook, its place there, and the agent's right."""

    handbook: HandbookSummaryRow
    workspace_code: WorkspaceCode
    sort: int
    agent_can_edit: bool
    created_at: DatetimeUTCStr


__all__ = [
    "FileCode",
    "HandbookCode",
    "HandbookRow",
    "HandbookSummaryRow",
    "MountRow",
    "PageFileRow",
    "PageRow",
    "TreeNode",
    "WorkspaceHandbookRow",
]
