"""HTTP API of ``content_search`` (mounted at ``/internal/content-search`` — see ``module.py``).

Reading: runs and pages — lists (``page``/``page_size`` and filters) and the detail of each (a run
with its results; a page with its text and its attempts). Launching: ``POST /queries`` puts a run
in the background and answers ``202`` with the ``pending`` row at once; ``GET /engines`` gives the
launch form its choice.

Refetching by hand answers once the pages are fetched: ``POST /pages/{code}/refetch`` — one page,
``POST /pages/refetch`` — a piece of up to ``REFETCH_CHUNK_MAX`` codes, and ``GET
/queries/{code}/unfetched`` — the plan for a run: its pages without material and the size of a
piece. A refetch is round 0, so a temporary failure earns the automatic retries again.

**A code is accepted in both forms** — ``SEARCH@<hash>`` and the bare hash, in any case. A
foreign prefix is a mixed-up argument and answers 400, not a 404.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from src.core.api import ApiError, Paged
from src.core.router import guard
from src.modules.content_search import settings
from src.modules.content_search.codes import bare_code
from src.modules.content_search.constants import (
    MAX_RESULTS_MAX,
    PAGE_CODE_PREFIX,
    QUERY_MAX,
    REFETCH_CHUNK_MAX,
    SEARCH_CODE_PREFIX,
    STATUS_ERROR,
    STATUS_PENDING,
    STATUS_PROCESSING,
)
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.crud import query as query_crud
from src.modules.content_search.crud import query_result as result_crud
from src.modules.content_search.dto import (
    EngineOption,
    EnginesInfo,
    FetchRow,
    PageDetail,
    PageRow,
    QueryDetail,
    QueryResultView,
    QueryRow,
    RefetchPlan,
)
from src.modules.content_search.errors import (
    ENGINE_UNKNOWN,
    PAGE_BUSY,
    PAGE_NOT_FOUND,
    QUERY_NOT_FOUND,
    ROUTE_NOT_READY,
)
from src.modules.content_search.providers import search_engines
from src.modules.content_search.services.fetch_routes import resolve_route, route_options
from src.modules.content_search.services.retry import next_retry_at
from src.modules.content_search.services.searcher import FetchRouteUnavailable, Searcher
from src.modules.core_connectors.service import passports

router = APIRouter()

# The ladder of page sizes the interface offers on every list (``web/src/constants/pagination.ts``).
_DEFAULT_PAGE_SIZE = 100
_MAX_PAGE_SIZE = 500


class CreateQueryBody(BaseModel):
    """A launch: the query and, optionally, the engine, the route and the number of links.

    A route named here replaces the fetch policy of the settings whole: that route alone, without
    a fallback and zones.
    """

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=QUERY_MAX)]
    search_engine: str | None = None
    fetch_route: str | None = None
    max_results: int | None = Field(default=None, ge=1, le=MAX_RESULTS_MAX)


class RefetchBody(BaseModel):
    """A refetch by hand. A route named here replaces the policy of the settings, as at a launch."""

    model_config = ConfigDict(extra="forbid")

    fetch_route: str | None = None


class RefetchPieceBody(RefetchBody):
    """A piece of a refetch plan."""

    codes: list[str] = Field(min_length=1, max_length=REFETCH_CHUNK_MAX)


def _code(value: str, prefix: str) -> str:
    try:
        return bare_code(value, prefix) or ""
    except ValueError as error:
        raise ApiError.bad_request(str(error)) from error


def _offset(page: int, page_size: int) -> int:
    return (page - 1) * page_size


@router.get("/queries")
async def list_queries(
    query: str | None = None,
    status: str | None = None,
    search_engine: str | None = None,
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(_DEFAULT_PAGE_SIZE, ge=1, le=_MAX_PAGE_SIZE),
) -> Paged[QueryRow]:
    rows = await query_crud.query_list(
        query=query,
        status=status,
        search_engine=search_engine,
        sort_by=sort_by,
        sort_dir=sort_dir,
        offset=_offset(page, page_size),
        limit=page_size,
    )
    total = await query_crud.query_count(query=query, status=status, search_engine=search_engine)
    return Paged(
        items=[QueryRow.model_validate(row) for row in rows], total=total, page=page, page_size=page_size
    )


@router.post("/queries", status_code=202)
@guard("allow_all")
async def create_query(body: CreateQueryBody) -> QueryRow:
    """Fire-and-forget: the run goes to the background, the ``pending`` row comes back at once."""
    try:
        row = await Searcher.submit(
            body.query,
            search_engine=body.search_engine,
            fetch_route=body.fetch_route,
            max_results=body.max_results,
        )
    except KeyError as error:
        raise ApiError.bad_request(f"Unknown engine or route: {error}", code=ENGINE_UNKNOWN) from error
    return QueryRow.model_validate(row)


@router.get("/queries/{code}")
async def get_query(code: str) -> QueryDetail:
    bare = _code(code, SEARCH_CODE_PREFIX)
    row = await query_crud.query_get(bare)
    if row is None:
        raise ApiError.not_found("Search run not found", code=QUERY_NOT_FOUND)
    lines = await result_crud.results_with_pages(bare)
    last = await page_crud.last_fetches([page.code for _, page in lines])
    budget = settings.fetch_retries()
    results = [
        QueryResultView(
            page_code=page.code,
            rank=result.rank,
            score=result.score,
            summary=result.summary,
            meta=result.meta,
            page_url=page.url,
            page_title=page.title,
            page_host=page.host,
            page_status=page.status,
            page_fetched_at=page.fetched_at,
            page_last_error=_last_error(last.get(page.code)),
            page_retry_at=next_retry_at(page, last.get(page.code), budget=budget),
        )
        for result, page in lines
    ]
    return QueryDetail(**QueryRow.model_validate(row).model_dump(), results=results)


@router.get("/queries/{code}/unfetched")
async def query_unfetched(code: str, fetch_route: str | None = None) -> RefetchPlan:
    """The plan of «fetch again what did not come» for a run: its pages without material —
    waiting for a retry or closed in ``error`` — and how many codes one piece takes."""
    bare = _code(code, SEARCH_CODE_PREFIX)
    if await query_crud.query_get(bare) is None:
        raise ApiError.not_found("Search run not found", code=QUERY_NOT_FOUND)
    try:
        chunk_size = Searcher.refetch_chunk_size(fetch_route=fetch_route)
    except KeyError as error:
        raise ApiError.bad_request(f"Unknown route: {error}", code=ENGINE_UNKNOWN) from error
    pages = await result_crud.result_pages(bare, statuses=(STATUS_PENDING, STATUS_ERROR))
    return RefetchPlan(pages=await _page_rows(pages), chunk_size=chunk_size)


@router.get("/engines")
async def list_engines() -> EnginesInfo:
    """The search engines and the fetch routes the launch form chooses from."""
    names = {passport.service: passport.name for passport in passports()}
    available = set(await search_engines.available_codes())
    search = [
        EngineOption(code=code, label=names.get(code, code), ready=code in available)
        for code in search_engines.codes()
    ]
    fetch = [
        EngineOption(code=code, label=label, ready=(await resolve_route(code)).ready)
        for code, label in await route_options()
    ]
    return EnginesInfo(search=search, fetch=fetch, search_default=settings.search_engine())


def _last_error(attempt) -> str | None:
    return attempt.error if attempt else None


async def _page_rows(pages) -> list[PageRow]:
    last = await page_crud.last_fetches([page.code for page in pages])
    budget = settings.fetch_retries()
    rows = []
    for page in pages:
        attempt = last.get(page.code)
        rows.append(
            PageRow.model_validate(page).model_copy(
                update={
                    "last_engine": attempt.fetch_engine if attempt else None,
                    "last_error": _last_error(attempt),
                    "retry_at": next_retry_at(page, attempt, budget=budget),
                }
            )
        )
    return rows


@router.get("/pages")
async def list_pages(
    query: str | None = None,
    status: str | None = None,
    host: str | None = None,
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(_DEFAULT_PAGE_SIZE, ge=1, le=_MAX_PAGE_SIZE),
) -> Paged[PageRow]:
    pages = await page_crud.page_list(
        query=query,
        status=status,
        host=host,
        sort_by=sort_by,
        sort_dir=sort_dir,
        offset=_offset(page, page_size),
        limit=page_size,
    )
    total = await page_crud.page_count(query=query, status=status, host=host)
    return Paged(items=await _page_rows(pages), total=total, page=page, page_size=page_size)


@router.post("/pages/refetch")
@guard("allow_all")
async def refetch_pages(body: RefetchPieceBody) -> list[PageRow]:
    """Fetch a piece of pages again. A page another run holds is left to it; the answer is the
    pages found, in the order asked, as they stand after the fetch."""
    codes = list(dict.fromkeys(_code(code, PAGE_CODE_PREFIX) for code in body.codes))
    await _refetch(codes, body.fetch_route)
    found = {page.code: page for page in await page_crud.pages_by_codes(codes)}
    return await _page_rows([found[code] for code in codes if code in found])


@router.get("/pages/{code}")
async def get_page(code: str) -> PageDetail:
    return await _page_detail(_code(code, PAGE_CODE_PREFIX))


@router.post("/pages/{code}/refetch")
@guard("allow_all")
async def refetch_page(code: str, body: RefetchBody | None = None) -> PageDetail:
    """Fetch one page again — in any status but ``processing`` — and answer with it fetched."""
    bare = _code(code, PAGE_CODE_PREFIX)
    page = await page_crud.page_get(bare)
    if page is None:
        raise ApiError.not_found("Page not found", code=PAGE_NOT_FOUND)
    if page.status == STATUS_PROCESSING:
        raise ApiError.conflict("The page is being fetched right now", code=PAGE_BUSY)
    await _refetch([bare], body.fetch_route if body else None)
    return await _page_detail(bare)


async def _refetch(codes: list[str], fetch_route: str | None) -> None:
    try:
        await Searcher.refetch(codes, fetch_route=fetch_route)
    except FetchRouteUnavailable as error:
        raise ApiError.bad_request("No fetch route is ready", code=ROUTE_NOT_READY) from error
    except KeyError as error:
        raise ApiError.bad_request(f"Unknown route: {error}", code=ENGINE_UNKNOWN) from error


async def _page_detail(bare: str) -> PageDetail:
    page = await page_crud.page_get(bare)
    if page is None:
        raise ApiError.not_found("Page not found", code=PAGE_NOT_FOUND)
    [row] = await _page_rows([page])
    fetches = [FetchRow.model_validate(fetch) for fetch in await page_crud.page_fetches(bare)]
    return PageDetail(**row.model_dump(), body=await page_crud.page_body(bare), fetches=fetches)


__all__ = ["router"]
