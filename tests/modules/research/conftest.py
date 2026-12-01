"""``research`` fixtures: an in-memory database with the module's tables and the web_search
tables its sources point at, the HTTP router on a bare app, and stub engines in place of the web.

The web_search tables are there because a source is a page of web_search: the reads join it, a
search run fills it. The ``core_connectors`` access table is there because the fetch routes of a
run or a refetch look up their connections. Pages are put into a state through web_search's own
CRUD — the claim and the outcome of an attempt — so a page here is shaped exactly as a fetch would
leave it.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.api import register_exception_handlers
from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.runtime import Base
from src.modules.research.api import router
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.web_search import settings as web_search_settings
from src.modules.web_search.constants import EMPTY, STATUS_ERROR, STATUS_PENDING
from src.modules.web_search.crud import fetching as web_fetching_crud
from src.modules.web_search.crud import page as web_page_crud
from src.modules.web_search.models import WebSearchPage
from src.modules.web_search.providers import registry
from src.modules.web_search.providers.base import (
    Failure,
    FetchEngine,
    FetchOutcome,
    SearchEngine,
    SearchHit,
)
from src.modules.web_search.providers.request import SearchRequest
from src.modules.web_search.services.fetch_routes import NO_FALLBACK

BASE = "/internal/research"
# A code no row holds: ten hex, the form every code has.
MISSING = "0" * 10


@pytest.fixture
async def db(config: Config):
    engine = await init_database(config)
    import src.modules.web_search.models  # noqa: F401 — the pages and runs a source points at
    import src.modules.core_connectors.access.model  # noqa: F401 — the connections of a fetch route
    import src.modules.research.models  # noqa: F401 — the module's tables

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await close_database()


@pytest.fixture(autouse=True)
def _clear_access_store():
    from src.modules.core_connectors.access.store import access_store

    access_store.clear()
    yield
    access_store.clear()


@pytest.fixture
async def client(db):
    app = FastAPI()
    register_exception_handlers(app)
    # The prefix mirrors the production one (``ResearchModule.internal_router_prefix``).
    app.include_router(router, prefix=BASE)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


class FetchStub(FetchEngine):
    """A fetch engine without the network: the prepared outcomes, or an empty page for the rest."""

    def __init__(
        self,
        code: str = "fetcher",
        *,
        pages: dict[str, FetchOutcome] | None = None,
        ready: bool = True,
        raises: Exception | None = None,
    ) -> None:
        self.code = code
        self.pages_per_request = 10
        self.ready = ready
        self.pages = pages or {}
        self.raises = raises
        self.batches: list[list[str]] = []

    @property
    def seen(self) -> list[str]:
        return [url for batch in self.batches for url in batch]

    async def available(self, access: int | None = None) -> bool:
        return self.ready

    async def fetch_pages(
        self, urls: list[str], *, access: int | None = None, retry: int = 0
    ) -> dict[str, FetchOutcome]:
        self.batches.append(list(urls))
        if self.raises is not None:
            raise self.raises
        return {url: self.pages.get(url, FetchOutcome(failure=Failure(EMPTY))) for url in urls}


class FinderStub(SearchEngine):
    """A search engine without the network: the prepared links, or the prepared failure."""

    def __init__(self, hits: list[SearchHit] | None = None, *, raises: Exception | None = None) -> None:
        self.code = "finder"
        self.hits = hits or []
        self.raises = raises
        self.requests: list[SearchRequest] = []

    async def available(self, access: int | None = None) -> bool:
        return True

    async def search(self, request: SearchRequest) -> list[SearchHit]:
        self.requests.append(request)
        if self.raises is not None:
            raise self.raises
        return self.hits


class TrashingFinder(FinderStub):
    """A search engine during whose wait the area is deleted — to the trash, or for good with
    ``hard``: a run blocks, and the person or another agent keeps working meanwhile."""

    def __init__(self, area_code: str, found: list[SearchHit], *, hard: bool = False) -> None:
        super().__init__(found)
        self.area_code = area_code
        self.hard = hard

    async def search(self, request: SearchRequest) -> list[SearchHit]:
        await area_crud.area_delete(self.area_code, hard=self.hard)
        return await super().search(request)


@pytest.fixture
def engines(monkeypatch):
    """Install a stub search engine and a stub fetch engine as the choice of web_search's
    settings: ``engines(FinderStub([...]), FetchStub(pages={...}))``."""

    def install(finder: FinderStub | None = None, fetcher: FetchStub | None = None) -> tuple[FinderStub, FetchStub]:
        finder = finder or FinderStub()
        fetcher = fetcher or FetchStub()
        monkeypatch.setitem(registry.search_engines._engines, finder.code, finder)
        monkeypatch.setitem(registry.fetch_engines._engines, fetcher.code, fetcher)
        monkeypatch.setattr(web_search_settings, "search_engine", lambda: finder.code)
        monkeypatch.setattr(web_search_settings, "fetch_engine", lambda: fetcher.code)
        monkeypatch.setattr(web_search_settings, "fetch_engine_fallback", lambda: NO_FALLBACK)
        monkeypatch.setattr(web_search_settings, "fetch_engine_zones", lambda: ())
        monkeypatch.setattr(web_search_settings, "fetch_engine_fallback_zones", lambda: ())
        return finder, fetcher

    return install


def hits(*urls: str) -> list[SearchHit]:
    """Search results for ``urls``, ranked in the order given, each with a snippet of its own."""
    return [SearchHit(url=url, rank=rank, title=f"T{rank}", summary=f"snip{rank}") for rank, url in enumerate(urls, 1)]


async def page_done(url: str, body: str = "# material", *, title: str | None = None) -> WebSearchPage:
    """A page of web_search with its material, as a successful fetch leaves it."""
    page = await web_page_crud.page_upsert(url, title=title)
    attempts = await web_fetching_crud.page_claim_many(
        [page.code], from_statuses=(STATUS_PENDING, STATUS_ERROR), fetch_engine="fetcher", access_id=None
    )
    await web_fetching_crud.page_store_material(page.code, attempt_id=attempts[page.code], body=body)
    return await web_page_crud.page_get(page.code)


async def page_failed(url: str, error: str = EMPTY, *, title: str | None = None) -> WebSearchPage:
    """A page of web_search that did not come and gets no retry, as a failed fetch leaves it."""
    page = await web_page_crud.page_upsert(url, title=title)
    attempts = await web_fetching_crud.page_claim_many(
        [page.code], from_statuses=(STATUS_PENDING, STATUS_ERROR), fetch_engine="fetcher", access_id=None
    )
    await web_fetching_crud.page_close_failure(
        page.code, attempt_id=attempts[page.code], error=error, error_status=None, error_text="no", settle=True
    )
    return await web_page_crud.page_get(page.code)


async def tree(
    title: str = "Исследование", *, url: str = "https://example.test/a", group_code: str | None = None
) -> dict[str, Any]:
    """One research: an area → a search → a source on a page with material, and a note."""
    research = await research_crud.research_create(title=title, group_code=group_code)
    area = await area_crud.area_create(research_code=research.code, title="Область")
    search = await source_query_crud.source_query_create(
        area_code=area.code, search_code="SEARCH0001", query="как оно работает"
    )
    page = await page_done(url, title="Страница")
    source = await source_document_crud.source_document_create(
        query_code=search.code, page_code=page.code, summary="snip"
    )
    note = await note_crud.note_create(research_code=research.code, kind="result", title="Заметка")
    return {
        "research": research.code,
        "area": area.code,
        "query": search.code,
        "document": source.code,
        "note": note.code,
        "page": page.code,
    }
