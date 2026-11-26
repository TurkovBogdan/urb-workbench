"""Fetching the material of sources again — the step the HTTP endpoints and the agent share.

A source owns no material: it refers to a page of content_search, shared by url across
researches. So the work goes by **pages**, and the states are put right by two different rules:
the requested sources are set by their page again (the verdict drops — it was passed on the old
material), their neighbours on the same page only lose ``error`` — a neighbour's review is not
ours.

The archive comes first. content_search retries a failed page by itself, and a page may hold its
text by now though its source, a snapshot of the search, still says ``error``: such a page is not
downloaded again — its sources are set by it as it is. Only the pages without a text go to the
network, unless the person asks for a page anew (``refresh``).

No ready fetch route rises from ``Searcher.refetch`` as ``FetchRouteUnavailable`` — before the
network and before any state changes; the caller words the refusal. With nothing to download no
route is asked for at all.

``plan_unfetched`` tells what is to be fetched: the same sources folded to their pages, since the
work is counted in pages.
"""

from __future__ import annotations

from collections import Counter
from typing import NamedTuple

from src.modules.content_search.models import ContentSearchPage
from src.modules.content_search.services.searcher import Searcher
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud.source_document import SourceDocumentWithPage, has_material
from src.modules.research.models import ResearchSourceDocument


class UnfetchedPage(NamedTuple):
    """A page without material and how many sources of the level wait for it.

    ``document`` is one of those sources: a refetch is asked by a source, a page is what is
    fetched.
    """

    document: ResearchSourceDocument
    page: ContentSearchPage | None
    sources: int


def plan_unfetched(documents: list[SourceDocumentWithPage]) -> list[UnfetchedPage]:
    """Fold the sources without material to their pages — the units of work.

    One page is shared between researches and inside one: unfolded, the caller would put it into
    two different pieces and fetch it twice.
    """
    representatives: dict[str, SourceDocumentWithPage] = {}
    waiting: Counter[str] = Counter()
    for doc, page in documents:
        representatives.setdefault(doc.page_code, (doc, page))
        waiting[doc.page_code] += 1
    return [
        UnfetchedPage(doc, page, waiting[page_code])
        for page_code, (doc, page) in representatives.items()
    ]


async def refetch_sources(
    documents: list[SourceDocumentWithPage], *, refresh: bool = False
) -> list[SourceDocumentWithPage]:
    """Bring the material to these live sources; their fresh rows (nothing in — nothing out, and
    no route is asked for).

    A page that holds its text is taken from the archive; the rest are downloaded. ``refresh`` —
    every page is downloaded anew, the ones with a text too.

    A source in the trash is not passed here: its verdict would drop with nobody to see it. Its
    neighbours on a page that came are still lifted out of ``error``, trashed ones too — that is
    the state of the material, not a review, and a restore should not bring back a stale ``error``.
    """
    if not documents:
        return []
    codes = [doc.code for doc, _ in documents]
    page_codes = list(dict.fromkeys(doc.page_code for doc, _ in documents))
    to_download = list(
        dict.fromkeys(doc.page_code for doc, page in documents if refresh or not has_material(page))
    )
    if to_download:
        await Searcher.refetch(to_download)
    await source_document_crud.source_document_revive_by_pages(page_codes)
    await source_document_crud.source_document_reset_by_codes(codes)
    return await source_document_crud.source_document_list_by_codes(codes)


__all__ = ["UnfetchedPage", "plan_unfetched", "refetch_sources"]
