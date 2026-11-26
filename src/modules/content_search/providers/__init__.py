"""The engines of ``content_search``. Importing the packages registers them in the registries."""

from src.modules.content_search.providers import firecrawl as _firecrawl  # noqa: F401
from src.modules.content_search.providers import simple_web_scraper as _simple_web_scraper  # noqa: F401
from src.modules.content_search.providers import tavily as _tavily  # noqa: F401
from src.modules.content_search.providers import xai as _xai  # noqa: F401
from src.modules.content_search.providers.base import (
    Failure,
    FetchEngine,
    FetchOutcome,
    SearchEngine,
    SearchHit,
)
from src.modules.content_search.providers.registry import fetch_engines, search_engines
from src.modules.content_search.providers.request import SearchRequest

__all__ = [
    "Failure",
    "FetchEngine",
    "FetchOutcome",
    "SearchEngine",
    "SearchHit",
    "SearchRequest",
    "fetch_engines",
    "search_engines",
]
