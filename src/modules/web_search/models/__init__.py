"""ORM models of ``web_search``. The import registers the tables in ``Base.metadata``."""

from src.modules.web_search.models.page import WebSearchPage
from src.modules.web_search.models.page_body import WebSearchPageBody
from src.modules.web_search.models.page_fetch import WebSearchPageFetch
from src.modules.web_search.models.result import WebSearchResult
from src.modules.web_search.models.search import WebSearch

__all__ = [
    "WebSearch",
    "WebSearchPage",
    "WebSearchPageBody",
    "WebSearchPageFetch",
    "WebSearchResult",
]
