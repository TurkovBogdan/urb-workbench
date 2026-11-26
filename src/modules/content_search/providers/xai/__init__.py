"""The Grok (xAI) engine. The import registers it for search only."""

from src.modules.content_search.providers.registry import search_engines
from src.modules.content_search.providers.xai.client import XaiSearchEngine

search_engines.register(XaiSearchEngine())

__all__ = ["XaiSearchEngine"]
