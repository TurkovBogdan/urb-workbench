"""The surface of ``web_search`` for the other modules: what they may call, read and join.

A module above (research and its agent's server) takes the web search from here and from nowhere
else in the package: a run and its results, a refetch and the size of its piece, the text of a
page, its last attempt and when the retry task takes it again, the paths of the interface's pages,
the codes. The models are here for the joins a consumer makes over its soft references —
``search_code`` and ``page_code`` — in its own queries; it reads them and never writes them. The
content repair rewrites the codes a run's query and a page's title and text quote through
``search_query_put`` and ``page_texts_put``.

``tests/apps/test_python_layer_boundaries.py`` holds the rule: outside the package only this module
and the package itself (for the module class) are imported.
"""

from __future__ import annotations

from datetime import datetime

from src.modules.web_search import settings
from src.modules.web_search.constants import (
    PAGE_CODE_PREFIX,
    REFETCH_CHUNK_MAX,
    SEARCH_CODE_PREFIX,
    STATUS_DONE,
)
from src.modules.web_search.crud.page import page_texts_put
from src.modules.web_search.crud.page_body import page_body_get, page_body_get_many
from src.modules.web_search.crud.page_fetch import page_fetch_last_by_page_codes
from src.modules.web_search.crud.result import result_list_by_search
from src.modules.web_search.crud.search import search_list_by_codes, search_query_put
from src.modules.web_search.errors import FetchRouteUnavailableError, UnknownEngineError
from src.modules.web_search.lookup import page_path, search_path
from src.modules.web_search.models import (
    WebSearch,
    WebSearchPage,
    WebSearchPageBody,
    WebSearchPageFetch,
    WebSearchResult,
)
from src.modules.web_search.services.fetching import refetch, refetch_chunk_size
from src.modules.web_search.services.retry import next_retry_at
from src.modules.web_search.services.search import search


def page_retry_at(page: WebSearchPage, last_attempt: WebSearchPageFetch | None) -> datetime | None:
    """When the retry task fetches a page without material again by itself; ``None`` — it will
    not: the page does not wait, or its failed round earns no other within the module's budget."""
    return next_retry_at(page, last_attempt, budget=settings.fetch_retries())


__all__ = [
    "PAGE_CODE_PREFIX",
    "REFETCH_CHUNK_MAX",
    "SEARCH_CODE_PREFIX",
    "STATUS_DONE",
    "FetchRouteUnavailableError",
    "UnknownEngineError",
    "WebSearch",
    "WebSearchPage",
    "WebSearchPageBody",
    "WebSearchPageFetch",
    "WebSearchResult",
    "page_body_get",
    "page_body_get_many",
    "page_fetch_last_by_page_codes",
    "page_path",
    "page_retry_at",
    "page_texts_put",
    "refetch",
    "refetch_chunk_size",
    "result_list_by_search",
    "search",
    "search_list_by_codes",
    "search_path",
    "search_query_put",
]
