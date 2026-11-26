"""``SEARCH@`` and ``PAGE@`` in the lookup: a preview, ``deleted`` or ``not_found`` for every code."""

from __future__ import annotations

import pytest

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.content_search.crud import page as page_crud
from src.modules.content_search.crud import query as query_crud
from src.modules.content_search.lookup import page_preview, search_preview
from src.modules.content_search.models import ContentSearchPage
from src.modules.core_lookup import Miss, Preview


@pytest.mark.db
async def test_a_run_previews_by_its_query_and_engine(db):
    run = await query_crud.query_create(
        search_engine="firecrawl", fetch_route=None, query="what " * 50, params=None
    )
    orphan = await query_crud.query_create(
        search_engine="retired_engine", fetch_route=None, query="old", params=None
    )

    result = await search_preview(
        [run.code, orphan.code, "0000000000"], {"workspace": "WORKSPACE@1111111111"}
    )

    preview = result[run.code]
    assert isinstance(preview, Preview)
    assert preview.description == "Firecrawl" and len(preview.title) == 160
    assert preview.link == f"/content-search/queries/SEARCH@{run.code}"
    assert result[orphan.code].description == "retired_engine"
    assert result["0000000000"] is Miss.NOT_FOUND


@pytest.mark.db
async def test_a_page_previews_by_its_title_or_its_url_and_a_deleted_one_says_so(db):
    titled = await page_crud.page_upsert("https://a.example/doc", title="The doc")
    bare = await page_crud.page_upsert("https://b.example/x")
    gone = await page_crud.page_upsert("https://c.example/x")
    async with write_scope() as s:
        (await s.get(ContentSearchPage, gone.code)).deleted_at = utc_now()

    result = await page_preview([titled.code, bare.code, gone.code], {})

    assert (result[titled.code].title, result[titled.code].description) == ("The doc", "https://a.example/doc")
    assert (result[bare.code].title, result[bare.code].description) == ("https://b.example/x", "b.example")
    assert result[titled.code].link == f"/content-search/pages/PAGE@{titled.code}"
    assert result[gone.code] is Miss.DELETED
