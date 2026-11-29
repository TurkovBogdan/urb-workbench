"""``WEB_SEARCH@`` and ``WEB_PAGE@`` in the lookup: a preview, ``deleted`` or ``not_found`` for
every code; the retired words reach the same previews."""

from __future__ import annotations

import pytest

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.core_lookup import Miss, Preview, engine, register_type, registry
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import search as search_crud
from src.modules.web_search.lookup import page_preview, search_preview
from src.modules.web_search.models import WebSearchPage
from src.modules.web_search.module import LOOKUP_TYPES


@pytest.mark.db
async def test_a_run_previews_by_its_query_and_engine(db):
    run = await search_crud.search_create(
        search_engine="firecrawl", fetch_route=None, query="what " * 50, params=None
    )
    orphan = await search_crud.search_create(
        search_engine="retired_engine", fetch_route=None, query="old", params=None
    )

    result = await search_preview(
        [run.code, orphan.code, "0000000000"], {"workspace": "WORKSPACE@1111111111"}
    )

    preview = result[run.code]
    assert isinstance(preview, Preview)
    assert preview.description == "Firecrawl" and len(preview.title) == 160
    assert preview.link == f"/web-search/searches/WEB_SEARCH@{run.code}"
    assert result[orphan.code].description == "retired_engine"
    assert result["0000000000"] is Miss.NOT_FOUND


@pytest.mark.db
async def test_a_page_previews_by_its_title_or_its_url_and_a_deleted_one_says_so(db):
    titled = await page_crud.page_upsert("https://a.example/doc", title="The doc")
    bare = await page_crud.page_upsert("https://b.example/x")
    gone = await page_crud.page_upsert("https://c.example/x")
    async with write_scope() as s:
        (await s.get(WebSearchPage, gone.code)).deleted_at = utc_now()

    result = await page_preview([titled.code, bare.code, gone.code], {})

    assert (result[titled.code].title, result[titled.code].description) == ("The doc", "https://a.example/doc")
    assert (result[bare.code].title, result[bare.code].description) == ("https://b.example/x", "b.example")
    assert result[titled.code].link == f"/web-search/pages/WEB_PAGE@{titled.code}"
    assert result[gone.code] is Miss.DELETED


@pytest.fixture
def lookup_types(monkeypatch):
    """The module's own types in a registry of the test's own: the assembled app is not built."""
    monkeypatch.setattr(registry, "_BY_WORD", {})
    for kind in LOOKUP_TYPES:
        register_type(kind)


@pytest.mark.db
async def test_a_retired_word_finds_the_same_entity_and_is_answered_under_the_word_asked(db, lookup_types):
    run = await search_crud.search_create(
        search_engine="tavily", fetch_route=None, query="old word", params=None
    )
    page = await page_crud.page_upsert("https://old.example/page", title="Old word")

    records = await engine.preview(
        [f"SEARCH@{run.code}", f"page@{page.code.lower()}", f"WEB_SEARCH@{run.code}"], {}
    )

    by_code = {record.code: record for record in records}
    assert by_code[f"SEARCH@{run.code}"].title == "old word"
    assert by_code[f"PAGE@{page.code}"].title == "Old word"
    assert by_code[f"WEB_SEARCH@{run.code}"].link == f"/web-search/searches/WEB_SEARCH@{run.code}"
