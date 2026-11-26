"""Searching an area: one run of content_search, recorded as a search of the area with a source
for every page it found.

The agent's ``query_search_run`` is a thin adapter over ``run_area_search``. The run is blocking —
the slot, the search, the fetching of every page — and is recorded whatever it brought: a failed
or an empty run gives a search without sources. The answer carries the run along, so a failed
search and an empty one are told apart by the run's status, not guessed from an empty list. The
search and its sources are written in one transaction, so a run is never half recorded.

The search is a snapshot of what the run got: a source starts ``pending`` only when its page holds
its text, and ``error`` otherwise — a page waiting for an automatic retry of content_search included.
Nothing changes the source after that by itself: content_search may fetch the page later, and a
refetch takes that text from it without downloading again (``services/refetch.py``).
"""

from __future__ import annotations

from typing import NamedTuple

from src.core.database import write_scope
from src.modules.content_search.crud import query_result as query_result_crud
from src.modules.content_search.models import ContentSearchPage, ContentSearchQuery
from src.modules.content_search.services.searcher import Searcher
from src.modules.research.codes import tagged
from src.modules.research.constants import AREA_CODE_PREFIX, DOC_ERROR, DOC_PENDING
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.crud.source_document import SourceDocumentWithPage, has_material
from src.modules.research.errors import AREA_DELETED, AREA_NOT_FOUND, ResearchRuleError
from src.modules.research.models import ResearchSourceQuery


class AreaSearch(NamedTuple):
    """A search just recorded: the search, the run it records and the sources it found, in the
    order of the results. ``run.status`` says how the run ended, ``run.error_text`` — why it
    failed."""

    search: ResearchSourceQuery
    run: ContentSearchQuery
    sources: list[SourceDocumentWithPage]


def initial_source_status(page: ContentSearchPage) -> str:
    """A source's first state: the page holds its text — it waits for a review, otherwise
    ``error``. A page that still waits for an automatic retry has no text either, and a ``pending``
    over it would put a source without material into the review queue."""
    return DOC_PENDING if has_material(page) else DOC_ERROR


async def run_area_search(area_code: str, query: str) -> AreaSearch:
    """Search the web for a live area and record the search with the sources it found.

    A missing or a deleted area is refused before the network. An empty query rises from
    ``Searcher.search`` as ``ValueError``, an unknown search engine in the settings as
    ``KeyError`` — both before any run is made. The search keeps the query as the run sent it,
    trimmed.
    """
    area = await area_crud.area_get(area_code, include_deleted=True)
    tagged_area = tagged(AREA_CODE_PREFIX, area_code)
    if area is None:
        raise ResearchRuleError(AREA_NOT_FOUND, f"Area {tagged_area} not found.", params={"code": tagged_area})
    if area.deleted_at is not None:
        raise ResearchRuleError(
            AREA_DELETED, f"Area {tagged_area} is deleted — restore it first.", params={"code": tagged_area}
        )
    run = await Searcher.search(query)
    lines = await query_result_crud.results_with_pages(run.code)
    found: list[SourceDocumentWithPage] = []
    async with write_scope() as s:
        search = await source_query_crud.source_query_create(
            area_code=area_code, search_code=run.code, query=run.query, session=s
        )
        for result, page in lines:
            doc = await source_document_crud.source_document_create(
                query_code=search.code,
                page_code=page.code,
                summary=result.summary,
                status=initial_source_status(page),
                session=s,
            )
            found.append((doc, page))
    return AreaSearch(search=search, run=run, sources=found)


__all__ = ["AreaSearch", "initial_source_status", "run_area_search"]
