"""The research codes in the lookup — what ``RESEARCH_GROUP@``, ``RESEARCH@``,
``RESEARCH_AREA@``, ``RESEARCH_NOTE@``, ``RESEARCH_QUERY@`` and ``RESEARCH_SOURCE@`` stand for.

A group, a research, an area and a note are titled and described by their own fields. A search has
no title of its own — its query plays the part, described by the area it ran in; a source neither —
its page's title (its url when it has none), described by the url. Nothing of research lives in a
workspace: the workspace filter is not theirs and is ignored. No row — ``not_found``; a deleted
row — ``deleted``. Every handler reads its table once per batch.
"""

from __future__ import annotations

from src.modules.core_lookup import Filters, Miss, Preview, PreviewResult
from src.modules.research.codes import tagged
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
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud

# A query is a sentence, not a title: the preview shows its beginning.
_TITLE_MAX = 160


def group_page(code: str) -> str:
    """A group opens as the registry narrowed to it."""
    return f"/research/researches/{tagged(GROUP_CODE_PREFIX, code)}"


def research_page(code: str) -> str:
    return f"/research/researches/{tagged(RESEARCH_CODE_PREFIX, code)}"


def area_page(code: str) -> str:
    return f"/research/areas/{tagged(AREA_CODE_PREFIX, code)}"


def note_page(code: str) -> str:
    return f"/research/notes/{tagged(NOTE_CODE_PREFIX, code)}"


def query_page(code: str) -> str:
    return f"/research/queries/{tagged(SOURCE_QUERY_CODE_PREFIX, code)}"


def source_page(code: str) -> str:
    return f"/research/sources/{tagged(SOURCE_DOCUMENT_CODE_PREFIX, code)}"


def _short(text: str) -> str:
    return text if len(text) <= _TITLE_MAX else text[: _TITLE_MAX - 1] + "…"


def _miss(row) -> Miss | None:
    if row is None:
        return Miss.NOT_FOUND
    if row.deleted_at is not None:
        return Miss.DELETED
    return None


def _described(codes: list[str], rows: list, link_of) -> dict[str, Preview | Miss]:
    """Previews of entities titled and described by their own ``title`` and ``description``."""
    by_code = {row.code: row for row in rows}
    result: dict[str, Preview | Miss] = {}
    for code in codes:
        row = by_code.get(code)
        miss = _miss(row)
        result[code] = (
            miss
            if miss is not None
            else Preview(title=row.title, description=row.description, link=link_of(code))
        )
    return result


async def group_preview(codes: list[str], filters: Filters) -> PreviewResult:
    return _described(codes, await group_crud.groups_any(codes), group_page)


async def research_preview(codes: list[str], filters: Filters) -> PreviewResult:
    return _described(codes, await research_crud.researches_any(codes), research_page)


async def area_preview(codes: list[str], filters: Filters) -> PreviewResult:
    return _described(codes, await area_crud.areas_any(codes), area_page)


async def note_preview(codes: list[str], filters: Filters) -> PreviewResult:
    return _described(codes, await note_crud.notes_any(codes), note_page)


async def query_preview(codes: list[str], filters: Filters) -> PreviewResult:
    by_code = {row.code: (row, area) for row, area in await source_query_crud.source_queries_any(codes)}
    result: dict[str, Preview | Miss] = {}
    for code in codes:
        row, area = by_code.get(code, (None, None))
        miss = _miss(row)
        result[code] = (
            miss
            if miss is not None
            else Preview(
                title=_short(row.query),
                description=area.title if area else "",
                link=query_page(code),
            )
        )
    return result


async def source_preview(codes: list[str], filters: Filters) -> PreviewResult:
    by_code = {doc.code: (doc, page) for doc, page in await source_document_crud.sources_any(codes)}
    result: dict[str, Preview | Miss] = {}
    for code in codes:
        doc, page = by_code.get(code, (None, None))
        miss = _miss(doc)
        result[code] = (
            miss
            if miss is not None
            else Preview(
                title=_short(page.title or page.url) if page else "",
                description=page.url if page else "",
                link=source_page(code),
            )
        )
    return result


__all__ = [
    "area_page",
    "area_preview",
    "group_page",
    "group_preview",
    "note_page",
    "note_preview",
    "query_page",
    "query_preview",
    "research_page",
    "research_preview",
    "source_page",
    "source_preview",
]
