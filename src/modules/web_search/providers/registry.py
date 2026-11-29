"""The engine registries: one per role — search and fetch.

A provider that plays both roles registers in both. Whether a provider is available is a question
to ``core_connectors`` — whether its record is ready — hence the async ``available_codes``. A code
no engine holds is ``UnknownEngineError``: a wrong argument the caller answers for, told apart from
a ``KeyError`` of a failure.
"""

from __future__ import annotations

import asyncio
from typing import ClassVar, Generic, TypeVar

from src.modules.web_search.errors import UnknownEngineError
from src.modules.web_search.providers.base import FetchEngine, SearchEngine

E = TypeVar("E", SearchEngine, FetchEngine)


class EngineRegistry(Generic[E]):
    """The engines of one role: registration, lookup, availability."""

    role: ClassVar[str]

    def __init__(self) -> None:
        self._engines: dict[str, E] = {}

    def register(self, engine: E) -> E:
        self._engines[engine.code] = engine
        return engine

    def get(self, code: str) -> E:
        engine = self._engines.get(code)
        if engine is None:
            raise UnknownEngineError(f"Unknown {self.role} engine: {code!r}")
        return engine

    def codes(self) -> list[str]:
        """Every registered code, available or not."""
        return sorted(self._engines)

    async def available_codes(self) -> list[str]:
        """The codes whose default access record is ready to work."""
        codes = self.codes()
        ready = await asyncio.gather(*(self._engines[code].available() for code in codes))
        return [code for code, is_ready in zip(codes, ready) if is_ready]


class SearchEngineRegistry(EngineRegistry[SearchEngine]):
    role = "search"


class FetchEngineRegistry(EngineRegistry[FetchEngine]):
    role = "fetch"


search_engines = SearchEngineRegistry()
fetch_engines = FetchEngineRegistry()


__all__ = [
    "EngineRegistry",
    "FetchEngineRegistry",
    "SearchEngineRegistry",
    "fetch_engines",
    "search_engines",
]
