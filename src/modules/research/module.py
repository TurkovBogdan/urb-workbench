"""The ``research`` module — researches carried from a topic to a report with citations.

**Level 2**: on top of the core, the platform and ``web_search`` (level 1), whose runs find the
links and whose pages carry the material; web_search knows nothing of research and is reached
through its ``service``. Not bound to workspaces: researches are shared by the whole
installation, as their runs and pages are.

Six tables, built by the ``rsm_*`` migrations on portable types: groups (``research_group``) — a
layout over the registry; a research (``research_index``) with its areas, notes, searches (a link
to a run) and sources (a page found and reviewed). Every table is soft-deleted; a deletion takes
the branch under it with one mark, and a restore brings back what carries it (``crud.tree``).

The module's own surface is HTTP in the ``internal`` zone (``api.py``, subprefix ``/research``) for
the interface. The agent reaches the same data through its MCP server, which is not here: it lives
in the ``workbench`` module one level up, a thin adapter over this CRUD and these services.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from fastapi import FastAPI

from src.core.config import Config
from src.core.module import Module
from src.modules.core_changes import ChangeEntity, Code, register_entity
from src.modules.core_lookup import LookupType, register_type
from src.modules.research import lookup
from src.modules.research import models  # noqa: F401 — registers the tables in Base.metadata
from src.modules.research.api import router
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    AREA_ENTITY,
    GROUP_CODE_PREFIX,
    GROUP_ENTITY,
    NOTE_CODE_PREFIX,
    NOTE_ENTITY,
    RESEARCH_CODE_PREFIX,
    RESEARCH_ENTITY,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_DOCUMENT_ENTITY,
    SOURCE_QUERY_CODE_PREFIX,
    SOURCE_QUERY_ENTITY,
)

_HERE = Path(__file__).resolve().parent

_RESEARCH_REF = Code("research_code", RESEARCH_CODE_PREFIX)
_AREA_REF = Code("area_code", AREA_CODE_PREFIX)

# What the change feed sees of this module — the names are a public contract with the interface.
# The refs are exactly those a screen recognises «this is about me» by: the registry by the group,
# a research's page by its research, an area's by its area, a search's by its search.
CHANGE_ENTITIES = (
    ChangeEntity(GROUP_ENTITY, models.ResearchGroup, id=Code("code", GROUP_CODE_PREFIX)),
    ChangeEntity(
        RESEARCH_ENTITY,
        models.Research,
        id=Code("code", RESEARCH_CODE_PREFIX),
        refs=(Code("group_code", GROUP_CODE_PREFIX),),
    ),
    ChangeEntity(AREA_ENTITY, models.ResearchArea, id=Code("code", AREA_CODE_PREFIX), refs=(_RESEARCH_REF,)),
    ChangeEntity(NOTE_ENTITY, models.ResearchNote, id=Code("code", NOTE_CODE_PREFIX), refs=(_RESEARCH_REF,)),
    ChangeEntity(
        SOURCE_QUERY_ENTITY,
        models.ResearchSourceQuery,
        id=Code("code", SOURCE_QUERY_CODE_PREFIX),
        refs=(_RESEARCH_REF, _AREA_REF),
    ),
    ChangeEntity(
        SOURCE_DOCUMENT_ENTITY,
        models.ResearchSourceDocument,
        id=Code("code", SOURCE_DOCUMENT_CODE_PREFIX),
        refs=(_RESEARCH_REF, _AREA_REF, Code("query_code", SOURCE_QUERY_CODE_PREFIX)),
    ),
)

LOOKUP_TYPES = (
    LookupType(GROUP_CODE_PREFIX, lookup.group_preview),
    LookupType(RESEARCH_CODE_PREFIX, lookup.research_preview),
    LookupType(AREA_CODE_PREFIX, lookup.area_preview),
    LookupType(NOTE_CODE_PREFIX, lookup.note_preview),
    LookupType(SOURCE_QUERY_CODE_PREFIX, lookup.query_preview),
    LookupType(SOURCE_DOCUMENT_CODE_PREFIX, lookup.source_preview),
)


class ResearchModule(Module):
    name: ClassVar[str] = "research"
    description: ClassVar[str] = (
        "Research: researches with areas, searches, reviewed sources and notes, filed in groups; "
        "the links and the pages come from web search."
    )
    migrations_dir = _HERE / "migrations" / "versions"
    internal_router = router
    internal_router_prefix = "/research"

    def configure(self, app: FastAPI, config: Config) -> None:
        """Tell the change feed what of the module the interface sees (``CHANGE_ENTITIES``) and
        answer for the module's codes in the lookup (``LOOKUP_TYPES``)."""
        for entity in CHANGE_ENTITIES:
            register_entity(entity)
        for kind in LOOKUP_TYPES:
            register_type(kind)


__all__ = ["CHANGE_ENTITIES", "LOOKUP_TYPES", "ResearchModule"]
