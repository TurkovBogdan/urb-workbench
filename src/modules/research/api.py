"""HTTP API of the ``research`` module (mounted at ``/internal/research`` — see ``module.py``).

The content of a research — areas, searches, sources, notes, bodies, briefs, reviews — is written
by the agent through its MCP server, not by these endpoints. The person gets reading, the layout
by groups, renaming, describing, deleting, and fetching the material again:

- **Groups** are wholly the person's: a group is a layout, not a result of the agent's work, so it
  has the full set of write endpoints, plus the narrow ``PUT /researches/{code}/group`` that moves
  a research without opening the research itself for editing.
- **Renaming and describing** (``PUT …/title``, ``PUT …/description`` on a research, an area, a
  note) are narrow on purpose — one field each: the title and the description are how the person
  finds an artifact in a list, and they need not keep the agent's wording.
- **Two deletions — two endpoints, on purpose.** ``DELETE /{entity}/{code}`` puts a mark: the
  content stays, the lists hide it, ``POST …/restore`` brings it back with what left with it;
  ``DELETE …/purge`` removes the rows. A deleted entity is still read by its detail endpoint, with
  ``deleted_at``, and a deleted parent lists its children whole; editing it — a refetch of its
  material included — is 409 until it is restored, and restoring a child under a deleted parent is
  409 naming the parent. A source is never deleted on its own — it goes with its search, area or
  research.
- **Fetching the material again**: by level (``POST …/documents/refetch`` on a research or an
  area) the sources without material (``error``, or a page without a text) are repaired — a page
  content_search holds the text of by now is taken as it is, not downloaded; by a single code the
  source itself in any state, its verdict dropped, and a source with material is downloaded anew.
  **By pieces** (``GET …/documents/unfetched`` and ``POST
  /documents/refetch``) is the same repair ordered from the interface: the plan first, then pieces
  of ``chunk_size`` codes sent one at a time — hundreds of pages fit neither the zone's waiting
  limit nor the person's idea of what is going on.

**A code is accepted in both forms** — ``AREA@<hash>`` and the bare hash, in any case. A foreign
prefix is a mixed-up argument and answers 400, not a 404. Refusals carry ``research.<entity>.
<reason>`` codes (``errors.py``), the text is the English fallback.
"""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Annotated, TypeVar

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field, StringConstraints

from src.core.api import ApiError, Paged
from src.modules.content_search.constants import REFETCH_CHUNK_MAX
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.services.searcher import FetchRouteUnavailable, Searcher
from src.modules.research.codes import bare_code, tagged
from src.modules.research.constants import (
    AREA_CODE_PREFIX,
    AREA_DESCRIPTION_MAX,
    AREA_TITLE_MAX,
    DOC_ERROR,
    DOC_FILTERED,
    DOC_KEPT,
    DOC_STATUSES,
    GROUP_CODE_PREFIX,
    GROUP_COLOR_MAX,
    GROUP_DESCRIPTION_MAX,
    GROUP_ICON_MAX,
    GROUP_RESEARCHES_ACTIONS,
    GROUP_RESEARCHES_DETACH,
    GROUP_SORT_MAX,
    GROUP_SORT_MIN,
    GROUP_TITLE_MAX,
    NOTE_CODE_PREFIX,
    NOTE_DESCRIPTION_MAX,
    NOTE_TITLE_MAX,
    RESEARCH_CODE_PREFIX,
    RESEARCH_DESCRIPTION_MAX,
    RESEARCH_TITLE_MAX,
    SOURCE_DOCUMENT_CODE_PREFIX,
    SOURCE_QUERY_CODE_PREFIX,
)
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.crud.source_document import SourceDocumentWithPage
from src.modules.research.dto import (
    AreaDetail,
    AreaRow,
    DeepSearchResult,
    GroupListRow,
    GroupRow,
    GroupSearchResult,
    NoteDetail,
    NoteRow,
    ResearchDetail,
    ResearchListRow,
    ResearchRow,
    ResearchSourceDocumentDetail,
    ResearchSourceDocumentRow,
    ResearchSourceQueryRow,
    SourceQueryDetail,
    UnfetchedPlan,
    group_fields,
    group_style_fields,
    source_document_detail,
    source_document_row,
    unfetched_page_row,
)
from src.modules.research.errors import (
    AREA_DELETED,
    AREA_NOT_DELETED,
    AREA_NOT_FOUND,
    GROUP_DELETED,
    GROUP_NOT_DELETED,
    GROUP_NOT_FOUND,
    NOTE_DELETED,
    NOTE_NOT_DELETED,
    NOTE_NOT_FOUND,
    QUERY_DELETED,
    QUERY_NOT_DELETED,
    QUERY_NOT_FOUND,
    RESEARCH_DELETED,
    RESEARCH_NOT_DELETED,
    RESEARCH_NOT_FOUND,
    ROUTE_NOT_READY,
    SOURCE_NOT_FOUND,
    SOURCE_STATUS_UNKNOWN,
    ResearchRuleError,
)
from src.modules.research.models import ResearchArea, ResearchNote, ResearchSourceQuery
from src.modules.research.services.refetch import plan_unfetched, refetch_sources
from src.modules.research.services.search import search_bodies, search_groups, search_researches

