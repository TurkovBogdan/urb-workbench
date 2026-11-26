"""The Firecrawl engine. The import registers it for search and for fetching."""

from src.modules.content_search.providers.firecrawl.client import FirecrawlEngine
from src.modules.content_search.providers.registry import fetch_engines, search_engines

_firecrawl = FirecrawlEngine()
search_engines.register(_firecrawl)
fetch_engines.register(_firecrawl)

__all__ = ["FirecrawlEngine"]
