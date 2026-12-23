"""DTOs of the ``research`` server — what its tools return, and nothing else does.

The rules of ``workbench/dto.py`` hold here too. The interface's contracts stay with the module that
owns the data (``research/dto.py``) and share nothing with these, even where the fields coincide: a
field added there for a column of a table would start costing the agent context in every session.
An agent class has no docstring — pydantic would put it into the tool's schema, and the agent would
pay for it on every connection — so its notes are comments above it. The names are urb-research's:
the schemas carry them (``$defs``), and a client caches them.

A code goes out with its type word through the code types of ``research.dto`` — the module that owns
the entity names it. The body editor answers with a plain ``code``: it edits three types at once.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, NamedTuple

from pydantic import BaseModel, ConfigDict

from src.core.utils.date import DatetimeUTCStr
from src.modules.research.dto import (
    AreaCode,
    GroupCode,
    NoteCode,
    ResearchCode,
    SourceDocumentCode,
    SourceQueryCode,
    group_fields,
)

if TYPE_CHECKING:
    from src.modules.research.models import (
        Research,
        ResearchGroup,
        ResearchSourceDocument,
        ResearchSourceQuery,
    )
    from src.modules.web_search.service import WebSearch, WebSearchPage


# ── groups ────────────────────────────────────────────────────────────────────
class AgentGroupCreated(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: GroupCode


# How a group looks (``icon`` / ``color``) and where it stands in the list (``sort``) is the
# person's choice in the interface, so the surfaces part here: the agent gets this set, the page
# ``research.dto.GroupRow``.
class AgentGroupScan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: GroupCode
    title: str
    description: str = ""
    updated_at: DatetimeUTCStr


# ── researches ────────────────────────────────────────────────────────────────
class AgentResearchCreated(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: ResearchCode


# ``group_code`` ``None`` — filed nowhere. ``group_name`` comes by a join, it is not kept in the
# research: a copy would drift from the group on a rename, and it has no edit of its own — a group is
# renamed with group_update.
class AgentResearchScan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: ResearchCode
    title: str
    description: str = ""
    group_code: GroupCode | None = None
    group_name: str = ""


class AgentResearchRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: ResearchCode
    title: str
    description: str = ""
    group_code: GroupCode | None = None
    group_name: str = ""
    updated_at: DatetimeUTCStr


# No date of the last edit in the agent's scans: the lists come ordered by it already, and the date
# itself says nothing — an area made and never touched carries the date it was made, so done and
# not done cannot be told apart by it. The interface reads the date as a column.
class AgentAreaScan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: AreaCode
    title: str
    description: str = ""


# ``kind`` stands on par with the title: the kind is what a note is (a finding, a guess, an open
# question, …), and the agent decides by it what to do with the note.
class AgentNoteScan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: NoteCode
    kind: str
    title: str
    description: str = ""


class AgentResearchDetail(AgentResearchScan):
    body: str = ""
    areas: list[AgentAreaScan] = []
    notes: list[AgentNoteScan] = []
    updated_at: DatetimeUTCStr


# ── areas ─────────────────────────────────────────────────────────────────────
class AgentAreaCreated(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: AreaCode


class AgentAreaDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: AreaCode
    title: str
    description: str = ""
    objective: str = ""
    scope: str = ""
    expectations: str = ""
    body: str = ""
    updated_at: DatetimeUTCStr


# ── notes ─────────────────────────────────────────────────────────────────────
class AgentNoteCreated(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: NoteCode


class AgentNoteDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: NoteCode
    kind: str
    title: str
    description: str = ""
    body: str = ""
    updated_at: DatetimeUTCStr


# ── searches and sources ──────────────────────────────────────────────────────
# A search for the agent: its code, the query and the area it ran in. ``area_code`` is not the way
# up here but a key to group by: query_search_list takes a research's code too, and then searches
# of different areas lie in one list — without it there is no seeing which area was searched less
# than the others, short of calling the list per area. ``status`` / ``error`` — how its run ended,
# as in AgentSourceQueryRun; ``None`` only when web_search no longer has the run.
class AgentSourceQueryScan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: SourceQueryCode
    area_code: AreaCode
    query: str
    status: str | None = None
    error: str | None = None


# A source as it was just found or fetched again. ``status`` is all of its outcome: ``pending`` — the
# material is in and it is time to review, ``error`` — fetch it again (``sources_refetch``). There is
# no review yet, so no verdict either — the row of a list adds it. ``title`` is no ornament: a source
# code written into a body leads to its page, and the agent words the text around it knowing what the
# page is — but it is the title the search engine gave the link, not the page's own heading.
# ``error`` / ``retry_at`` say why a page without a text did not come and when web_search fetches it
# again by itself: by them the agent tells a site that refuses from a moment's failure, and waiting
# from refetching. Both are empty while the page holds its text.
class AgentSourceDocumentScan(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: SourceDocumentCode
    status: str
    url: str | None = None
    title: str | None = None
    error: str | None = None
    retry_at: DatetimeUTCStr | None = None


# A row of the list of sources: the scan plus the verdict passed earlier. ``note`` / ``relevance``
# are how a review remembers itself: back in an area — or taking it over from another agent — they
# tell the key kept source from a filtered one and why. The engine's snippet (``summary``) is left
# out on purpose: judging by it is forbidden, the material is read with source_get.
class AgentSourceDocumentRow(AgentSourceDocumentScan):
    note: str = ""
    relevance: int | None = None


# The outcome of source_review: the code and the state the decision put the source in. The relevance
# and the note are input of the same call, and the page takes no part in a review — an echo of the
# agent's own input would be paid for on every source reviewed, and an area holds dozens.
class AgentSourceDocumentReviewed(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: SourceDocumentCode
    status: str


# A source with its material: ``body`` is the page's text, ``None`` — the page never came; then
# ``error`` / ``retry_at`` say why and when web_search tries it again, as in the scan.
class AgentSourceDocumentDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: SourceDocumentCode
    status: str
    url: str | None = None
    title: str | None = None
    error: str | None = None
    retry_at: DatetimeUTCStr | None = None
    summary: str = ""
    note: str = ""
    relevance: int | None = None
    body: str | None = None
    updated_at: DatetimeUTCStr


# The outcome of query_search_run: the search it recorded — ``code`` is the RESEARCH_QUERY@ that
# sources_list and query_search_list take, so no search has to be matched by order — and how its
# run ended.
# ``done`` — the engine answered, and ``sources`` is what it found, empty when it found nothing;
# ``error`` — the engine failed, ``error`` says why, and there are no sources: a failure must never
# read as an empty result.
class AgentSourceQueryRun(BaseModel):
    code: SourceQueryCode
    status: str
    error: str | None = None
    sources: list[AgentSourceDocumentScan] = []


# A code that had nothing to fetch — of any type, as it was passed — and why.
class AgentSkippedCode(BaseModel):
    code: str
    reason: str


# Two lists, not one: the agent has two questions — what to read now, and why some codes gave
# nothing. Glued together, they would have to be told apart by empty fields.
class AgentSourcesRefetched(BaseModel):
    sources: list[AgentSourceDocumentScan] = []
    skipped: list[AgentSkippedCode] = []


# ── the body editor ───────────────────────────────────────────────────────────
# The receipt of body_set: the agent wrote the whole body itself, and an echo of its own text is a
# pure waste of context. The length says what it does not know — that exactly what was written was
# kept.
class AgentBodySet(BaseModel):
    code: str
    length: int


# One shape for both modes of body_replace, not a union of two: the agent must know what comes back
# before it calls. ``edits`` — a seam per occurrence, in document order; one in mode ``single``.
# Occurrences closer than a window share their text twice: gluing them would cost the «seam per
# occurrence» that ``replaced`` is checked against.
class AgentBodyReplaced(BaseModel):
    code: str
    replaced: int
    edits: list[str] = []


# body_set_section answers with what was cut, not with what was written: the server reckons the
# section's end by the heading level, and the reach of the cut is the one thing the agent cannot
# foresee. ``stopped_at`` — the heading that ended the block (``None`` — the body did).
class AgentBodySectionSet(BaseModel):
    code: str
    removed: str
    removed_length: int
    stopped_at: str | None = None


# The answer of body_add: the seam is all that can go wrong there — the text is spliced in verbatim,
# with no separator.
class AgentBodyAdded(BaseModel):
    code: str
    edit: str


# ── moving ────────────────────────────────────────────────────────────────────
# An area that moved, the research it left, and how many of its searches and sources went with it —
# the live ones, the rows the agent can read: the count is what the agent cannot see from the codes
# it sent.
class AgentMovedArea(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: AreaCode
    from_research_code: ResearchCode
    searches: int
    sources: int


class AgentMovedNote(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: NoteCode
    from_research_code: ResearchCode


# The answer of move, without the target: the agent named it itself, and the way up is not the
# artifact's. ``unchanged`` — the codes that were in the target already, with their type word: areas
# and notes in one list, as they were sent.
class AgentMoved(BaseModel):
    areas: list[AgentMovedArea] = []
    notes: list[AgentMovedNote] = []
    unchanged: list[str] = []


# ── builders ──────────────────────────────────────────────────────────────────
def agent_research_row(row: Research, group: ResearchGroup | None) -> AgentResearchRow:
    """A row of research_list: the research's own fields and its group's name, by the join."""
    return AgentResearchRow(
        code=row.code,
        title=row.title,
        description=row.description,
        **group_fields(group),
        updated_at=row.updated_at,
    )


def agent_source_query_scan(
    search: ResearchSourceQuery, run: WebSearch | None
) -> AgentSourceQueryScan:
    """A row of query_search_list: the search, and how its run ended — read from web_search."""
    return AgentSourceQueryScan(
        code=search.code,
        area_code=search.area_code,
        query=search.query,
        status=run.status if run else None,
        error=run.error_text if run else None,
    )


class PageFailure(NamedTuple):
    """Why a page without a text did not come — the code of its last failed attempt — and when
    web_search fetches it again by itself (``None`` — it does not)."""

    error: str | None
    retry_at: datetime | None


def _source_scan_fields(
    doc: ResearchSourceDocument, page: WebSearchPage | None, failure: PageFailure | None
) -> dict:
    """What a source is: its code and state, its page's url and title, and why the page did not
    come when it has no text."""
    return dict(
        code=doc.code,
        status=doc.status,
        url=page.url if page else None,
        title=page.title if page else None,
        error=failure.error if failure else None,
        retry_at=failure.retry_at if failure else None,
    )


def agent_source_document_scan(
    doc: ResearchSourceDocument, page: WebSearchPage | None, failure: PageFailure | None = None
) -> AgentSourceDocumentScan:
    return AgentSourceDocumentScan(**_source_scan_fields(doc, page, failure))


def agent_source_document_row(
    doc: ResearchSourceDocument, page: WebSearchPage | None, failure: PageFailure | None = None
) -> AgentSourceDocumentRow:
    return AgentSourceDocumentRow(
        **_source_scan_fields(doc, page, failure), note=doc.note, relevance=doc.relevance
    )


def agent_source_document_detail(
    doc: ResearchSourceDocument,
    page: WebSearchPage | None,
    failure: PageFailure | None = None,
    *,
    body: str | None,
) -> AgentSourceDocumentDetail:
    """The detail of a source; its material comes read from web_search — a DTO is built
    without a session."""
    return AgentSourceDocumentDetail(
        **_source_scan_fields(doc, page, failure),
        summary=doc.summary,
        note=doc.note,
        relevance=doc.relevance,
        body=body,
        updated_at=doc.updated_at,
    )


__all__ = [
    "AgentAreaCreated",
    "AgentAreaDetail",
    "AgentAreaScan",
    "AgentBodyAdded",
    "AgentBodyReplaced",
    "AgentBodySectionSet",
    "AgentBodySet",
    "AgentGroupCreated",
    "AgentGroupScan",
    "AgentMoved",
    "AgentMovedArea",
    "AgentMovedNote",
    "AgentNoteCreated",
    "AgentNoteDetail",
    "AgentNoteScan",
    "AgentResearchCreated",
    "AgentResearchDetail",
    "AgentResearchRow",
    "AgentResearchScan",
    "AgentSkippedCode",
    "AgentSourceDocumentDetail",
    "AgentSourceDocumentReviewed",
    "AgentSourceDocumentRow",
    "AgentSourceDocumentScan",
    "AgentSourceQueryRun",
    "AgentSourceQueryScan",
    "AgentSourcesRefetched",
    "PageFailure",
    "agent_research_row",
    "agent_source_document_detail",
    "agent_source_document_row",
    "agent_source_document_scan",
    "agent_source_query_scan",
]
