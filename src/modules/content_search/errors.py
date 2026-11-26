"""Refusal codes of the ``content_search`` HTTP layer.

The interface looks the code ``content_search.<entity>.<reason>`` up in its dictionary
(``content_search.error.<entity>.<reason>``); the response text is the English fallback.
"""

from __future__ import annotations

QUERY_NOT_FOUND = "content_search.query.not_found"
PAGE_NOT_FOUND = "content_search.page.not_found"
PAGE_BUSY = "content_search.page.busy"
ENGINE_UNKNOWN = "content_search.engine.unknown"
ROUTE_NOT_READY = "content_search.route.not_ready"

__all__ = ["ENGINE_UNKNOWN", "PAGE_BUSY", "PAGE_NOT_FOUND", "QUERY_NOT_FOUND", "ROUTE_NOT_READY"]
