"""The Tavily engine. The import registers it for search and for fetching."""

from src.modules.content_search.providers.registry import fetch_engines, search_engines
from src.modules.content_search.providers.tavily.client import TavilyEngine

_tavily = TavilyEngine()
search_engines.register(_tavily)
fetch_engines.register(_tavily)

__all__ = ["TavilyEngine"]
