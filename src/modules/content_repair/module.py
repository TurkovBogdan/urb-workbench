"""The ``content_repair`` module — the codes quoted in texts brought to the current words.

When a code's word changes, the schema migrates and the interface learns the new word, but the
texts — briefs, journals, notes, handbook pages, researches — go on quoting the old one, and the
installation no longer reads it. This module rewrites them: a person starts a run on the error
repair page of the settings, whenever and as often as they like; the run takes a copy of the
installation first and the page leads it piece by piece (``runs``). Never inside an update: an
installation may hold more texts than an update can afford to walk.

**The top level.** The module reads and writes the texts of every module above the platform and
is read by none — ``tests/apps/test_python_layer_boundaries.py`` puts it above ``workbench``. No
table of its own: the content version lives in the module's state (``core_modules_state``),
1 until a run has walked every text, 2 after.
"""

from __future__ import annotations

from typing import ClassVar

from fastapi import FastAPI

from src.core.module import Module
from src.modules.content_repair.api import router
from src.modules.content_repair.constants import (
    CONTENT_VERSION_INITIAL,
    CONTENT_VERSION_KEY,
    MODULE_NAME,
)


class ContentRepairModule(Module):
    name: ClassVar[str] = MODULE_NAME
    description: ClassVar[str] = (
        "Content repair: the codes quoted in every text brought to the current words."
    )
    internal_router = router
    internal_router_prefix = "/content-repair"

    async def on_startup(self, app: FastAPI) -> None:
        """Record the content version an installation starts from — kept once written."""
        await self.store.seed_if_absent(CONTENT_VERSION_KEY, CONTENT_VERSION_INITIAL)


__all__ = ["ContentRepairModule"]