router = APIRouter()

# A row of the list is a title, a description and a few counters, so a page is counted in
# hundreds: the whole registry usually fits in one.
_MAX_PAGE_SIZE = 1000
_DEFAULT_PAGE_SIZE = 200


class GroupBody(BaseModel):
    """Creating or editing a group — the whole card.

    An empty icon is «not chosen» and the interface draws a fallback; an empty colour is «not
    chosen» and it paints the accent. The names are not checked against the palettes: only the
    interface can draw them, and it survives a name it does not know.
    """

    title: str = Field(min_length=1, max_length=GROUP_TITLE_MAX)
    description: str = Field(default="", max_length=GROUP_DESCRIPTION_MAX)
    icon: str = Field(default="", max_length=GROUP_ICON_MAX)
    color: str = Field(default="", max_length=GROUP_COLOR_MAX)
    sort: int | None = Field(default=None, ge=GROUP_SORT_MIN, le=GROUP_SORT_MAX)


class ResearchGroupBody(BaseModel):
    """``PUT /researches/{code}/group``: a group's code, or ``None`` — out of its group."""

    group_code: str | None = None


# The strictest ceiling of the three renamed entities: one body serves the three endpoints and must
# not let through a title longer than the narrowest column takes.
_TITLE_MAX = min(RESEARCH_TITLE_MAX, AREA_TITLE_MAX, NOTE_TITLE_MAX)


class TitleBody(BaseModel):
    """A rename. The surrounding spaces go BEFORE the length is checked, so a title of spaces is
    refused on par with an empty one: an artifact without a name cannot be told apart in a list,
    and «erase the title» is no scenario."""

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=_TITLE_MAX)]


class ResearchDescriptionBody(BaseModel):
    """A research's description. An empty one is allowed and means «erase»: unlike the title, a
    description is optional."""

    description: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=RESEARCH_DESCRIPTION_MAX)
    ]


class AreaDescriptionBody(BaseModel):
    """The same for an area. A body of its own rather than one shared with the research: the ceiling
    of each entity is its own constant, and a shared body would silently survive them parting,
    promising one of them a length its column does not take."""

    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=AREA_DESCRIPTION_MAX)]


class NoteDescriptionBody(BaseModel):
    """The same for a note — with its own ceiling, for the same reason."""

    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=NOTE_DESCRIPTION_MAX)]


class RefetchChunkBody(BaseModel):
    """``POST /documents/refetch``: the source codes of one piece of work.

    The ceiling is the one the plan measures a piece by (``UnfetchedPlan.chunk_size``): the endpoint
    blocks, and a longer list means the work is cut not by the plan but anyhow.
    """

    codes: list[str] = Field(min_length=1, max_length=REFETCH_CHUNK_MAX)


@dataclass(frozen=True)
class _Kind:
    """How the API names an entity in its refusals."""

    noun: str
    prefix: str
    not_found: str
    deleted: str
    not_deleted: str


_GROUP = _Kind("Group", GROUP_CODE_PREFIX, GROUP_NOT_FOUND, GROUP_DELETED, GROUP_NOT_DELETED)
_RESEARCH = _Kind(
    "Research", RESEARCH_CODE_PREFIX, RESEARCH_NOT_FOUND, RESEARCH_DELETED, RESEARCH_NOT_DELETED
)
_AREA = _Kind("Area", AREA_CODE_PREFIX, AREA_NOT_FOUND, AREA_DELETED, AREA_NOT_DELETED)
_NOTE = _Kind("Note", NOTE_CODE_PREFIX, NOTE_NOT_FOUND, NOTE_DELETED, NOTE_NOT_DELETED)
_QUERY = _Kind("Search", SOURCE_QUERY_CODE_PREFIX, QUERY_NOT_FOUND, QUERY_DELETED, QUERY_NOT_DELETED)

# A rule refusal of the CRUD becomes a status by its reason; any other reason is a bad request.
_STATUS_OF_REASON = {
    "not_found": ApiError.not_found,
    "deleted": ApiError.conflict,
    "not_deleted": ApiError.conflict,
}


def _refusal(error: ResearchRuleError) -> ApiError:
    build = _STATUS_OF_REASON.get(error.code.rsplit(".", 1)[-1], ApiError.bad_request)
    return build(str(error), code=error.code, params=error.params or None)


Written = TypeVar("Written")


async def _written(write: Awaitable[Written]) -> Written:
    """A write of a text field, its rule refusal turned into a status: the body has checked the
    length already, a control character is the CRUD's to find."""
    try:
        return await write
    except ResearchRuleError as error:
        raise _refusal(error) from error


def _code(value: str | None, prefix: str) -> str:
    """The bare code of a ``prefix`` entity; a foreign prefix — 400, not 404."""
    try:
        return bare_code(value, prefix) or ""
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error


def _params(kind: _Kind, code: str) -> dict[str, str]:
    return {"code": tagged(kind.prefix, code)}


