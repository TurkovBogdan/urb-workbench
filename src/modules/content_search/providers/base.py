"""The two roles of an engine over the connectors of ``core_connectors``.

- ``SearchEngine`` — ``search(request)`` → the links found, ranked, with what the engine said of
  each (``SearchHit``); no page texts. Tavily, Firecrawl, Grok (xAI).
- ``FetchEngine`` — ``fetch_pages(urls, access=…, retry=…)`` → an outcome per url: the text, or
  why there is none (``FetchOutcome``). A batch of up to ``pages_per_request`` urls through the
  connection the route chose; ``retry`` — the round of the batch, 0 for the first pass, so an engine
  may load a retried page another way. Tavily, Firecrawl, SimpleWebScraper.

An engine's ``code`` is its connector's code: the key, the address and whether it is switched on
live in the access record. ``available()`` asks ``core_connectors`` whether the record is ready,
without the network. One provider may play both roles and register in both registries.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar

from src.modules.content_search.providers.request import SearchRequest
from src.modules.core_connectors.service import access_available


@dataclass(frozen=True)
class Failure:
    """Why an attempt brought no material: a code of the vocabulary, the HTTP status of whoever
    refused, the reason in words."""

    code: str
    status: int | None = None
    text: str | None = None


@dataclass(frozen=True)
class FetchOutcome:
    """The outcome of fetching one url: the text, or the failure."""

    content: str | None = None
    failure: Failure | None = None


@dataclass(frozen=True)
class SearchHit:
    """One link a search engine found: its place, its score and what it says of the page."""

    url: str
    rank: int
    title: str | None = None
    score: float | None = None
    summary: str | None = None
    meta: dict[str, Any] | None = field(default=None)


class SearchEngine(ABC):
    """A search engine: the links for a query, without the pages' texts."""

    code: ClassVar[str]

    async def available(self, access: int | None = None) -> bool:
        """Whether the access record is ready: it exists, is switched on and filled in."""
        return await access_available(self.code, access=access)

    @abstractmethod
    async def search(self, request: SearchRequest) -> list[SearchHit]:
        """The links found for ``request``, by rank from 1."""


class FetchEngine(ABC):
    """A fetch engine: the texts of pages by their urls."""

    code: ClassVar[str]
    # How many urls the engine takes in one request.
    pages_per_request: ClassVar[int] = 1

    async def available(self, access: int | None = None) -> bool:
        """Whether connection ``access`` (``None`` — the default one) is ready to work."""
        return await access_available(self.code, access=access)

    @abstractmethod
    async def fetch_pages(
        self, urls: list[str], *, access: int | None = None, retry: int = 0
    ) -> dict[str, FetchOutcome]:
        """An outcome for every url given, through connection ``access``, in round ``retry``."""

    def retryable(self, error: str, retry: int) -> bool:
        """Whether a page this engine failed with ``error`` in round ``retry`` earns another round,
        beyond the module's temporary errors (``RETRY_ERRORS``)."""
        return False


__all__ = ["Failure", "FetchEngine", "FetchOutcome", "SearchEngine", "SearchHit"]
