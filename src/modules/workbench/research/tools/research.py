"""Research tools — the registry of researches, and the searches of an area.

A thin adapter over the CRUD: a tool shapes the call, the CRUD writes, the DTO answers.
``query_search_run`` is the one that reaches past the CRUD: it searches the web through
web_search, blocking, and records what came as a search with its sources
(``research.services.search_run``). A search answers with how its run ended — a failed engine and
an empty result must not look alike to the agent.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.research.constants import AREA_CODE_PREFIX, GROUP_CODE_PREFIX, RESEARCH_CODE_PREFIX
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.dto import group_fields
from src.modules.research.errors import AREA_DELETED, ResearchRuleError
from src.modules.research.models import ResearchGroup
from src.modules.research.services.search_run import run_area_search
from src.modules.web_search import service as web_search
from src.modules.workbench.research.codes import bare_code, code_prefix, strip_prefix
from src.modules.workbench.research.dto import (
    AgentAreaScan,
    AgentNoteScan,
    AgentResearchCreated,
    AgentResearchDetail,
    AgentResearchRow,
    AgentResearchScan,
    AgentSourceQueryRun,
    AgentSourceQueryScan,
    agent_research_row,
    agent_source_document_scan,
    agent_source_query_scan,
)
from src.modules.workbench.research.refusals import not_found
from src.modules.workbench.research.tools.failures import page_failures

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP

_SEARCHES_BY_LEVEL = {
    AREA_CODE_PREFIX: source_query_crud.source_query_list_by_area,
    RESEARCH_CODE_PREFIX: source_query_crud.source_query_list_by_research,
}

# The live parent of the searches: a code that is gone or in the trash answers «not found», not an
# empty list a typo would pass for.
_LIVE_PARENT = {
    AREA_CODE_PREFIX: area_crud.area_get,
    RESEARCH_CODE_PREFIX: research_crud.research_get,
}


async def _live_group(bare: str | None) -> ResearchGroup | None:
    """The group a research is filed into; ``None`` / ``""`` — none named. A code that finds no
    live group is a refusal, before anything is written."""
    if not bare:
        return None
    group = await group_crud.group_get(bare)
    if group is None:
        raise not_found(GROUP_CODE_PREFIX, bare)
    return group


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def research_create(
        title: str,
        description: str | None = None,
        body: str | None = None,
        group_code: str | None = None,
    ) -> AgentResearchCreated:
        """Start a research (knowledge artifact) and register it. Returns only its code.

        A field over its limit is refused, naming its length — nothing is cut.

        Args:
            title: The research title / name (up to 96 chars, one line).
            description: Optional short description / abstract (up to 512 chars).
            body: Optional main body in markdown (fill in as the research progresses).
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
            group_code: Optional RESEARCH_GROUP@ code to file this research under (see
                group_list); skip it unless the user asked for grouping.
        """
        group = bare_code(group_code, GROUP_CODE_PREFIX)
        await _live_group(group)
        row = await research_crud.research_create(
            title=title, description=description, body=body, group_code=group or None
        )
        return AgentResearchCreated.model_validate(row)

    @mcp.tool()
    async def research_get(research_code: str) -> AgentResearchDetail:
        """Return one research in full — its fields and body, plus its areas and notes.

        Areas and notes are the scan layer (code, title, description — a note also its kind),
        in the order they were created — the order of the plan, which edits do not change.
        group_code / group_name say which group the research is filed in (empty when it is not
        filed anywhere); group_name is derived from the group, so rename a group with
        group_update, never here.

        Args:
            research_code: The research code returned by research_create.
        """
        bare = bare_code(research_code, RESEARCH_CODE_PREFIX) or ""
        found = await research_crud.research_get_with_group(bare)
        if found is None:
            raise not_found(RESEARCH_CODE_PREFIX, bare)
        row, group = found
        areas = await area_crud.area_list_by_research(bare)
        notes = await note_crud.note_list_by_research(bare)
        return AgentResearchDetail(
            code=row.code,
            title=row.title,
            description=row.description,
            **group_fields(group),
            body=row.body,
            areas=[AgentAreaScan.model_validate(area) for area in areas],
            notes=[AgentNoteScan.model_validate(note) for note in notes],
            updated_at=row.updated_at,
        )

    @mcp.tool()
    async def research_list(group_code: str | None = None) -> list[AgentResearchRow]:
        """List researches, most recently updated first.

        Each row: code, title, description, its group (group_code / group_name — empty when the
        research is not filed in a group) and updated_at.

        Args:
            group_code: Omit for every research; pass a RESEARCH_GROUP@ code for that group only,
                or an empty string for the researches that sit in no group.
        """
        group = bare_code(group_code, GROUP_CODE_PREFIX)
        await _live_group(group)
        return [
            agent_research_row(row, filed_in)
            for row, filed_in in await research_crud.research_list_with_group(group_code=group)
        ]

    @mcp.tool()
    async def research_update(
        research_code: str,
        title: str | None = None,
        description: str | None = None,
        body: str | None = None,
        group_code: str | None = None,
    ) -> AgentResearchScan:
        """Update a research's title / description / body / group (omit a field to keep it).

        Returns the updated scan (code, title, description, group). For incremental body edits
        use body_replace / body_set_section / body_add. A field over its limit is refused.

        Args:
            research_code: The research to update.
            title: New title (up to 96 chars, one line), or omit to keep the current one.
            description: New short description (up to 512 chars), or omit to keep.
            body: New main body in markdown, or omit to keep the current one.
                Markup rules — skill_get('body-markup'); a diagram in it — skill_get('mermaid').
            group_code: RESEARCH_GROUP@ code to file this research in, or an empty string to take
                it out of its group; omit to keep.
        """
        bare = bare_code(research_code, RESEARCH_CODE_PREFIX) or ""
        group_bare = bare_code(group_code, GROUP_CODE_PREFIX)
        group = await _live_group(group_bare)
        row = await research_crud.research_update(
            bare, title=title, description=description, body=body, group_code=group_bare
        )
        if row is None:
            raise not_found(RESEARCH_CODE_PREFIX, bare)
        if group is None and row.group_code:
            group = await group_crud.group_get(row.group_code)
        return AgentResearchScan(
            code=row.code,
            title=row.title,
            description=row.description,
            **group_fields(group),
        )

    @mcp.tool()
    async def query_search_run(area_code: str, query: str) -> AgentSourceQueryRun:
        """Run a web search for an area and record it as a search (blocking).

        Runs a web search to completion and records it under the area as a search, whatever it
        brought. The answer: `code` — the RESEARCH_QUERY@ of that search (sources_list and
        query_search_list take it); `status` — `done` when the search engine answered, `error`
        when it failed; `error` — why it failed; `sources` — every page it found, registered as
        a source (no body — read one with source_get). `done` with no sources means the engine
        found nothing for this query. A failed search has no sources and is NOT an empty
        result: read `error` — a query the engine rejected is yours to rephrase, an engine
        without access or out of quota is the user's to fix, so tell them instead of retrying.
        An empty query is refused before the network. Prefer delegating an area's searches to
        a dedicated sub-agent: the call blocks and every returned source must then be reviewed.

        NEXT STEP IS MANDATORY: a source that comes back `pending` has its material. Read each
        with source_get and judge it with source_review (keep/filter + relevance) before writing
        any synthesis — a source left `pending` is unfinished work.

        FETCHING IS SEPARATE FROM SEARCHING and can fail on its own: a source whose page did
        not download during the search comes back `error` instead of `pending`, and has no body
        to read; its `error` says why and `retry_at` when web search tries the page again by
        itself. The search is a snapshot — a source never changes by itself, so never wait or
        poll for a body to appear. sources_refetch takes a text web search fetched since without
        downloading again and downloads the rest. An `error` source cannot be reviewed —
        there is nothing to judge it by until sources_refetch brings its material in.

        Args:
            area_code: The area to search sources for (its research is taken from the area).
            query: The search query text, up to 2000 characters.
        """
        bare = bare_code(area_code, AREA_CODE_PREFIX) or ""
        if await area_crud.area_get(bare) is None:
            raise not_found(AREA_CODE_PREFIX, bare)
        try:
            found = await run_area_search(bare, query)
        except ResearchRuleError as error:
            # The run blocks: the area may go to the trash while it lasts, and the domain refuses
            # the recording in the person's words.
            if error.code == AREA_DELETED:
                raise not_found(AREA_CODE_PREFIX, bare) from error
            raise
        failures = await page_failures(found.sources)
        return AgentSourceQueryRun(
            code=found.search.code,
            status=found.run.status,
            error=found.run.error_text,
            sources=[
                agent_source_document_scan(doc, page, failures.get(doc.page_code))
                for doc, page in found.sources
            ],
        )

    @mcp.tool()
    async def query_search_list(code: str) -> list[AgentSourceQueryScan]:
        """List the searches (source-queries) under an area or a research.

        Each row: the search's code, its area, the query, and how it ended — `status` `done`
        (the engine answered, whether or not it found anything) or `error` (it failed, the
        reason in `error`). A code that is gone or in the trash is refused as not found.

        Args:
            code: A RESEARCH_AREA@ code (its searches) or a RESEARCH@ code (all its searches).
        """
        prefix = code_prefix(code)
        searches_of = _SEARCHES_BY_LEVEL.get(prefix)
        if searches_of is None:
            raise ValueError(f"code must be a {AREA_CODE_PREFIX}@ or {RESEARCH_CODE_PREFIX}@ code.")
        bare = strip_prefix(code) or ""
        if await _LIVE_PARENT[prefix](bare) is None:
            raise not_found(prefix, bare)
        rows = await searches_of(bare)
        run_codes = [row.search_code for row in rows]
        runs = {
            run.code: run
            for run in await web_search.search_list_by_codes(run_codes, include_deleted=True)
        }
        return [agent_source_query_scan(row, runs.get(row.search_code)) for row in rows]


__all__ = ["register"]
