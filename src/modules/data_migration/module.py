"""The ``data_migration`` module — the researches of urb-research brought into this installation.

urb-research builds a full snapshot of its researches and of the web search runs and pages under
them (a ``.urbk`` archive, its FORMAT.md). A person takes it in on the migration page of the
settings: the archive goes to a temporary folder of the module, the run checks it whole, takes a
copy of the installation and writes the tables piece by piece as the page asks (``runs``). Texts
land as they are — the codes they quote are the error repair's (``content_repair``), and neither
module calls the other; codes of rows land cut to ten characters, upper case (``tables``).

**Level 3.** The module writes into ``research`` (level 2) and ``web_search`` (level 1) through
their own import writes, and lives in neither: when the migration is over, it can go whole. No
module imports it — ``tests/apps/test_python_layer_boundaries.py``. No table and no state of its
own.
"""

from __future__ import annotations

from typing import ClassVar

from src.core.module import Module
from src.modules.data_migration.api import router
from src.modules.data_migration.constants import MODULE_NAME


class DataMigrationModule(Module):
    name: ClassVar[str] = MODULE_NAME
    description: ClassVar[str] = (
        "Data migration: the researches of urb-research, with their web search runs and pages, "
        "imported from a full snapshot."
    )
    internal_router = router
    internal_router_prefix = "/data-migration"


__all__ = ["DataMigrationModule"]
