"""What a search asks for, whatever the engine: each engine reads the fields it understands.

``query`` goes to ``content_search_query.query``; the rest — ``max_results``, the domains, the
freshness — to ``content_search_query.params`` (``to_params``), only what is set.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SearchRequest:
    query: str
    max_results: int
    include_domains: tuple[str, ...] = ()
    exclude_domains: tuple[str, ...] = ()
    # day | week | month | year — where the engine supports it.
    time_range: str | None = None

    def to_params(self) -> dict[str, Any]:
        params: dict[str, Any] = {"max_results": self.max_results}
        if self.include_domains:
            params["include_domains"] = list(self.include_domains)
        if self.exclude_domains:
            params["exclude_domains"] = list(self.exclude_domains)
        if self.time_range:
            params["time_range"] = self.time_range
        return params


__all__ = ["SearchRequest"]
