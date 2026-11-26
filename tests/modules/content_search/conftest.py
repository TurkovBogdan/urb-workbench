"""``content_search`` fixtures: an in-memory database with the module's tables and the access table
of ``core_connectors``, connectors that answer from the test instead of the network, and stub
engines installed as the choice of the settings.

The access table is there because routes are engines with their connections: a route test creates
access records the way the «Integrations» page does. Encryption is off and the access cache is
cleared between tests, as in ``tests/modules/core_connectors``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from src.core.config import Config
from src.core.database import close_database, init_database
from src.core.database.runtime import Base
from src.modules.content_search import settings
from src.modules.content_search.constants import EMPTY
from src.modules.content_search.providers import registry
from src.modules.content_search.providers.base import (
    Failure,
    FetchEngine,
    FetchOutcome,
    SearchEngine,
    SearchHit,
)
from src.modules.content_search.providers.request import SearchRequest
from src.modules.content_search.services.fetch_routes import NO_FALLBACK


@pytest.fixture
async def db(config: Config):
    engine = await init_database(config)
    import src.modules.content_search.models  # noqa: F401 — registers the module's tables
    import src.modules.core_connectors.access.model  # noqa: F401 — the access records

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield
    finally:
        await close_database()


@pytest.fixture(autouse=True)
def _clear_access_store():
    from src.modules.core_connectors.access.store import access_store

    access_store.clear()
    yield
    access_store.clear()


@pytest.fixture(autouse=True)
def _no_master_key(monkeypatch):
    from src.modules.core_connectors.access import crypto

    monkeypatch.setattr(crypto, "configured_master_key", lambda: "")


class FakeConnector:
    """A connector whose calls answer from the test: each method returns the next prepared answer
    or raises the prepared exception, and remembers what it was called with."""

    def __init__(self, **answers: Callable[..., Any]) -> None:
        self._answers = answers
        self.calls: list[tuple[str, Any]] = []

    def __getattr__(self, name: str):
        if name.startswith("_") or name not in self._answers:
            raise AttributeError(name)

        async def call(params: Any = None) -> Any:
            self.calls.append((name, params))
            answer = self._answers[name]
            return answer(params) if callable(answer) else answer

        return call


@pytest.fixture
def connectors(monkeypatch):
    """Install fake connectors: ``connectors({"tavily": FakeConnector(...)})``.

    ``open_connector`` is replaced in every engine module; the access passed is recorded, so a
    test sees through which connection a batch went.
    """
    opened: list[tuple[str, int | None]] = []

    def install(by_service: dict[str, FakeConnector]) -> list[tuple[str, int | None]]:
        async def fake_open(service: str, *, access: int | None = None):
            opened.append((service, access))
            return by_service[service]

        for module in (
            "src.modules.content_search.providers.tavily.client",
            "src.modules.content_search.providers.firecrawl.client",
            "src.modules.content_search.providers.simple_web_scraper.client",
            "src.modules.content_search.providers.xai.client",
        ):
            monkeypatch.setattr(f"{module}.open_connector", fake_open)
        return opened

    return install


class FetchStub(FetchEngine):
    """A fetch engine without the network: gives the prepared outcomes and remembers its batches."""

    def __init__(
        self,
        code: str,
        *,
        pages: dict[str, FetchOutcome] | None = None,
        ready: bool = True,
        per_request: int = 10,
        raises: Exception | None = None,
    ):
        self.code = code
        self.pages_per_request = per_request
        self.ready = ready
        self.pages = pages or {}
        self.raises = raises
        self.batches: list[list[str]] = []
        self.accesses: list[int | None] = []
        self.rounds: list[int] = []

    @property
    def seen(self) -> list[str]:
        return [url for batch in self.batches for url in batch]

    async def available(self, access: int | None = None) -> bool:
        return self.ready

    async def fetch_pages(
        self, urls: list[str], *, access: int | None = None, retry: int = 0
    ) -> dict[str, FetchOutcome]:
        self.batches.append(list(urls))
        self.accesses.append(access)
        self.rounds.append(retry)
        if self.raises is not None:
            raise self.raises
        return {url: self.pages.get(url, FetchOutcome(failure=Failure(EMPTY))) for url in urls}


class FinderStub(SearchEngine):
    """A search engine without the network."""

    def __init__(
        self, hits: list[SearchHit] | None = None, *, ready: bool = True, raises: Exception | None = None
    ) -> None:
        self.code = "finder"
        self.hits = hits or []
        self.ready = ready
        self.raises = raises
        self.requests: list[SearchRequest] = []

    async def available(self, access: int | None = None) -> bool:
        return self.ready

    async def search(self, request: SearchRequest) -> list[SearchHit]:
        self.requests.append(request)
        if self.raises is not None:
            raise self.raises
        return self.hits


@pytest.fixture
def engines(monkeypatch):
    """Install a stub search engine and a stub fetch engine as the settings' choice."""

    def install(finder: FinderStub, fetcher: FetchStub | None = None) -> None:
        monkeypatch.setitem(registry.search_engines._engines, finder.code, finder)
        monkeypatch.setattr(settings, "search_engine", lambda: finder.code)
        fetcher = fetcher or FetchStub("fetcher")
        monkeypatch.setitem(registry.fetch_engines._engines, fetcher.code, fetcher)
        monkeypatch.setattr(settings, "fetch_engine", lambda: fetcher.code)
        monkeypatch.setattr(settings, "fetch_engine_fallback", lambda: NO_FALLBACK)
        monkeypatch.setattr(settings, "fetch_engine_zones", lambda: ())
        monkeypatch.setattr(settings, "fetch_engine_fallback_zones", lambda: ())

    return install