def _missing(kind: _Kind, code: str) -> ApiError:
    return ApiError.not_found(f"{kind.noun} not found", code=kind.not_found, params=_params(kind, code))


def _found(row, kind: _Kind, code: str):
    """A row in any state — the trash included — or 404."""
    if row is None:
        raise _missing(kind, code)
    return row


def _editable(row, kind: _Kind):
    """A row that may be edited: one in the trash is 409 — it exists and the person sees it, the
    edit just does not apply until it is restored."""
    if row.deleted_at is not None:
        raise ApiError.conflict(
            f"{kind.noun} is deleted — restore it first", code=kind.deleted, params=_params(kind, row.code)
        )
    return row


def _restorable(row, kind: _Kind):
    """A row that may be restored: a live one is 409 — a silent «ok» would hide that the button
    was pressed on the wrong row."""
    if row.deleted_at is None:
        raise ApiError.conflict(
            f"{kind.noun} is not deleted — nothing to restore",
            code=kind.not_deleted,
            params=_params(kind, row.code),
        )
    return row


def _in_trash(row) -> bool:
    """A parent in the trash lists its children whole: they left with it or before it."""
    return row is not None and row.deleted_at is not None


def _offset(page: int, page_size: int) -> int:
    return (page - 1) * page_size


def _validated_status(status: str | None) -> str | None:
    if status is not None and status not in DOC_STATUSES:
        raise ApiError.bad_request(
            f"Unknown source status {status!r} — expected one of: {', '.join(DOC_STATUSES)}",
            code=SOURCE_STATUS_UNKNOWN,
            params={"status": status},
        )
    return status


async def _research_title(code: str) -> str:
    research = await research_crud.research_get(code, include_deleted=True)
    return research.title if research else ""


async def _area_title(code: str) -> str:
    area = await area_crud.area_get(code, include_deleted=True)
    return area.title if area else ""


async def _last_errors(page_codes: list[str]) -> dict[str, str | None]:
    """``page code → the error of its last fetch attempt`` — why a page has no material; a page
    without attempts is absent. One read for the whole list."""
    last = await page_crud.last_fetches(page_codes)
    return {page_code: attempt.error for page_code, attempt in last.items()}


async def _source_rows(documents: list[SourceDocumentWithPage]) -> list[ResearchSourceDocumentRow]:
    errors = await _last_errors([doc.page_code for doc, _ in documents])
    return [source_document_row(doc, page, error=errors.get(doc.page_code)) for doc, page in documents]


# ── groups ────────────────────────────────────────────────────────────────────


@router.get("/groups")
async def list_groups(
    sort_by: str = Query(
        group_crud.GROUP_SORT_BY_DEFAULT,
        description=f"Sort key: {', '.join(group_crud.GROUP_SORT_BY_COLUMNS)}",
    ),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    include_deleted: bool = Query(False, description="Include deleted groups too"),
) -> list[GroupListRow]:
    """The groups in the order of the list, with the counter and the date of work of each card."""
    rows = await group_crud.group_list(sort_by=sort_by, sort_dir=sort_dir, include_deleted=include_deleted)
    codes = [row.code for row in rows]
    counts = await research_crud.research_count_by_group_codes(codes)
    worked_at = await research_crud.research_updated_at_by_group_codes(codes)
    return [
        GroupListRow(
            **GroupRow.model_validate(row).model_dump(),
            research_count=counts.get(row.code, 0),
            research_updated_at=worked_at.get(row.code),
        )
        for row in rows
    ]


@router.get("/groups/search")
async def search_groups_by_text(
    q: str = Query(""),
    in_researches: bool = Query(
        True, description="Search the researches of a group too; false — the groups' own text only"
    ),
) -> GroupSearchResult:
    """Which groups to keep on the registry page: the query in the group or in any text of its
    researches (their areas, briefs and notes included; the sources' material is not searched).
    An empty query narrows nothing.

    Declared BEFORE ``/groups/{group_code}``: routes match in the order of declaration, and below
    it ``search`` would be taken for a group's code.
    """
    matches = await search_groups(q, in_researches=in_researches)
    return GroupSearchResult(codes=matches.codes, ungrouped=matches.ungrouped)


@router.post("/groups", status_code=201)
async def create_group(payload: GroupBody) -> GroupRow:
    row = await _written(
        group_crud.group_create(
            title=payload.title,
            description=payload.description,
            icon=payload.icon,
            color=payload.color,
            sort=payload.sort,
        )
    )
    return GroupRow.model_validate(row)


@router.get("/groups/{group_code}")
async def get_group(group_code: str) -> GroupRow:
    """One group — a deleted one included: its state shows in ``deleted_at``."""
    bare = _code(group_code, GROUP_CODE_PREFIX)
    return GroupRow.model_validate(_found(await group_crud.group_get(bare, include_deleted=True), _GROUP, bare))


