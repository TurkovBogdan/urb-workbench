"""Tavily request parameter models — one model per method (search/extract/map/crawl).

Each model is a typed set of the request's fields; ``to_payload()`` gives the JSON body, leaving
out the unset (``None``) fields — Tavily applies its own defaults, the connector does not impose
them. The shapes follow docs.tavily.com. Request parameters only; the connector returns the answer
native (the mapping for a domain is the consumer's side).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class _TavilyParams(BaseModel):
    def to_payload(self) -> dict[str, Any]:
        """The request's JSON body: only the fields set explicitly (``None`` ones are left out)."""
        return self.model_dump(exclude_none=True)


class TavilySearchParams(_TavilyParams):
    """Tavily search (``/search``). The ``include_raw_content`` field is deliberately NOT passed
    through: the search returns only links, and the pages' bodies are fetched by a separate stage
    (``/extract``) — one two-stage contract for every search provider (Tavily is not «special»)."""

    query: str
    search_depth: str | None = None  # ultra-fast | fast | basic | advanced
    chunks_per_source: int | None = None  # 1–3, advanced only
    max_results: int | None = None  # 0–20
    topic: str | None = None  # general | news | finance
    time_range: str | None = None  # day/week/month/year (or d/w/m/y)
    start_date: str | None = None  # YYYY-MM-DD
    end_date: str | None = None  # YYYY-MM-DD
    include_answer: bool | str | None = None  # true | basic | advanced
    include_images: bool | None = None
    include_image_descriptions: bool | None = None
    include_favicon: bool | None = None
    include_domains: list[str] | None = None  # up to 300
    exclude_domains: list[str] | None = None  # up to 150
    country: str | None = None  # the country's full name, topic=general only
    auto_parameters: bool | None = None
    exact_match: bool | None = None
    include_usage: bool | None = None
    safe_search: bool | None = None  # Enterprise


class TavilyExtractParams(_TavilyParams):
    urls: list[str]
    query: str | None = None  # the intent for reranking the extracted chunks
    chunks_per_source: int | None = None  # 1–5
    extract_depth: str | None = None  # basic | advanced
    format: str | None = None  # markdown | text
    include_images: bool | None = None
    include_favicon: bool | None = None
    timeout: float | None = None  # 1.0–60.0
    include_usage: bool | None = None


class _TavilyTraversalParams(_TavilyParams):
    """The fields shared by walking a link tree — of ``/map`` and ``/crawl`` (regex filters)."""

    url: str
    instructions: str | None = None  # natural-language crawl instructions (2 credits/10 pages instead of 1)
    max_depth: int | None = None  # 1–5, how far from the root
    max_breadth: int | None = None  # 1–500, links per level
    limit: int | None = None  # links in total before stopping
    select_paths: list[str] | None = None  # path regexes — only the matching ones
    select_domains: list[str] | None = None
    exclude_paths: list[str] | None = None
    exclude_domains: list[str] | None = None
    allow_external: bool | None = None  # include links to external domains
    timeout: float | None = None  # 10–150
    include_usage: bool | None = None


class TavilyMapParams(_TavilyTraversalParams):
    """A site's link map (``/map``): the walk only, no content."""


class TavilyCrawlParams(_TavilyTraversalParams):
    """A site crawl with content (``/crawl``): the walk + extracting the pages' bodies."""

    chunks_per_source: int | None = None  # 1–5
    extract_depth: str | None = None  # basic | advanced
    format: str | None = None  # markdown | text
    include_images: bool | None = None
    include_favicon: bool | None = None


__all__ = [
    "TavilySearchParams",
    "TavilyExtractParams",
    "TavilyMapParams",
    "TavilyCrawlParams",
]
