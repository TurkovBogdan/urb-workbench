"""The delete tool — one door for every entity of the registry; the code picks what goes.

The type word of the code picks the CRUD deletion (``interface.py`` dispatches the same way). Five
tools of one line each would cost the agent five descriptions in context, while they differ in one
thing only — the cascade, bound to the type and described here in one list.

A deletion is soft: the entity goes to the trash with what hangs under it, under one mark, and the
person restores or purges it in the interface. A group leaves alone — its researches stay, ungrouped
(``detach``). A type without a deletion (``RESEARCH_SOURCE@`` is reviewed or refetched;
``WEB_SEARCH@`` / ``WEB_PAGE@`` are web_search's, shared by every research) and a bare code meet one
refusal that names the forms that do delete.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    GROUP_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_QUERY_CODE_PREFIX,
)
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.workbench.research.codes import code_prefix, strip_prefix

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP

# The read takes live rows only: a row in the trash is gone for the agent, so deleting it again
# answers as a code that names nothing does — ``false``, not the CRUD's "the row is there".
_DELETE_BY_PREFIX = {
    RESEARCH_CODE_PREFIX: (research_crud.research_get, research_crud.research_delete),
    AREA_CODE_PREFIX: (area_crud.area_get, area_crud.area_delete),
    SOURCE_QUERY_CODE_PREFIX: (source_query_crud.source_query_get, source_query_crud.source_query_delete),
    NOTE_CODE_PREFIX: (note_crud.note_get, note_crud.note_delete),
    GROUP_CODE_PREFIX: (group_crud.group_get, group_crud.group_delete),
}

_NOTHING_TO_DELETE = (
    f"code must be a {' / '.join(f'{prefix}@' for prefix in _DELETE_BY_PREFIX)} code — those are "
    f"the entities that can be deleted. A source ({SOURCE_DOCUMENT_CODE_PREFIX}@) is reviewed with "
    "source_review or re-downloaded with sources_refetch, never deleted; WEB_SEARCH@ / WEB_PAGE@ "
    "are the shared web search cache and are not removed from here either."
)


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def delete(code: str) -> bool:
        """Move one entity of any type to the trash. Returns true if it existed.

        The code decides both what goes and what goes with it:
        RESEARCH@ — the research with its areas, notes, searches and the source rows beneath
        them (the pages themselves, held by web search, stay);
        RESEARCH_AREA@ — the area with its searches and sources;
        RESEARCH_QUERY@ — the search run with its sources;
        RESEARCH_NOTE@ — just the note;
        RESEARCH_GROUP@ — the group alone, NO cascade: the researches filed under it are kept and
        simply become ungrouped.

        Nothing is erased: the user can restore it in the app, and only the user can. Until then
        it is gone for you — every tool answers its code as not found — so tell the user rather
        than recreating it.

        A source (RESEARCH_SOURCE@) is not deletable — review it with source_review or
        re-download it with sources_refetch.

        Args:
            code: The entity to delete — a RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@ /
                RESEARCH_NOTE@ / RESEARCH_GROUP@ code.
        """
        entity = _DELETE_BY_PREFIX.get(code_prefix(code))
        if entity is None:
            raise ValueError(_NOTHING_TO_DELETE)
        live, delete_entity = entity
        bare = strip_prefix(code) or ""
        if await live(bare) is None:
            return False
        return await delete_entity(bare)


__all__ = ["register"]