@router.put("/groups/{group_code}")
async def update_group(group_code: str, payload: GroupBody) -> GroupRow:
    """The whole card is replaced; a ``sort`` left out stays as it was."""
    bare = _code(group_code, GROUP_CODE_PREFIX)
    _editable(_found(await group_crud.group_get(bare, include_deleted=True), _GROUP, bare), _GROUP)
    row = await _written(
        group_crud.group_update(
            bare,
            title=payload.title,
            description=payload.description,
            icon=payload.icon,
            color=payload.color,
            sort=payload.sort,
        )
    )
    return GroupRow.model_validate(_found(row, _GROUP, bare))


@router.delete("/groups/{group_code}", status_code=204)
async def delete_group(
    group_code: str,
    researches: str = Query(
        GROUP_RESEARCHES_DETACH,
        pattern=f"^({'|'.join(GROUP_RESEARCHES_ACTIONS)})$",
        description="What becomes of the group's researches: detach / move / delete",
    ),
    move_to: str | None = Query(None, description="The group to move them to, with researches=move"),
) -> Response:
    """Soft delete, together with the fate of the group's researches — one transaction. By default
    they outlive the group, ungrouped; ``restore`` later brings back the group alone."""
    bare = _code(group_code, GROUP_CODE_PREFIX)
    try:
        deleted = await group_crud.group_delete(
            bare, researches=researches, move_to=_code(move_to, GROUP_CODE_PREFIX) or None
        )
    except ResearchRuleError as error:
        raise _refusal(error) from error
    if not deleted:
        raise _missing(_GROUP, bare)
    return Response(status_code=204)


@router.post("/groups/{group_code}/restore")
async def restore_group(group_code: str) -> GroupRow:
    """Clear the deletion mark: the group comes back alone, its researches went their way."""
    bare = _code(group_code, GROUP_CODE_PREFIX)
    _restorable(_found(await group_crud.group_get(bare, include_deleted=True), _GROUP, bare), _GROUP)
    await group_crud.group_restore(bare)
    return GroupRow.model_validate(_found(await group_crud.group_get(bare, include_deleted=True), _GROUP, bare))


@router.delete("/groups/{group_code}/purge", status_code=204)
async def purge_group(group_code: str) -> Response:
    """Remove the group for good. Its researches outlive it: the foreign key ungroups them."""
    bare = _code(group_code, GROUP_CODE_PREFIX)
    if not await group_crud.group_delete(bare, hard=True):
        raise _missing(_GROUP, bare)
    return Response(status_code=204)


# ── researches ────────────────────────────────────────────────────────────────


@router.get("/researches")
async def list_researches(
    query: str | None = Query(
        None,
        description=(
            "Search the text of a research. The title and the description are always searched, "
            "the other layers by in_body / in_areas_and_notes / in_sources."
        ),
    ),
    in_body: bool = Query(True, description="Search the research's own body too"),
    in_areas_and_notes: bool = Query(
        True, description="Search its areas (the brief included) and notes too"
    ),
    in_sources: bool = Query(
        False, description="Search the material of its sources too — the costliest layer, so off by default"
    ),
    group_code: str | None = Query(None, description="A group's code; an empty string — the ungrouped only"),
    sort_by: str = Query(
        research_crud.RESEARCH_SORT_DEFAULT,
        description=f"Sort key: {', '.join(research_crud.RESEARCH_SORT_COLUMNS)}",
    ),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(_DEFAULT_PAGE_SIZE, ge=1, le=_MAX_PAGE_SIZE),
    include_deleted: bool = Query(False, description="Include deleted researches too"),
) -> Paged[ResearchListRow]:
    if group_code is not None:
        group_code = _code(group_code, GROUP_CODE_PREFIX)
        if group_code:
            _found(await group_crud.group_get(group_code, include_deleted=True), _GROUP, group_code)
    # The search goes over the text, not over a column, so it runs before SQL and arrives as a
    # list of codes; the group, the sort and the page are laid over it by the query.
    codes = (
        await search_researches(
            query,
            in_body=in_body,
            in_areas_and_notes=in_areas_and_notes,
            in_sources=in_sources,
            include_deleted=include_deleted,
        )
        if query and query.strip()
        else None
    )
    rows = await research_crud.research_list_paged(
        codes=codes,
        sort_by=sort_by,
        sort_dir=sort_dir,
        offset=_offset(page, page_size),
        limit=page_size,
        group_code=group_code,
        include_deleted=include_deleted,
    )
    total = await research_crud.research_count(
        codes=codes, group_code=group_code, include_deleted=include_deleted
    )
    shown = [research.code for research, _ in rows]
    area_counts = await area_crud.area_count_by_research_codes(shown)
    query_counts = await source_query_crud.source_query_count_by_research_codes(shown)
    doc_counts = await source_document_crud.source_document_status_counts_by_research_codes(shown)
    items = [
        ResearchListRow(
            **ResearchRow.model_validate(research).model_dump(),
            **group_fields(group),
            **group_style_fields(group),
            area_count=area_counts.get(research.code, 0),
            query_count=query_counts.get(research.code, 0),
            # The total of sources is the sum over the states: the breakdown is counted already.
            document_count=sum(doc_counts.get(research.code, {}).values()),
            document_kept=doc_counts.get(research.code, {}).get(DOC_KEPT, 0),
            document_filtered=doc_counts.get(research.code, {}).get(DOC_FILTERED, 0),
            document_error=doc_counts.get(research.code, {}).get(DOC_ERROR, 0),
            created_at=research.created_at,
        )
        for research, group in rows
    ]
    return Paged(items=items, total=total, page=page, page_size=page_size)


