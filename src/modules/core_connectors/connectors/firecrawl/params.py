"""Firecrawl request parameter models — one model per method (scrape/search/map/crawl).

Firecrawl takes its fields in camelCase; the models keep pythonic snake_case + the ``to_camel``
alias generator, and ``to_payload()`` dumps ``by_alias`` (→ camelCase), leaving out the unset
(``None``) fields — Firecrawl applies its own defaults. The shapes follow docs.firecrawl.dev.
``FirecrawlScrapeOptions`` is the scrape fields without ``url``, reused as the nested
``scrape_options`` of search/crawl (``FirecrawlScrapeParams`` = options + url).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _FirecrawlParams(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    def to_payload(self) -> dict[str, Any]:
        """The request's JSON body (camelCase): only the fields set explicitly (``None`` ones are
        left out)."""
        return self.model_dump(by_alias=True, exclude_none=True)


class FirecrawlScrapeOptions(_FirecrawlParams):
    formats: list[str] | None = None  # markdown | html | rawHtml | links | screenshot | json | summary
    only_main_content: bool | None = None  # readability: cuts the menu/header/footer
    include_tags: list[str] | None = None
    exclude_tags: list[str] | None = None
    max_age: int | None = None  # ms: return the cache if it is younger
    wait_for: int | None = None  # ms: a pause before the capture (waiting for JS)
    timeout: int | None = None  # ms: 1000–300000
    mobile: bool | None = None
    parsers: list[Any] | None = None  # processing files (e.g. pdf)
    actions: list[dict[str, Any]] | None = None  # click/type/scroll/wait
    location: dict[str, Any] | None = None  # {country, languages}
    block_ads: bool | None = None
    proxy: str | None = None  # basic | enhanced | auto
    remove_base64_images: bool | None = None
    store_in_cache: bool | None = None


class FirecrawlScrapeParams(FirecrawlScrapeOptions):
    url: str


class FirecrawlSearchParams(_FirecrawlParams):
    query: str  # ≤500 characters
    limit: int | None = None  # 1–100 (per source)
    sources: list[str] | None = None  # web | news | images
    categories: list[str] | None = None  # github | research | pdf
    tbs: str | None = None  # qdr:d/w/m/y or a date range
    location: str | None = None  # geography, e.g. "Germany"
    timeout: int | None = None  # ms: 1000–300000
    ignore_invalid_urls: bool | None = None
    scrape_options: FirecrawlScrapeOptions | None = None  # content inline


class FirecrawlMapParams(_FirecrawlParams):
    url: str
    search: str | None = None  # rank the results by relevance to the query
    sitemap: str | None = None  # skip | include | only
    include_subdomains: bool | None = None
    ignore_query_parameters: bool | None = None
    ignore_cache: bool | None = None
    limit: int | None = None  # up to 100000
    timeout: int | None = None  # ms
    location: dict[str, Any] | None = None


class FirecrawlCrawlParams(_FirecrawlParams):
    url: str
    prompt: str | None = None  # a natural-language prompt → crawl options
    include_paths: list[str] | None = None  # path regexes
    exclude_paths: list[str] | None = None
    max_discovery_depth: int | None = None
    sitemap: str | None = None  # skip | include | only
    ignore_query_parameters: bool | None = None
    regex_on_full_url: bool | None = None
    limit: int | None = None  # up to 10000
    crawl_entire_domain: bool | None = None
    allow_external_links: bool | None = None
    allow_subdomains: bool | None = None
    delay: float | None = None  # seconds between scrapes
    max_concurrency: int | None = None
    scrape_options: FirecrawlScrapeOptions | None = None


__all__ = [
    "FirecrawlScrapeOptions",
    "FirecrawlScrapeParams",
    "FirecrawlSearchParams",
    "FirecrawlMapParams",
    "FirecrawlCrawlParams",
]
