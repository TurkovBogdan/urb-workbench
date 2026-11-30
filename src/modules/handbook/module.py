"""The ``handbook`` module — development rules shared across projects, mounted into workspaces.

**Level 2**: depends on ``workspace`` alone (a mount names a workspace), on the core and on the
platform module ``core_storage`` (the files of its pages). It owns
the rows and, as they arrive, the rules of what may happen to them and the person's HTTP API. It
holds no agent-surface code: the ``handbook_*`` tools and the ``HANDBOOK@`` handlers of the shared
methods live in ``workbench``.

Four tables on portable types — the chain runs on SQLite and PostgreSQL: ``handbook`` (the
handbook itself and its rules), ``handbook_page`` (its tree of pages), ``handbook_mount`` (which
workspace sees which handbook, and whether the agent may write there) and ``handbook_file`` (which
files of ``core_storage`` a page holds, under which title). The chain opens with the ``cxm_*``
revisions, which built the module's tables under its former name; ``hbm_*`` build these four,
move the rows over and drop the old ones.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from fastapi import FastAPI

from src.core.config import Config
from src.core.module import Module
from src.core.scheduler.registry import get_registry
from src.modules.core_changes import ChangeEntity, Code, register_entity
from src.modules.core_lookup import LookupType, register_type
from src.modules.core_storage.constants import FILE_CODE_PREFIX
from src.modules.handbook import models
from src.modules.handbook.api import router
from src.modules.handbook.constants import HANDBOOK_CODE_PREFIX
from src.modules.handbook.file_holders import register_file_holders
from src.modules.handbook.lookup import handbook_preview
from src.modules.handbook.tasks.file_owners_task import FileOwnersTask
from src.modules.workspace.constants import WORKSPACE_CODE_PREFIX

# What the change feed sees of this module. The names are a public contract with the frontend;
# the refs are what a screen recognises "this is about me" by: the handbook's view by its
# handbook, a page's children by their parent, a workspace's canvas by the workspace. A mount has
# no code of its own — it is named by the handbook it mounts.
CHANGE_ENTITIES = (
    ChangeEntity("handbook.handbook", models.Handbook, id=Code("code", HANDBOOK_CODE_PREFIX)),
    ChangeEntity(
        "handbook.page",
        models.HandbookPage,
        id=Code("code", HANDBOOK_CODE_PREFIX),
        refs=(
            Code("handbook_code", HANDBOOK_CODE_PREFIX),
            Code("parent_code", HANDBOOK_CODE_PREFIX),
        ),
    ),
    ChangeEntity(
        "handbook.mount",
        models.HandbookMount,
        id=Code("handbook_code", HANDBOOK_CODE_PREFIX),
        refs=(Code("workspace_code", WORKSPACE_CODE_PREFIX),),
    ),
    # A file's binding to a page, named by the file; the page's view knows it by the page.
    ChangeEntity(
        "handbook.file",
        models.HandbookFile,
        id=Code("file_code", FILE_CODE_PREFIX),
        refs=(Code("page_code", HANDBOOK_CODE_PREFIX),),
    ),
)

_HERE = Path(__file__).resolve().parent


class HandbookModule(Module):
    name: ClassVar[str] = "handbook"
    description: ClassVar[str] = "Handbook: development rules shared across projects."
    migrations_dir = _HERE / "migrations" / "versions"
    internal_router = router
    internal_router_prefix = "/handbook"

    def configure(self, app: FastAPI, config: Config) -> None:
        """Tell the change feed about handbooks, pages and mounts; answer for ``HANDBOOK@`` in the
        lookup; schedule the reconciliation of the pages' storage owners (``FileOwnersTask``); read
        ``HANDBOOK@`` of a page as the holder of a served file and of an upload (``file_holders``).

        No hook for a workspace's final deletion: pages belong to a handbook, not to a workspace,
        and the cascade from ``workspaces`` takes only the mounts — no page, no file binding.
        """
        for entity in CHANGE_ENTITIES:
            register_entity(entity)
        register_type(LookupType(HANDBOOK_CODE_PREFIX, handbook_preview))
        register_file_holders()
        if get_registry().get(FileOwnersTask.MODULE, FileOwnersTask.CODE) is None:
            FileOwnersTask.register()


__all__ = ["CHANGE_ENTITIES", "HandbookModule"]
