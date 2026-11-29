"""Refusals of ``web_search``: the codes of its HTTP layer and the exceptions its services raise.

The interface looks the code ``web_search.<entity>.<reason>`` up in its dictionary
(``web_search.error.<entity>.<reason>``); the response text is the English fallback.

The exceptions name what a caller decides by. An unknown engine or route is its own type, so a
``KeyError`` from deep inside a run stays a failure of the run and never reads as a wrong argument.
"""

from __future__ import annotations

SEARCH_NOT_FOUND = "web_search.search.not_found"
PAGE_NOT_FOUND = "web_search.page.not_found"
PAGE_BUSY = "web_search.page.busy"
ENGINE_UNKNOWN = "web_search.engine.unknown"
ROUTE_NOT_READY = "web_search.route.not_ready"

# The reason ``FetchRouteUnavailableError`` carries: the word agents and interfaces already read.
FETCH_ENGINE_DISABLED = "fetch_engine_disabled"


class UnknownEngineError(LookupError):
    """A code names no registered engine, or a route code cannot be read."""


class FetchRouteUnavailableError(RuntimeError):
    """No route of the policy can work: no connection, switched off or not filled in."""

    def __init__(self) -> None:
        super().__init__(FETCH_ENGINE_DISABLED)


__all__ = [
    "ENGINE_UNKNOWN",
    "FETCH_ENGINE_DISABLED",
    "PAGE_BUSY",
    "PAGE_NOT_FOUND",
    "ROUTE_NOT_READY",
    "SEARCH_NOT_FOUND",
    "FetchRouteUnavailableError",
    "UnknownEngineError",
]
