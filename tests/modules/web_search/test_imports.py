"""The data migration's write into web search: rows of another installation land settled and as
they were, what is here stays — a run by its code, a page by its url, a result line by its pair —
and a page asks for its code rather than takes it."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import select

from src.core.database import session_scope
from src.core.utils.hashing import text_hash
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud.imports import (
    AttemptImport,
    PageImport,
    PageLanding,
    ResultImport,
    SearchImport,
    page_import_many,
    result_import_many,
    search_import_many,
)
from src.modules.web_search.models import (
    WebSearch,
    WebSearchPage,
    WebSearchPageBody,
    WebSearchPageFetch,
    WebSearchResult,
)
from src.modules.web_search.urls import canonical_url, url_hash

pytestmark = pytest.mark.db

AT = datetime(2026, 7, 6, 18, 51, 16)


def run(code: str = "AAAAAAAAAA", *, status: str = "done") -> SearchImport:
    return SearchImport(
        code=code,
        search_engine="tavily",
        fetch_route="simple_web_scraper",
        status=status,
        status_at=AT,
        query="a query",
        params={"max_results": 5},
        error_text=None,
        created_at=AT,
        updated_at=AT,
    )


def page(
    url: str,
    code: str = "BBBBBBBBBB",
    *,
    body: str | None = "Material",
    status: str | None = None,
    error: str | None = None,
) -> PageImport:
    return PageImport(
        code=code,
        url=url,
        title="A page",
        status=status or ("done" if body is not None else "error"),
        status_at=AT,
        body=body,
        fetched_at=AT if body is not None else None,
        created_at=AT,
        updated_at=AT,
        attempt=AttemptImport(
            fetch_engine="simple_web_scraper", error=error, error_text=error, finished_at=AT
        ),
    )


async def rows(model) -> list:
    async with session_scope() as s:
        return list((await s.execute(select(model))).scalars().all())


async def test_a_run_lands_as_it_was_and_one_whose_code_is_here_is_skipped(db):
    assert await search_import_many([run()]) == ["AAAAAAAAAA"]

    again = await search_import_many([run(), run("CCCCCCCCCC", status="error")])

    assert again == ["CCCCCCCCCC"]
    stored = {row.code: row for row in await rows(WebSearch)}
    assert (stored["AAAAAAAAAA"].status, stored["AAAAAAAAAA"].status_at) == ("done", AT)
    assert stored["AAAAAAAAAA"].params == {"max_results": 5}


@pytest.mark.parametrize("status", ["pending", "processing"])
async def test_a_run_that_is_not_settled_is_refused_before_any_write(db, status):
    with pytest.raises(ValueError, match="reaper"):
        await search_import_many([run("CCCCCCCCCC"), run(status=status)])

    assert await rows(WebSearch) == []


async def test_a_page_lands_with_its_material_and_its_attempt(db):
    [landing] = await page_import_many([page("http://Example.com/a#top", body="Text")])

    assert landing == PageLanding(code="BBBBBBBBBB", created=True)
    [stored] = await rows(WebSearchPage)
    assert stored.url == "https://example.com/a"
    assert stored.url_hash == url_hash("https://example.com/a")
    assert stored.host == "example.com"
    assert (stored.status, stored.body_hash, stored.body_size, stored.revision) == (
        "done",
        text_hash("Text"),
        4,
        1,
    )
    [body] = await rows(WebSearchPageBody)
    assert body.body == "Text"
    [attempt] = await rows(WebSearchPageFetch)
    assert (attempt.page_code, attempt.error, attempt.finished_at) == ("BBBBBBBBBB", None, AT)


async def test_a_page_whose_url_is_here_is_found_not_written(db):
    here = await page_crud.page_upsert("https://example.com/a")

    landings = await page_import_many(
        [page("https://example.com/a?utm_source=feed"), page("https://example.com/b", "CCCCCCCCCC")]
    )

    assert landings == [
        PageLanding(code=here.code, created=False),
        PageLanding(code="CCCCCCCCCC", created=True),
    ]
    assert len(await rows(WebSearchPage)) == 2
    assert [attempt.page_code for attempt in await rows(WebSearchPageFetch)] == ["CCCCCCCCCC"]


async def test_two_finds_of_one_url_in_a_batch_land_on_one_page(db):
    landings = await page_import_many(
        [page("https://example.com/d"), page("https://example.com/d?utm_medium=x", "CCCCCCCCCC")]
    )

    assert landings == [
        PageLanding(code="BBBBBBBBBB", created=True),
        PageLanding(code="BBBBBBBBBB", created=False),
    ]


async def test_a_page_whose_code_another_page_holds_takes_a_free_one(db):
    await page_import_many([page("https://example.com/a")])

    [landing] = await page_import_many([page("https://example.com/b")])

    assert landing.created and landing.code not in (None, "BBBBBBBBBB")
    assert len(landing.code) == 10 and landing.code == landing.code.upper()


async def test_a_url_that_names_no_page_lands_nowhere(db):
    """No canonical form, or a host longer than the column takes — and than any DNS name is: the
    page would be refused by PostgreSQL in the middle of the import."""
    too_long_host = ".".join(["a" * 63] * 5)
    landings = await page_import_many(
        [
            page("ftp://example.com/file"),
            page("not a url", "CCCCCCCCCC"),
            page(f"https://{too_long_host}/x", "DDDDDDDDDD"),
        ]
    )

    assert landings == [PageLanding(code=None, created=False)] * 3
    assert await rows(WebSearchPage) == []


@pytest.mark.parametrize(
    "bad",
    [
        page("https://example.com/a", status="done", body=None),
        page("https://example.com/a", status="error", body="Material"),
        page("https://example.com/a", status="pending", body=None),
        page("https://example.com/a", status="processing", body="Material"),
        page("https://example.com/a", body=None, error="ConnectError"),
    ],
    ids=["done-without-material", "error-with-material", "pending", "processing", "foreign-reason"],
)
async def test_a_page_that_is_not_whole_is_refused_before_any_write(db, bad):
    with pytest.raises(ValueError):
        await page_import_many([page("https://example.com/b", "CCCCCCCCCC"), bad])

    assert await rows(WebSearchPage) == []


async def test_a_result_line_lands_once_and_only_over_its_run_and_page(db):
    await search_import_many([run()])
    await page_import_many([page("https://example.com/a")])
    line = ResultImport(
        search_code="AAAAAAAAAA",
        page_code="BBBBBBBBBB",
        rank=1,
        score=None,
        summary="s" * 3000,
        meta={"reason": "x"},
        created_at=AT,
    )

    landed = await result_import_many(
        [
            line,
            line,
            ResultImport(**{**line.__dict__, "page_code": "0000000000"}),
            ResultImport(**{**line.__dict__, "search_code": "0000000000"}),
        ]
    )

    assert (landed.added, landed.existing, landed.missing) == (1, 1, 2)
    [stored] = await rows(WebSearchResult)
    assert len(stored.summary) == 3000
    again = await result_import_many([line])
    assert (again.added, again.existing, again.missing) == (0, 1, 0)


async def test_the_canonical_url_is_the_one_the_page_rule_gives(db):
    """The import keys pages by the module's own rule, not by the code the other side used."""
    url = "https://Пример.рф/путь"

    [landing] = await page_import_many([page(url)])

    [stored] = await rows(WebSearchPage)
    assert stored.url == canonical_url(url) and landing.code == stored.code
