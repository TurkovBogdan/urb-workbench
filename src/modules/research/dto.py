"""DTOs of ``research`` — what the pages of the interface receive.

The agent's forms are not here: the agent surface lives in the ``workbench`` module and keeps its
own contracts, even where the fields coincide — a shared contract drifts one way, and a field
added for a column of a table would start costing the agent context in every session.

``*Row`` mirrors a table row (``from_attributes``); a detail adds what only its page needs — the
way up (``research_code`` / ``research_title``, ``area_code`` / ``area_title``): a page reached by a
link has no history to go back by. A code goes out with its type word (``prefixed``: only in
JSON, ``model_dump()`` stays bare), a page's and a run's as content_search's ``PAGE@`` and
``SEARCH@``. ``deleted_at`` says a row is in the trash: a detail reads deleted rows too. Dates are
the core's ``DatetimeUTCStr`` — the SQL format the frontend parser expects.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from src.core.utils.date import DatetimeUTCStr
from src.modules.content_search.constants import PAGE_CODE_PREFIX, SEARCH_CODE_PREFIX
from src.modules.research.codes import prefixed
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    GROUP_CODE_PREFIX,
    NOTE_CODE_PREFIX,
    RESEARCH_CODE_PREFIX,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_QUERY_CODE_PREFIX,
)

if TYPE_CHECKING:
    from src.modules.content_search.models import ContentSearchPage
    from src.modules.research.models import ResearchGroup, ResearchSourceDocument

GroupCode = prefixed(GROUP_CODE_PREFIX)
ResearchCode = prefixed(RESEARCH_CODE_PREFIX)
AreaCode = prefixed(AREA_CODE_PREFIX)
NoteCode = prefixed(NOTE_CODE_PREFIX)
SourceQueryCode = prefixed(SOURCE_QUERY_CODE_PREFIX)
SourceDocumentCode = prefixed(SOURCE_DOCUMENT_CODE_PREFIX)
SearchCode = prefixed(SEARCH_CODE_PREFIX)
PageCode = prefixed(PAGE_CODE_PREFIX)


class GroupRow(BaseModel):
    """A group whole: it has no body, so the card and the detail are one set of fields."""

    model_config = ConfigDict(from_attributes=True)

    code: GroupCode
    title: str
    description: str = ""
    icon: str = ""
    color: str = ""
    sort: int
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class GroupListRow(GroupRow):
    """A row of the list of groups: the card plus how many live researches it holds.

    ``research_updated_at`` is the latest update among them — «when work happened here last»;
    ``None`` for an empty group. It is not the group's own ``updated_at``, which moves when the
    person edits its name or icon.
    """

    research_count: int = 0
    research_updated_at: DatetimeUTCStr | None = None


class GroupSearchResult(BaseModel):
    """The groups that stay on the registry page for a query.

    Codes only: the page holds the cards already and needs to know which of them to show.
    ``ungrouped`` is about the pseudo-group «Ungrouped», which is no row and has no code.
    """

    codes: list[GroupCode] = []
    ungrouped: bool = False


class ResearchRow(BaseModel):
    """The fields of a research every one of its forms carries."""

    model_config = ConfigDict(from_attributes=True)

    code: ResearchCode
    title: str
    description: str = ""
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class ResearchListRow(BaseModel):
    """A row of the registry: the group (who and how it looks) and the counters.

    The look of the group rides with the row rather than being fetched with the list of groups: the
    row knows its group already, and handing its mark over at once is cheaper than making every
    consumer of the list hold the groups as well. ``created_at`` is here only: the registry shows
    both dates as columns and sorts by each.
    """

    model_config = ConfigDict(from_attributes=True)

    code: ResearchCode
    title: str
    description: str = ""
    group_code: GroupCode | None = None
    group_name: str = ""
    group_icon: str = ""
    group_color: str = ""
    area_count: int = 0
    query_count: int = 0
    document_count: int = 0
    document_kept: int = 0
    document_filtered: int = 0
    document_error: int = 0
    created_at: DatetimeUTCStr
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class AreaRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: AreaCode
    title: str
    description: str = ""
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class NoteRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: NoteCode
    kind: str
    title: str
    description: str = ""
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class ResearchSourceQueryRow(BaseModel):
    """A search of an area; ``search_code`` — the run of content_search behind it."""

    model_config = ConfigDict(from_attributes=True)

    code: SourceQueryCode
    area_code: AreaCode
    search_code: SearchCode
    query: str
    deleted_at: DatetimeUTCStr | None = None


class ResearchDetail(BaseModel):
    """A research with its group, its body and its areas, searches and notes.

    The look of the group rides with the detail for the reason it rides with the list row: the
    page would otherwise fetch the group for one badge.
    """

    model_config = ConfigDict(from_attributes=True)

    code: ResearchCode
    title: str
    description: str = ""
    group_code: GroupCode | None = None
    group_name: str = ""
    group_icon: str = ""
    group_color: str = ""
    body: str = ""
    areas: list[AreaRow] = []
    queries: list[ResearchSourceQueryRow] = []
    notes: list[NoteRow] = []
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class AreaDetail(BaseModel):
    """An area whole — the brief and the body — and the way up, to its research."""

    model_config = ConfigDict(from_attributes=True)

    code: AreaCode
    title: str
    description: str = ""
    objective: str = ""
    scope: str = ""
    expectations: str = ""
    body: str = ""
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None
    research_code: ResearchCode
    research_title: str = ""


class NoteDetail(BaseModel):
    """A note whole and the way up, to its research."""

    model_config = ConfigDict(from_attributes=True)

    code: NoteCode
    kind: str
    title: str
    description: str = ""
    body: str = ""
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None
    research_code: ResearchCode
    research_title: str = ""


class ResearchSourceDocumentRow(BaseModel):
    """A source without its material: the state, the review and the page's url and title.

    ``page_code`` is the page of content_search behind it; ``error`` — the code content_search gave
    the page's last fetch attempt, ``None`` when it did not fail: why an ``error`` source has no
    material.
    """

    model_config = ConfigDict(from_attributes=True)

    code: SourceDocumentCode
    page_code: PageCode
    status: str
    error: str | None = None
    url: str | None = None
    title: str | None = None
    summary: str = ""
    note: str = ""
    relevance: int | None = None
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None


class SourceQueryDetail(ResearchSourceQueryRow):
    """A search with its sources and the way up: the area and the research.

    ``area_code`` rides on the row already; the detail adds the title the area is named by.
    """

    research_code: ResearchCode
    research_title: str = ""
    area_title: str = ""
    documents: list[ResearchSourceDocumentRow] = []


class ResearchSourceDocumentDetail(BaseModel):
    """A source with the page's material (``body``; ``None`` — not fetched) and the whole way up:
    a source lies deepest, and there are two places to go up to from it."""

    model_config = ConfigDict(from_attributes=True)

    code: SourceDocumentCode
    page_code: PageCode
    status: str
    error: str | None = None
    url: str | None = None
    title: str | None = None
    summary: str = ""
    note: str = ""
    relevance: int | None = None
    body: str | None = None
    updated_at: DatetimeUTCStr
    deleted_at: DatetimeUTCStr | None = None
    research_code: ResearchCode
    research_title: str = ""
    area_code: AreaCode
    area_title: str = ""


class UnfetchedPageRow(BaseModel):
    """A page without material: what it is, why it did not come and how many sources wait for it.

    ``code`` is one of those sources: a refetch is asked by a source, a page is what is fetched,
    and it lifts ``error`` from all its sources at once. ``error`` is the code content_search gave
    the page's last fetch attempt; ``None`` — no attempt has failed.
    """

    code: SourceDocumentCode
    url: str | None = None
    title: str | None = None
    error: str | None = None
    sources: int


class UnfetchedPlan(BaseModel):
    """What a level has to fetch again and in what pieces to ask for it.

    ``chunk_size`` is content_search's — one wave of its batches: cutting the work into pieces is
    the caller's business, the size of a piece is known to whoever fetches.
    """

    pages: list[UnfetchedPageRow] = []
    sources_total: int = 0
    chunk_size: int = 1


class DeepSearchResult(BaseModel):
    """The codes of the entities whose **body** holds the query.

    Codes only: the page holds the rows already and needs to know which of them to light up.
    """

    areas: list[AreaCode] = []
    notes: list[NoteCode] = []
    sources: list[SourceDocumentCode] = []


def group_fields(group: ResearchGroup | None) -> dict:
    """The group's identity for a research's forms; no group — ``None`` and an empty name."""
    return dict(
        group_code=group.code if group else None,
        group_name=group.title if group else "",
    )


def group_style_fields(group: ResearchGroup | None) -> dict:
    """How to draw the group — its icon and colour; only the interface needs them."""
    return dict(
        group_icon=group.icon if group else "",
        group_color=group.color if group else "",
    )


def _source_fields(
    doc: ResearchSourceDocument, page: ContentSearchPage | None, error: str | None
) -> dict:
    """A source's own fields plus what it is — the url and the title of its page — and why that
    page did not come."""
    return dict(
        code=doc.code,
        page_code=doc.page_code,
        status=doc.status,
        error=error,
        url=page.url if page else None,
        title=page.title if page else None,
        summary=doc.summary,
        note=doc.note,
        relevance=doc.relevance,
        updated_at=doc.updated_at,
        deleted_at=doc.deleted_at,
    )


def source_document_row(
    doc: ResearchSourceDocument, page: ContentSearchPage | None, *, error: str | None
) -> ResearchSourceDocumentRow:
    """A row of a source; the error of its page's last attempt comes resolved from outside."""
    return ResearchSourceDocumentRow(**_source_fields(doc, page, error))


