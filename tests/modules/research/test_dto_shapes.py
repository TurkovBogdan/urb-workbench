"""The fields of the HTTP responses — the contract the interface is built against.

The names are those of urb-research's web contracts, so the interface moves over without renaming;
the additions are the trash (``deleted_at``), the web_search codes behind a search and a source
(``search_code``, ``page_code``) and why a source's page did not come (``error``, as on a line of
the refetch plan). A field gone is an action taken from a page, a field added is a column every
response carries — both visible only from here.
"""

from __future__ import annotations

import pytest

from src.modules.research import dto

pytestmark = pytest.mark.pure

SHAPES = {
    dto.GroupRow: {"code", "title", "description", "icon", "color", "sort", "updated_at", "deleted_at"},
    dto.GroupListRow: {
        "code",
        "title",
        "description",
        "icon",
        "color",
        "sort",
        "updated_at",
        "deleted_at",
        "research_count",
        "research_updated_at",
    },
    dto.GroupSearchResult: {"codes", "ungrouped"},
    dto.ResearchRow: {"code", "title", "description", "updated_at", "deleted_at"},
    dto.ResearchListRow: {
        "code",
        "title",
        "description",
        "group_code",
        "group_name",
        "group_icon",
        "group_color",
        "area_count",
        "query_count",
        "document_count",
        "document_kept",
        "document_filtered",
        "document_error",
        "created_at",
        "updated_at",
        "deleted_at",
    },
    dto.ResearchDetail: {
        "code",
        "title",
        "description",
        "group_code",
        "group_name",
        "group_icon",
        "group_color",
        "body",
        "areas",
        "queries",
        "notes",
        "updated_at",
        "deleted_at",
    },
    dto.AreaRow: {"code", "title", "description", "updated_at", "deleted_at"},
    dto.AreaDetail: {
        "code",
        "title",
        "description",
        "objective",
        "scope",
        "expectations",
        "body",
        "updated_at",
        "deleted_at",
        "research_code",
        "research_title",
    },
    dto.NoteRow: {"code", "kind", "title", "description", "updated_at", "deleted_at"},
    dto.NoteDetail: {
        "code",
        "kind",
        "title",
        "description",
        "body",
        "updated_at",
        "deleted_at",
        "research_code",
        "research_title",
    },
    dto.ResearchSourceQueryRow: {"code", "area_code", "search_code", "query", "deleted_at"},
    dto.SourceQueryDetail: {
        "code",
        "area_code",
        "search_code",
        "query",
        "deleted_at",
        "research_code",
        "research_title",
        "area_title",
        "documents",
    },
    dto.ResearchSourceDocumentRow: {
        "code",
        "page_code",
        "status",
        "error",
        "url",
        "title",
        "summary",
        "note",
        "relevance",
        "updated_at",
        "deleted_at",
    },
    dto.ResearchSourceDocumentDetail: {
        "code",
        "page_code",
        "status",
        "error",
        "url",
        "title",
        "summary",
        "note",
        "relevance",
        "body",
        "updated_at",
        "deleted_at",
        "research_code",
        "research_title",
        "area_code",
        "area_title",
    },
    dto.UnfetchedPageRow: {"code", "url", "title", "error", "sources"},
    dto.UnfetchedPlan: {"pages", "sources_total", "chunk_size"},
    dto.DeepSearchResult: {"areas", "notes", "sources"},
}


@pytest.mark.parametrize("model", SHAPES, ids=lambda model: model.__name__)
def test_the_fields_of_a_response_are_pinned(model):
    assert set(model.model_fields) == SHAPES[model]


def test_the_web_contracts_hold_no_agent_form():
    """The agent's forms live with the agent surface in ``workbench``: none here."""
    assert not [name for name in dir(dto) if name.startswith("Agent")]


def test_a_code_goes_out_with_its_type_word():
    row = dto.ResearchSourceQueryRow(code="AAAAAAAAAA", area_code="BBBBBBBBBB", search_code="CCCCCCCCCC", query="q")

    assert row.model_dump(mode="json") == {
        "code": "RESEARCH_QUERY@AAAAAAAAAA",
        "area_code": "RESEARCH_AREA@BBBBBBBBBB",
        "search_code": "WEB_SEARCH@CCCCCCCCCC",
        "query": "q",
        "deleted_at": None,
    }
