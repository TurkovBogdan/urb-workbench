"""Source tools — reading, refetching and reviewing the pages a search found.

Sources are never created by hand: ``query_search_run`` finds them. Here are the list (by the level
of a research / an area / a search, with an optional filter by state), the detail with the page's
text, fetching the material again (``sources_refetch``: the same levels plus a single source, at
most ``SOURCES_REFETCH_MAX`` codes a call) and the review in one call (``source_review``: keep or
filter, and a relevance).

A fruitless code in ``sources_refetch`` **does not fail the call**: in a batch of six, one miss must
not cancel the work on the other five, so misses go into the report (``skipped``), and a refusal is
left to what breaks the call as a whole — an empty list, too many codes, no fetch route ready.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    DOC_FILTERED,
    DOC_KEPT,
    DOC_STATUSES,
    RELEVANCE_MAX,
    RELEVANCE_MIN,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_QUERY_CODE_PREFIX,
)
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.crud.source_document import SourceDocumentWithPage
from src.modules.research.services.refetch import refetch_sources
from src.modules.web_search import service as web_search
from src.modules.workbench.research.codes import bare_code, code_prefix, names_nothing, strip_prefix
from src.modules.workbench.research.dto import (
    AgentSkippedCode,
    AgentSourceDocumentDetail,
    AgentSourceDocumentReviewed,
    AgentSourceDocumentRow,
    AgentSourcesRefetched,
    agent_source_document_detail,
    agent_source_document_row,
    agent_source_document_scan,
)
from src.modules.workbench.research.refusals import not_found
from src.modules.workbench.research.tools.failures import page_failures

if TYPE_CHECKING:  # fastmcp fork — backend only (via research_mcp_server(ctx))
    from fastmcp import FastMCP

_DECISION_STATUS = {"keep": DOC_KEPT, "filter": DOC_FILTERED}

_LIST_BY_LEVEL = {
    SOURCE_QUERY_CODE_PREFIX: source_document_crud.source_document_list_by_query,
    AREA_CODE_PREFIX: source_document_crud.source_document_list_by_area,
    RESEARCH_CODE_PREFIX: source_document_crud.source_document_list_by_research,
}

# The live row of a level: a code that is gone or in the trash answers «not found», not an empty
# list — the agent checks that nothing is left to review by an empty list, and a typo must not pass.
_LIVE_LEVEL = {
    SOURCE_QUERY_CODE_PREFIX: source_query_crud.source_query_get,
    AREA_CODE_PREFIX: area_crud.area_get,
    RESEARCH_CODE_PREFIX: research_crud.research_get,
}

# The ceiling of codes a call. The refetch blocks, and the agent should see what it is getting into:
# six codes is a wait one can still picture, not «how long will this take».
SOURCES_REFETCH_MAX = 6

SKIP_NOT_FOUND = "not_found"
SKIP_NOT_A_SOURCE_CODE = "not_a_source_code"
SKIP_NOTHING_TO_FIX = "nothing_to_fix"


def _checked_status(status: str | None) -> str | None:
    """A state to filter by, or ``None`` for every source. An unknown one is refused: the list is
    how the agent checks that nothing is left to review, and a typo answered with an empty list
    would read as «all reviewed»."""
    if status is not None and status not in DOC_STATUSES:
        raise ValueError(
            f"Unknown source status {status!r} — pass one of: {', '.join(DOC_STATUSES)}, or omit "
            "it for every source."
        )
    return status


async def _sources_without_material(code: str) -> list[SourceDocumentWithPage] | str:
    """The sources without material under a code — ``error``, or a page without a text — or why
    the code gave nothing.

    A level code that is gone or in the trash is ``not_found``, told apart from a live level with
    nothing to fix; so is a code under a word no module hands out — it names nothing.
    """
    if names_nothing(code):
        return SKIP_NOT_FOUND
    prefix = code_prefix(code)
    bare = strip_prefix(code) or ""
    if prefix == SOURCE_DOCUMENT_CODE_PREFIX:
        found = await source_document_crud.source_document_get(bare)
        if found is None:
            return SKIP_NOT_FOUND
        return [found] if source_document_crud.needs_material(*found) else SKIP_NOTHING_TO_FIX
    level = _LIST_BY_LEVEL.get(prefix)
    if level is None:
        return SKIP_NOT_A_SOURCE_CODE
    if await _LIVE_LEVEL[prefix](bare) is None:
        return SKIP_NOT_FOUND
    return await level(bare, without_material=True) or SKIP_NOTHING_TO_FIX


async def _collect_broken(
    codes: list[str],
) -> tuple[list[SourceDocumentWithPage], list[AgentSkippedCode]]:
    """The codes unfolded to their sources without material; every fruitless code — a line of the
    report.

    Sources are gathered by their own code: codes may overlap (a research and its own area), and a
    page would otherwise be fetched twice in one call.
    """
    broken: dict[str, SourceDocumentWithPage] = {}
    skipped: list[AgentSkippedCode] = []
    for code in dict.fromkeys(codes):
        found = await _sources_without_material(code)
        if isinstance(found, str):
            skipped.append(AgentSkippedCode(code=code, reason=found))
            continue
        broken.update({doc.code: (doc, page) for doc, page in found})
    return list(broken.values()), skipped


def register(mcp: "FastMCP") -> None:

    @mcp.tool()
    async def sources_list(code: str, status: str | None = None) -> list[AgentSourceDocumentRow]:
        """List sources under a research / area / query, in search-launch order.

        The level is the kind of code you pass (RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@); a
        code that is gone or in the trash is refused as not found. `url` and `title` come from the
        page — `title` is the one the search engine gave the link, not the page's own heading (it
        may be a site name or cut short): read the body to know what the page is. A source without
        material carries `error` — why its page did not come — and `retry_at` — when web search
        fetches it again by itself. Sources are found by query_search_run — there is no manual
        create.

        Args:
            code: A RESEARCH@ / RESEARCH_AREA@ / RESEARCH_QUERY@ code — sources of that level.
            status: Optional filter — pending / kept / filtered / error.
        """
        prefix = code_prefix(code)
        level = _LIST_BY_LEVEL.get(prefix)
        if level is None:
            raise ValueError(
                f"code must be a {RESEARCH_CODE_PREFIX}@ / {AREA_CODE_PREFIX}@ / "
                f"{SOURCE_QUERY_CODE_PREFIX}@ code."
            )
        bare = strip_prefix(code) or ""
        wanted = _checked_status(status)
        if await _LIVE_LEVEL[prefix](bare) is None:
            raise not_found(prefix, bare)
        rows = await level(bare, status=wanted)
        failures = await page_failures(rows)
        return [agent_source_document_row(doc, page, failures.get(doc.page_code)) for doc, page in rows]

    @mcp.tool()
    async def sources_refetch(codes: list[str]) -> AgentSourcesRefetched:
        """Bring the material to sources that have none. Takes up to 6 codes at once.

        Use it when sources came back `error`. A source's status never changes by itself — a
        search is a snapshot — so this is the only way to get their bodies. Web search may have
        fetched a page by itself since the search: a page that holds its text already is taken as
        it is, with no download; only the pages without one are downloaded again. It
        does NOT search again — the found set does not change and no new sources appear.
        Blocking.

        `sources` lists the sources it worked on, each with its new status: `pending` means the
        material is in and the source is now yours to review, `error` means it failed again, and
        its `error` says why. A site that refuses or a page that is gone (`access_denied`,
        `blocked`, `not_found`) will not come with another refetch — tell the user. A failure of
        the moment (`timeout`, `rate_limited`, `upstream_down`, `engine_*`) may: when `retry_at` is
        set, web search tries the page again by itself then, and a refetch after that time takes
        the text without downloading. Do not retry in a loop. `skipped` lists the codes
        that produced nothing, with a reason: `nothing_to_fix` (no source without material
        there), `not_found` (no such source, area, search or research — or it is in the trash),
        `not_a_source_code` (not a RESEARCH_SOURCE@ / RESEARCH_QUERY@ / RESEARCH_AREA@ / RESEARCH@
        code). Codes may overlap — a research and its own area — without downloading anything
        twice.

        Args:
            codes: What to fix, 1..6 codes, levels may be mixed — RESEARCH_SOURCE@ (one source),
                RESEARCH_QUERY@ (one search run), RESEARCH_AREA@ or RESEARCH@ (everything under
                it).
        """
        if not codes:
            raise ValueError("Pass at least one code.")
        if len(codes) > SOURCES_REFETCH_MAX:
            raise ValueError(f"At most {SOURCES_REFETCH_MAX} codes per call, got {len(codes)}.")
        broken, skipped = await _collect_broken(codes)
        try:
            rows = await refetch_sources(broken)
        except web_search.FetchRouteUnavailableError as error:
            raise ValueError(f"Cannot refetch: {error}.") from error
        failures = await page_failures(rows)
        return AgentSourcesRefetched(
            sources=[agent_source_document_scan(doc, page, failures.get(doc.page_code)) for doc, page in rows],
            skipped=skipped,
        )

    @mcp.tool()
    async def source_get(source_code: str) -> AgentSourceDocumentDetail:
        """Return one source — assessment + url/title/body (joined from the page).

        `title` is the one the search engine gave the link, not the page's own heading. Status
        `error` means the search did not get the page's text, and the body is null — `error` says
        why, `retry_at` when web search tries the page again by itself — unless web search has
        fetched the page since: then the body shows here, but the source stays `error`
        until sources_refetch takes that text (no download) and moves it to `pending`. Either way
        call sources_refetch before reviewing it. Do not fall back to `summary` (the search
        engine's snippet) as if it were the material.

        Args:
            source_code: The source code (from sources_list / query_search_run).
        """
        bare = bare_code(source_code, SOURCE_DOCUMENT_CODE_PREFIX) or ""
        found = await source_document_crud.source_document_get(bare)
        if found is None:
            raise not_found(SOURCE_DOCUMENT_CODE_PREFIX, bare)
        doc, page = found
        failure = (await page_failures([found])).get(doc.page_code)
        return agent_source_document_detail(
            doc, page, failure, body=await web_search.page_body_get(doc.page_code)
        )

    @mcp.tool()
    async def source_review(
        source_code: str, decision: str, relevance: int, note: str | None = None
    ) -> AgentSourceDocumentReviewed:
        """Review a source in one call — decision + rating. Sets the source's status.

        Every `pending` source must be reviewed; review them all before writing the
        area/research synthesis. A `keep` source is one you will cite in a body by its code.
        Returns the source's code and the status your decision put it in (`kept` / `filtered`).
        A source in `error` is refused as having no content, even when its page has been fetched
        since: run sources_refetch first — it takes such a text without downloading and moves the
        source to `pending`.

        Args:
            source_code: The source to review.
            decision: `keep` (goes into the synthesis, cite it by its code) or `filter`
                (rejected — give a reason in note).
            relevance: Importance 1–10 (1 = junk, 5 = medium/duplicate, 10 = key).
            note: Reason / usefulness — mainly for a filtered source.
        """
        bare = bare_code(source_code, SOURCE_DOCUMENT_CODE_PREFIX) or ""
        status = _DECISION_STATUS.get(decision)
        if status is None:
            raise ValueError("decision must be 'keep' or 'filter'.")
        if not RELEVANCE_MIN <= relevance <= RELEVANCE_MAX:
            raise ValueError(f"relevance must be between {RELEVANCE_MIN} and {RELEVANCE_MAX}.")
        row = await source_document_crud.source_document_review(
            bare, status=status, relevance=relevance, note=note
        )
        if row is None:
            raise not_found(SOURCE_DOCUMENT_CODE_PREFIX, bare)
        return AgentSourceDocumentReviewed.model_validate(row)


__all__ = ["SOURCES_REFETCH_MAX", "register"]