def source_document_detail(
    doc: ResearchSourceDocument,
    page: ContentSearchPage | None,
    *,
    error: str | None,
    body: str | None,
    research_title: str = "",
    area_title: str = "",
) -> ResearchSourceDocumentDetail:
    """The detail of a source; the material, the error and the titles of the parents come resolved
    from outside — a DTO is built without a session."""
    return ResearchSourceDocumentDetail(
        **_source_fields(doc, page, error),
        body=body,
        research_code=doc.research_code,
        research_title=research_title,
        area_code=doc.area_code,
        area_title=area_title,
    )


def unfetched_page_row(
    doc: ResearchSourceDocument,
    page: ContentSearchPage | None,
    *,
    sources: int,
    error: str | None,
) -> UnfetchedPageRow:
    """A line of a refetch plan: the page as its source sees it, with the reason it did not come."""
    return UnfetchedPageRow(
        code=doc.code,
        url=page.url if page else None,
        title=page.title if page else None,
        error=error,
        sources=sources,
    )


__all__ = [
    "AreaCode",
    "AreaDetail",
    "AreaRow",
    "DeepSearchResult",
    "GroupCode",
    "GroupListRow",
    "GroupRow",
    "GroupSearchResult",
    "NoteCode",
    "NoteDetail",
    "NoteRow",
    "PageCode",
    "ResearchCode",
    "ResearchDetail",
    "ResearchListRow",
    "ResearchRow",
    "ResearchSourceDocumentDetail",
    "ResearchSourceDocumentRow",
    "ResearchSourceQueryRow",
    "SearchCode",
    "SourceDocumentCode",
    "SourceQueryCode",
    "SourceQueryDetail",
    "UnfetchedPageRow",
    "UnfetchedPlan",
    "group_fields",
    "group_style_fields",
    "source_document_detail",
    "source_document_row",
    "unfetched_page_row",
]