async def _research_detail(bare: str) -> ResearchDetail:
    research, group = _found(
        await research_crud.research_get_with_group(bare, include_deleted=True), _RESEARCH, bare
    )
    whole = _in_trash(research)
    areas = await area_crud.area_list_by_research(bare, include_deleted=whole)
    queries = await source_query_crud.source_query_list_by_research(bare, include_deleted=whole)
    notes = await note_crud.note_list_by_research(bare, include_deleted=whole)
    return ResearchDetail(
        **ResearchRow.model_validate(research).model_dump(),
        **group_fields(group),
        **group_style_fields(group),
        body=research.body,
        areas=[AreaRow.model_validate(area) for area in areas],
        queries=[ResearchSourceQueryRow.model_validate(search) for search in queries],
        notes=[NoteRow.model_validate(note) for note in notes],
    )


async def _editable_research(research_code: str) -> str:
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    _editable(_found(await research_crud.research_get(bare, include_deleted=True), _RESEARCH, bare), _RESEARCH)
    return bare


@router.get("/researches/{research_code}")
async def get_research(research_code: str) -> ResearchDetail:
    """A research with its group, body, areas, searches and notes — a deleted one included."""
    return await _research_detail(_code(research_code, RESEARCH_CODE_PREFIX))


@router.get("/researches/{research_code}/search")
async def search_research(research_code: str, q: str = Query("")) -> DeepSearchResult:
    """The deep search: where the query stands **in the bodies** of the areas and notes and in the
    material of the sources.

    It completes the page's instant search rather than replacing it: that one searches the scan
    layer it holds, the bodies never reach the page. The answer is codes only.
    """
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    research = _found(await research_crud.research_get(bare, include_deleted=True), _RESEARCH, bare)
    matches = await search_bodies(bare, q, include_deleted=_in_trash(research))
    return DeepSearchResult(areas=matches.areas, notes=matches.notes, sources=matches.sources)


@router.put("/researches/{research_code}/title")
async def rename_research(research_code: str, payload: TitleBody) -> ResearchDetail:
    bare = await _editable_research(research_code)
    _found(await _written(research_crud.research_update(bare, title=payload.title)), _RESEARCH, bare)
    return await _research_detail(bare)


@router.put("/researches/{research_code}/description")
async def edit_research_description(
    research_code: str, payload: ResearchDescriptionBody
) -> ResearchDetail:
    bare = await _editable_research(research_code)
    row = await _written(research_crud.research_update(bare, description=payload.description))
    _found(row, _RESEARCH, bare)
    return await _research_detail(bare)


@router.put("/researches/{research_code}/group")
async def set_research_group(research_code: str, payload: ResearchGroupBody) -> ResearchDetail:
    """Put a research into a live group or take it out (``group_code: null``). It changes the
    filing only — the content of the research is still the agent's to write."""
    bare = await _editable_research(research_code)
    try:
        row = await research_crud.research_update(
            bare, group_code=_code(payload.group_code, GROUP_CODE_PREFIX)
        )
    except ResearchRuleError as error:
        raise _refusal(error) from error
    _found(row, _RESEARCH, bare)
    return await _research_detail(bare)


@router.delete("/researches/{research_code}", status_code=204)
async def delete_research(research_code: str) -> Response:
    """To the trash with everything under it: areas, searches, sources, notes."""
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    if not await research_crud.research_delete(bare):
        raise _missing(_RESEARCH, bare)
    return Response(status_code=204)


@router.post("/researches/{research_code}/restore")
async def restore_research(research_code: str) -> ResearchDetail:
    """Bring back the research and what left with it; what was deleted before it stays."""
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    _restorable(_found(await research_crud.research_get(bare, include_deleted=True), _RESEARCH, bare), _RESEARCH)
    await research_crud.research_restore(bare)
    return await _research_detail(bare)


@router.delete("/researches/{research_code}/purge", status_code=204)
async def purge_research(research_code: str) -> Response:
    """Remove the research for good with everything under it. The pages of content_search stay —
    a source refers to a page, it does not own it."""
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    if not await research_crud.research_delete(bare, hard=True):
        raise _missing(_RESEARCH, bare)
    return Response(status_code=204)


# ── areas ─────────────────────────────────────────────────────────────────────


async def _area_detail(area: ResearchArea) -> AreaDetail:
    return AreaDetail(
        **AreaRow.model_validate(area).model_dump(),
        objective=area.objective,
        scope=area.scope,
        expectations=area.expectations,
        body=area.body,
        research_code=area.research_code,
        research_title=await _research_title(area.research_code),
    )


