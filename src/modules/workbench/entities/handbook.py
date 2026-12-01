"""``HANDBOOK@`` on the agent surface: one prefix over two tables, visible through mounts.

A handbook and its page share the prefix, so one handler serves both and finds the row itself
(``contracts`` explains why a handler, not the tool, knows where the row is). Visibility is not
ownership: a handbook belongs to no workspace and is mounted into several, so "visible here" means
"its handbook is mounted into the active workspace" — not ``OwnedFence``.

**Writing** goes only through a mount that allows it (``handbook.rules.agent_may_write``): the
pages, and the handbook's root page — its title, description, segment and rules. Creating,
deleting, restoring and mounting a handbook stay the person's: ``delete`` refuses a handbook's
code and says so.
"""

from __future__ import annotations

from src.modules.handbook.codes import tagged
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.crud import handbook as handbook_crud
from src.modules.handbook.crud import mount as mount_crud
from src.modules.handbook.crud import page as page_crud
from src.modules.handbook.models import Handbook, HandbookPage
from src.modules.handbook.rules import agent_may_write
from src.modules.workbench import session
from src.modules.workbench.contracts import Deletable, Fence, Openable
from src.modules.workspace.models.workspace import Workspace


def code_of(bare: str) -> str:
    return str(tagged(HANDBOOK_CODE_PREFIX, bare))


async def handbook_of(bare: str) -> str | None:
    """The handbook a ``HANDBOOK@`` code belongs to — itself for a handbook; ``None`` — no such
    code."""
    if await handbook_crud.handbook_get(bare, include_deleted=True) is not None:
        return bare
    page = await page_crud.page_get(bare, include_deleted=True)
    return page.handbook_code if page else None


def handbook_is_the_persons(bare: str) -> str:
    return (
        f"{code_of(bare)} is a handbook, not a page — a handbook is created, deleted, restored "
        "and mounted by the person. You delete the pages inside it; its root page you change with "
        "handbook_update and content_*."
    )


async def require_writable_page(bare: str, active: Workspace) -> HandbookPage:
    """A live page of a handbook mounted here with the agent's right to write — or the refusal."""
    if await handbook_crud.handbook_get(bare, include_deleted=True) is not None:
        raise ValueError(handbook_is_the_persons(bare))
    page = await page_crud.page_get(bare)
    if page is None:
        raise ValueError(f"{code_of(bare)} does not exist (or is deleted).")
    await require_writable_handbook(page.handbook_code, active)
    return page


async def require_writable_handbook(handbook_code: str, active: Workspace) -> Handbook:
    handbook = await handbook_crud.handbook_get(handbook_code)
    mount = await mount_crud.mount_get(handbook_code, active.code)
    if handbook is None or mount is None:
        raise ValueError(not_mounted(handbook_code, active))
    if not agent_may_write(mount):
        named = f"{'/' + handbook.segment!r} ({code_of(handbook.code)})"
        raise ValueError(
            f"The handbook {named} is not editable for you in {active.title!r} — writing is "
            f"switched off in its mount. Tell the user the handbook {named} is read-only for you "
            "and what you wanted to change."
        )
    return handbook


def not_mounted(bare: str, active: Workspace) -> str:
    return (
        f"{code_of(bare)} is not in a handbook mounted into {active.title!r}. Only mounted "
        "handbooks are visible here — handbook_index lists them; mounting is the person's."
    )


class HandbookFence(Fence):
    prefix = HANDBOOK_CODE_PREFIX

    async def require_visible(self, bare: str, active: Workspace) -> None:
        handbook_code = await handbook_of(bare)
        if handbook_code is None:
            return
        if await mount_crud.mount_get(handbook_code, active.code) is None:
            raise ValueError(not_mounted(bare, active))


class HandbookPageOpener(HandbookFence, Openable):
    async def page(self, bare: str) -> str:
        """The handbook materials, opened on this node — one address for a handbook and a page
        alike (`web/src/features/handbook/paths.ts`)."""
        if await handbook_of(bare) is None:
            raise ValueError(f"{code_of(bare)} does not exist (or is deleted) — no page to show.")
        return f"/handbook/materials/{code_of(bare)}"


class HandbookDeletion(HandbookFence, Deletable):
    async def delete(self, bare: str) -> bool:
        """A page, to the bin, alone — one with live children is refused with their list."""
        active = await session.require_active()
        await require_writable_page(bare, active)
        try:
            return await page_crud.page_delete(bare)
        except page_crud.PageHasChildren as error:
            listed = ", ".join(
                f"{code_of(code)} ({segment})" for code, segment in error.children
            )
            raise ValueError(
                f"{code_of(bare)} has live child pages: {listed}. Delete them first, one by one; "
                "removing a whole branch at once is the person's."
            ) from error


__all__ = [
    "HandbookDeletion",
    "HandbookFence",
    "HandbookPageOpener",
    "code_of",
    "handbook_is_the_persons",
    "handbook_of",
    "not_mounted",
    "require_writable_handbook",
    "require_writable_page",
]
