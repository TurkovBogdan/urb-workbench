"""Search over written text: deep into one research and wide across the registry.

``search_bodies`` is what the interface lacks on a research's page; ``search_groups`` and
``search_researches`` are the registry search, answering with groups on one level and researches
on another. What they share is the main thing: the match is made over bodies and in Python (see
below), so all three live here, not in the CRUD.

A research's detail gives its children as their scan layer (title and description), so the
instant search of the page cannot reach the bodies: an area's synthesis, a note's body and a
page's material are behind other endpoints, and the material of one research runs to a dozen
megabytes. This service does the missing half — it answers with the **codes** of the entities
whose body matched, and the page merges them with its own matches over the scan layer.

**The match is made in Python, not in SQL,** and not out of laziness: SQLite's ``LIKE`` folds case
for ASCII only, and its ``lower()`` leaves Cyrillic alone (``lower('Ж') == 'Ж'``) — «оренбург»
would not find «Оренбург», and PostgreSQL would answer otherwise. Python's ``str.lower`` folds the
case right and the same on both providers.

A deleted research is searched only in a list that shows the trash, and it is searched whole: its
page shows every child, the ones deleted before it included (``crud.tree.shown_with_research``).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud

# A one-letter query matches nearly everything and would read every body for a junk answer.
MIN_QUERY_LENGTH = 2


@dataclass(slots=True)
class DeepMatches:
    """The codes of the entities whose **body** holds the query (not the title, not the
    description)."""

    areas: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)


def _matching_codes(rows: list[tuple[str, str | None]], needle: str) -> list[str]:
    return [code for code, text in rows if text and needle in text.lower()]


async def search_bodies(
    research_code: str, query: str, *, include_deleted: bool = False
) -> DeepMatches:
    """Walk the bodies of a research's areas and notes and the material of its sources.

    ``include_deleted`` — the research is in the trash and its page shows every child. A short
    query is an empty answer, not a refusal: a query is typed letter by letter, and the first one
    must not look like an error.
    """
    needle = query.strip().lower()
    if len(needle) < MIN_QUERY_LENGTH:
        return DeepMatches()
    return DeepMatches(
        areas=_matching_codes(
            await area_crud.area_bodies_by_research(research_code, include_deleted=include_deleted),
            needle,
        ),
        notes=_matching_codes(
            await note_crud.note_bodies_by_research(research_code, include_deleted=include_deleted),
            needle,
        ),
        sources=_matching_codes(
            await source_document_crud.source_material_by_research(
                research_code, include_deleted=include_deleted
            ),
            needle,
        ),
    )


@dataclass(slots=True)
class GroupMatches:
    """The groups the query was found in — plus whether it was found among the ungrouped.

    The pseudo-group «Ungrouped» is no row, so no code names it: it goes as a flag.
    """

    codes: list[str] = field(default_factory=list)
    ungrouped: bool = False


async def search_researches(
    query: str,
    *,
    in_body: bool = True,
    in_areas_and_notes: bool = True,
    in_sources: bool = False,
    include_deleted: bool = False,
) -> list[str]:
    """The codes of the researches whose text holds the query.

    The haystack is made of layers, each switched on its own. The title and the description are
    the base: they are what a research is called in the list, so they cannot be switched off, or
    the search would stop finding a research by its name. On top go the research's body
    (``in_body``), what is written inside it — the areas with their brief and the notes
    (``in_areas_and_notes``) — and the material of its sources (``in_sources``).

    The sources go last and only for the researches not matched yet: the material is an order of
    magnitude more than everything else, and a research matched by a cheaper layer need not read
    it. The group, the sort and the page are not ours: SQL lays them over this list of codes.
    """
    needle = query.strip().lower()
    written = await _written_texts(
        in_body=in_body, in_areas_and_notes=in_areas_and_notes, include_deleted=include_deleted
    )
    matched = [code for code, _group_code, haystack in written if needle in haystack.lower()]
    if not in_sources:
        return matched
    searched = {code for code, _group_code, _haystack in written}
    return matched + await _researches_matching_material(needle, among=searched, skip=set(matched))


async def _researches_matching_material(needle: str, *, among: set[str], skip: set[str]) -> list[str]:
    """The codes of the researches ``among`` the searched whose sources' material holds the query."""
    matched: list[str] = []
    for research_code, text in await source_document_crud.source_search_texts():
        if research_code in skip or research_code not in among:
            continue
        if needle in text.lower():
            matched.append(research_code)
            skip.add(research_code)
    return matched


async def _written_texts(
    *, in_body: bool, in_areas_and_notes: bool, include_deleted: bool
) -> list[tuple[str, str | None, str]]:
    """``(code, group, the research's written text in one string)`` — the corpus of both searches.

    A layer switched off is not read at all: the body is a column the CRUD does not select, and
    for the areas and the notes there are no queries.
    """
    inner_texts: dict[str, list[str]] = {}
    if in_areas_and_notes:
        inner_texts = _texts_by_research(
            await area_crud.area_search_texts() + await note_crud.note_search_texts()
        )
    return [
        (code, group_code, "\n".join([text, *inner_texts.get(code, ())]))
        for code, group_code, text in await research_crud.research_search_texts(
            include_body=in_body, include_deleted=include_deleted
        )
    ]


def _texts_by_research(rows: list[tuple[str, str]]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for research_code, text in rows:
        grouped.setdefault(research_code, []).append(text)
    return grouped


async def search_groups(query: str, *, in_researches: bool = True) -> GroupMatches:
    """Which groups stay on the registry page for ``query``.

    A group matches when the query is in its own text **or** in the text of any research it holds
    — the bodies of its areas and notes included. Sources are not searched: their material was
    fetched from outside, not written here, and it outweighs everything else by two orders.

    ``MIN_QUERY_LENGTH`` does not apply here, on purpose: there it saves reading megabytes for a
    junk answer, here the corpus has no sources and the answer is a filter, where «everything
    matched» and «nothing typed» must look the same. An empty query therefore narrows nothing.

    ``in_researches=False`` leaves the groups' own text: what lies in a group is not looked at. The
    pseudo-group «Ungrouped» then never matches — it has no text of its own, it is the remainder.
    """
    needle = query.strip().lower()
    groups = await group_crud.group_search_texts()
    if not needle:
        return GroupMatches(codes=[code for code, _ in groups], ungrouped=True)

    matched = {code for code, text in groups if needle in text.lower()}
    ungrouped = False
    if not in_researches:
        return GroupMatches(codes=sorted(matched), ungrouped=ungrouped)

    for _code, group_code, haystack in await _written_texts(
        in_body=True, in_areas_and_notes=True, include_deleted=False
    ):
        if needle not in haystack.lower():
            continue
        if group_code is None:
            ungrouped = True
        else:
            matched.add(group_code)

    return GroupMatches(codes=sorted(matched), ungrouped=ungrouped)


__all__ = [
    "DeepMatches",
    "GroupMatches",
    "MIN_QUERY_LENGTH",
    "search_bodies",
    "search_groups",
    "search_researches",
]