async def _editable_area(area_code: str) -> str:
    bare = _code(area_code, AREA_CODE_PREFIX)
    _editable(_found(await area_crud.area_get(bare, include_deleted=True), _AREA, bare), _AREA)
    return bare


@router.get("/areas/{area_code}")
async def get_area(area_code: str) -> AreaDetail:
    bare = _code(area_code, AREA_CODE_PREFIX)
    return await _area_detail(_found(await area_crud.area_get(bare, include_deleted=True), _AREA, bare))


@router.put("/areas/{area_code}/title")
async def rename_area(area_code: str, payload: TitleBody) -> AreaDetail:
    bare = await _editable_area(area_code)
    row = await _written(area_crud.area_update(bare, title=payload.title))
    return await _area_detail(_found(row, _AREA, bare))


@router.put("/areas/{area_code}/description")
async def edit_area_description(area_code: str, payload: AreaDescriptionBody) -> AreaDetail:
    bare = await _editable_area(area_code)
    row = await _written(area_crud.area_update(bare, description=payload.description))
    return await _area_detail(_found(row, _AREA, bare))


@router.delete("/areas/{area_code}", status_code=204)
async def delete_area(area_code: str) -> Response:
    """To the trash with its searches and sources; the research and its notes stay."""
    bare = _code(area_code, AREA_CODE_PREFIX)
    if not await area_crud.area_delete(bare):
        raise _missing(_AREA, bare)
    return Response(status_code=204)


@router.post("/areas/{area_code}/restore")
async def restore_area(area_code: str) -> AreaDetail:
    """Bring back the area and what left with it; under a deleted research — 409 naming it."""
    bare = _code(area_code, AREA_CODE_PREFIX)
    _restorable(_found(await area_crud.area_get(bare, include_deleted=True), _AREA, bare), _AREA)
    try:
        await area_crud.area_restore(bare)
    except ResearchRuleError as error:
        raise _refusal(error) from error
    return await _area_detail(_found(await area_crud.area_get(bare, include_deleted=True), _AREA, bare))


@router.delete("/areas/{area_code}/purge", status_code=204)
async def purge_area(area_code: str) -> Response:
    bare = _code(area_code, AREA_CODE_PREFIX)
    if not await area_crud.area_delete(bare, hard=True):
        raise _missing(_AREA, bare)
    return Response(status_code=204)


@router.get("/areas/{area_code}/queries")
async def list_area_queries(area_code: str) -> list[ResearchSourceQueryRow]:
    """The searches of an area; a missing area has none."""
    bare = _code(area_code, AREA_CODE_PREFIX)
    area = await area_crud.area_get(bare, include_deleted=True)
    rows = await source_query_crud.source_query_list_by_area(bare, include_deleted=_in_trash(area))
    return [ResearchSourceQueryRow.model_validate(row) for row in rows]


@router.get("/areas/{area_code}/documents")
async def list_area_documents(area_code: str, status: str | None = None) -> list[ResearchSourceDocumentRow]:
    bare = _code(area_code, AREA_CODE_PREFIX)
    status = _validated_status(status)
    area = await area_crud.area_get(bare, include_deleted=True)
    rows = await source_document_crud.source_document_list_by_area(
        bare, status=status, include_deleted=_in_trash(area)
    )
    return await _source_rows(rows)


@router.get("/researches/{research_code}/documents")
async def list_research_documents(
    research_code: str, status: str | None = None
) -> list[ResearchSourceDocumentRow]:
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    status = _validated_status(status)
    research = await research_crud.research_get(bare, include_deleted=True)
    rows = await source_document_crud.source_document_list_by_research(
        bare, status=status, include_deleted=_in_trash(research)
    )
    return await _source_rows(rows)


# ── fetching the material again ───────────────────────────────────────────────


async def _refetched_rows(
    documents: list[SourceDocumentWithPage], *, refresh: bool = False
) -> list[ResearchSourceDocumentRow]:
    """Fetch the material of the sources again; no ready route is a refusal before the network,
    not an empty run."""
    try:
        rows = await refetch_sources(documents, refresh=refresh)
    except FetchRouteUnavailable as error:
        raise ApiError.bad_request("No fetch route of content_search is ready", code=ROUTE_NOT_READY) from error
    return await _source_rows(rows)


async def _unfetched_plan(documents: list[SourceDocumentWithPage]) -> UnfetchedPlan:
    """The plan of a refetch; why a page did not come is the error of its last fetch attempt."""
    pages = plan_unfetched(documents)
    errors = await _last_errors([entry.document.page_code for entry in pages])
    return UnfetchedPlan(
        pages=[
            unfetched_page_row(
                entry.document,
                entry.page,
                sources=entry.sources,
                error=errors.get(entry.document.page_code),
            )
            for entry in pages
        ],
        sources_total=len(documents),
        chunk_size=Searcher.refetch_chunk_size(),
    )


async def _refuse_in_the_trash(
    *, research_code: str, area_code: str | None = None, query_code: str | None = None
) -> None:
    """A refetch rewrites the state of sources, so under the trash it is refused like any edit:
    409 naming the highest deleted row of the chain — the one a restore can bring back now."""
    chain = [(await research_crud.research_get(research_code, include_deleted=True), _RESEARCH)]
    if area_code is not None:
        chain.append((await area_crud.area_get(area_code, include_deleted=True), _AREA))
    if query_code is not None:
        chain.append((await source_query_crud.source_query_get(query_code, include_deleted=True), _QUERY))
    for row, kind in chain:
        if row is not None:
            _editable(row, kind)


@router.get("/researches/{research_code}/documents/unfetched")
async def list_research_unfetched(research_code: str) -> UnfetchedPlan:
    """The plan of a refetch for a research: its sources without material, folded to pages."""
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    research = await research_crud.research_get(bare, include_deleted=True)
    broken = await source_document_crud.source_document_list_by_research(
        bare, without_material=True, include_deleted=_in_trash(research)
    )
    return await _unfetched_plan(broken)


@router.get("/areas/{area_code}/documents/unfetched")
async def list_area_unfetched(area_code: str) -> UnfetchedPlan:
    """The plan of a refetch for an area."""
    bare = _code(area_code, AREA_CODE_PREFIX)
    area = await area_crud.area_get(bare, include_deleted=True)
    broken = await source_document_crud.source_document_list_by_area(
        bare, without_material=True, include_deleted=_in_trash(area)
    )
    return await _unfetched_plan(broken)


@router.post("/documents/refetch")
async def refetch_documents(payload: RefetchChunkBody) -> list[ResearchSourceDocumentRow]:
    """Fetch again the material of the sources named — one piece of a plan.

    A code that is gone — or has gone to the trash — is simply not in the answer: the piece was cut
    by a plan, and the plan may have gone stale between its answer and the click — the agent
    manages both to delete a search and to fetch the same pages itself.
    """
    codes = [_code(code, SOURCE_DOCUMENT_CODE_PREFIX) for code in payload.codes]
    return await _refetched_rows(await source_document_crud.source_document_list_by_codes(codes))


@router.post("/areas/{area_code}/documents/refetch")
async def refetch_area_documents(area_code: str) -> list[ResearchSourceDocumentRow]:
    """Fetch again the material of the area's sources that have none; a missing area has nothing
    to fetch."""
    bare = _code(area_code, AREA_CODE_PREFIX)
    area = await area_crud.area_get(bare, include_deleted=True)
    if area is not None:
        await _refuse_in_the_trash(research_code=area.research_code, area_code=bare)
    broken = await source_document_crud.source_document_list_by_area(bare, without_material=True)
    return await _refetched_rows(broken)


@router.post("/researches/{research_code}/documents/refetch")
async def refetch_research_documents(research_code: str) -> list[ResearchSourceDocumentRow]:
    """Fetch again the material of the research's sources that have none; a missing research has
    nothing to fetch."""
    bare = _code(research_code, RESEARCH_CODE_PREFIX)
    await _refuse_in_the_trash(research_code=bare)
    broken = await source_document_crud.source_document_list_by_research(bare, without_material=True)
    return await _refetched_rows(broken)


# ── searches and sources ──────────────────────────────────────────────────────


async def _query_detail(search: ResearchSourceQuery) -> SourceQueryDetail:
    documents = await source_document_crud.source_document_list_by_query(
        search.code, include_deleted=_in_trash(search)
    )
    return SourceQueryDetail(
        **ResearchSourceQueryRow.model_validate(search).model_dump(),
        research_code=search.research_code,
        research_title=await _research_title(search.research_code),
        area_title=await _area_title(search.area_code),
        documents=await _source_rows(documents),
    )


@router.get("/source-queries/{query_code}")
async def get_source_query(query_code: str) -> SourceQueryDetail:
    bare = _code(query_code, SOURCE_QUERY_CODE_PREFIX)
    return await _query_detail(
        _found(await source_query_crud.source_query_get(bare, include_deleted=True), _QUERY, bare)
    )


@router.delete("/source-queries/{query_code}", status_code=204)
async def delete_source_query(query_code: str) -> Response:
    """To the trash with its sources. The pages stay — they are content_search's, shared by every
    research (a source refers to a page, it does not own it)."""
    bare = _code(query_code, SOURCE_QUERY_CODE_PREFIX)
    if not await source_query_crud.source_query_delete(bare):
        raise _missing(_QUERY, bare)
    return Response(status_code=204)


@router.post("/source-queries/{query_code}/restore")
async def restore_source_query(query_code: str) -> SourceQueryDetail:
    """Bring back the search and its sources; under a deleted research or area — 409 naming it."""
    bare = _code(query_code, SOURCE_QUERY_CODE_PREFIX)
    _restorable(_found(await source_query_crud.source_query_get(bare, include_deleted=True), _QUERY, bare), _QUERY)
    try:
        await source_query_crud.source_query_restore(bare)
    except ResearchRuleError as error:
        raise _refusal(error) from error
    return await _query_detail(
        _found(await source_query_crud.source_query_get(bare, include_deleted=True), _QUERY, bare)
    )


@router.delete("/source-queries/{query_code}/purge", status_code=204)
async def purge_source_query(query_code: str) -> Response:
    bare = _code(query_code, SOURCE_QUERY_CODE_PREFIX)
    if not await source_query_crud.source_query_delete(bare, hard=True):
        raise _missing(_QUERY, bare)
    return Response(status_code=204)


async def _source(document_code: str) -> SourceDocumentWithPage:
    bare = _code(document_code, SOURCE_DOCUMENT_CODE_PREFIX)
    found = await source_document_crud.source_document_get(bare, include_deleted=True)
    if found is None:
        raise ApiError.not_found(
            "Source not found",
            code=SOURCE_NOT_FOUND,
            params={"code": tagged(SOURCE_DOCUMENT_CODE_PREFIX, bare)},
        )
    return found


@router.get("/source-documents/{document_code}")
async def get_source_document(document_code: str) -> ResearchSourceDocumentDetail:
    """A source with the material of its page and the way up — a deleted one included."""
    doc, page = await _source(document_code)
    errors = await _last_errors([doc.page_code])
    return source_document_detail(
        doc,
        page,
        error=errors.get(doc.page_code),
        body=await page_crud.page_body(doc.page_code),
        research_title=await _research_title(doc.research_code),
        area_title=await _area_title(doc.area_code),
    )


@router.post("/source-documents/{document_code}/refetch")
async def refetch_source_document(document_code: str) -> ResearchSourceDocumentRow:
    """Fetch again the material of one source — in any state, a reviewed one included.

    A source with material is downloaded anew: the person asked for this page again. One without
    it is repaired like any other — the text content_search holds by now is taken as it is. The
    verdict drops: it was passed on the old material (the relevance and the note stay). One page is
    shared between researches, so its neighbour sources stop being broken too. A source in the
    trash keeps its verdict: 409 names what holds it there.
    """
    found = await _source(document_code)
    doc, _ = found
    await _refuse_in_the_trash(research_code=doc.research_code, area_code=doc.area_code, query_code=doc.query_code)
    rows = await _refetched_rows([found], refresh=not source_document_crud.needs_material(*found))
    if not rows:
        raise ApiError.not_found(
            "Source not found",
            code=SOURCE_NOT_FOUND,
            params={"code": tagged(SOURCE_DOCUMENT_CODE_PREFIX, doc.code)},
        )
    return rows[0]


# ── notes ─────────────────────────────────────────────────────────────────────


async def _note_detail(note: ResearchNote) -> NoteDetail:
    return NoteDetail(
        **NoteRow.model_validate(note).model_dump(),
        body=note.body,
        research_code=note.research_code,
        research_title=await _research_title(note.research_code),
    )


async def _editable_note(note_code: str) -> str:
    bare = _code(note_code, NOTE_CODE_PREFIX)
    _editable(_found(await note_crud.note_get(bare, include_deleted=True), _NOTE, bare), _NOTE)
    return bare


@router.get("/notes/{note_code}")
async def get_note(note_code: str) -> NoteDetail:
    bare = _code(note_code, NOTE_CODE_PREFIX)
    return await _note_detail(_found(await note_crud.note_get(bare, include_deleted=True), _NOTE, bare))


@router.put("/notes/{note_code}/title")
async def rename_note(note_code: str, payload: TitleBody) -> NoteDetail:
    bare = await _editable_note(note_code)
    row = await _written(note_crud.note_update(bare, title=payload.title))
    return await _note_detail(_found(row, _NOTE, bare))


@router.put("/notes/{note_code}/description")
async def edit_note_description(note_code: str, payload: NoteDescriptionBody) -> NoteDetail:
    bare = await _editable_note(note_code)
    row = await _written(note_crud.note_update(bare, description=payload.description))
    return await _note_detail(_found(row, _NOTE, bare))


@router.delete("/notes/{note_code}", status_code=204)
async def delete_note(note_code: str) -> Response:
    """To the trash. Nothing lies under a note — nothing goes with it."""
    bare = _code(note_code, NOTE_CODE_PREFIX)
    if not await note_crud.note_delete(bare):
        raise _missing(_NOTE, bare)
    return Response(status_code=204)


@router.post("/notes/{note_code}/restore")
async def restore_note(note_code: str) -> NoteDetail:
    """Bring the note back; under a deleted research — 409 naming it."""
    bare = _code(note_code, NOTE_CODE_PREFIX)
    _restorable(_found(await note_crud.note_get(bare, include_deleted=True), _NOTE, bare), _NOTE)
    try:
        await note_crud.note_restore(bare)
    except ResearchRuleError as error:
        raise _refusal(error) from error
    return await _note_detail(_found(await note_crud.note_get(bare, include_deleted=True), _NOTE, bare))


@router.delete("/notes/{note_code}/purge", status_code=204)
async def purge_note(note_code: str) -> Response:
    bare = _code(note_code, NOTE_CODE_PREFIX)
    if not await note_crud.note_delete(bare, hard=True):
        raise _missing(_NOTE, bare)
    return Response(status_code=204)


__all__ = ["router"]
