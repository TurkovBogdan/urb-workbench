"""The module's runtime settings (``core_modules_settings``), edited on the «Modules» page.

Two functions of the outside web, each with its own choice:

- ``search_engine`` — the search engine (Tavily, Firecrawl, Grok) that finds the links; its options
  are the registry's search engines under their passports' names, so a new engine appears here
  with its registration;
- fetching the pages (Tavily, Firecrawl, SimpleWebScraper; Grok cannot) — the primary route
  ``fetch_engine``, the fallback ``fetch_engine_fallback`` and the domain zones of each. A route is
  an engine with a connection; its options are collected from the connections when the form is
  shown (``services/fetch_routes.py``), so a second scraper connection appears here at once.
  ``fetch_retries`` — how many times a page that failed for a temporary reason is fetched again
  after a pause (``services/retry.py``).

No keys here: they live in the access records of ``core_connectors``. The texts are English; the
interface translates them by ``web_search.setting.<key>``.
"""

from __future__ import annotations

from src.core.settings import ChoiceField, IntField, ListField, StrField, get_module_store
from src.modules.core_connectors.service import passports
from src.modules.web_search.providers import search_engines
from src.modules.web_search.services.fetch_routes import (
    NO_FALLBACK,
    fallback_route_options,
    route_options,
)

MODULE = "web_search"

SEARCH_ENGINE_DEFAULT = "tavily"
FETCH_ENGINE_DEFAULT = "tavily"
DEFAULT_PAGES_DEFAULT = 10
MAX_CONCURRENT_SEARCHES_DEFAULT = 3
FETCH_CONCURRENCY_DEFAULT = 5
FETCH_RETRIES_DEFAULT = 1

_SEARCH = "Search"
_FETCH = "Page fetching"
_ZONES = "Domain zones"
_LIMITS = "Limits"

# A zone is a domain or its tail (``example.com``, ``.ru``, ``.рф``); a blank line is skipped.
_ZONE = StrField(key="zone", label="Zone", max_length=253, pattern=r"[^\s/:@]*")


async def search_engine_options() -> list[tuple[str, str]]:
    """The search engines of the registry under their passports' names — no words to translate,
    as the fetch routes."""
    names = {passport.service: passport.name for passport in passports()}
    return [(code, names.get(code, code)) for code in search_engines.codes()]


SCHEMA = (
    ChoiceField(
        key="search_engine",
        label="Search engine",
        description="Finds the links for a query. The pages themselves are fetched by the primary engine.",
        default_=SEARCH_ENGINE_DEFAULT,
        options_provider=search_engine_options,
        group=_SEARCH,
    ),
    ChoiceField(
        key="fetch_engine",
        label="Primary engine",
        description="Fetches the pages found.",
        default_=FETCH_ENGINE_DEFAULT,
        options_provider=route_options,
        group=_FETCH,
    ),
    ChoiceField(
        key="fetch_engine_fallback",
        label="Fallback engine",
        description=(
            "Fetches what the primary did not: blocked, unavailable and empty pages. "
            "Pages that do not exist (404) are not repeated."
        ),
        default_=NO_FALLBACK,
        options_provider=fallback_route_options,
        group=_FETCH,
    ),
    IntField(
        key="fetch_retries",
        label="Fetch retries",
        description=(
            "How many times a page that failed for a temporary reason — the site or the engine did "
            "not answer, a timeout, a rate limit — is fetched again: the first time after five "
            "minutes, then after a pause twice as long, up to an hour. 0 — never."
        ),
        default_=FETCH_RETRIES_DEFAULT,
        min=0,
        max=5,
        group=_FETCH,
    ),
    ListField(
        key="fetch_engine_zones",
        label="Primary engine only",
        description=(
            "If the primary does not fetch such a page, it does not go to the fallback. "
            "For example: example.com with its subdomains, .org."
        ),
        item=_ZONE,
        group=_ZONES,
    ),
    ListField(
        key="fetch_engine_fallback_zones",
        label="Fallback engine only",
        description=(
            "The primary engine does not touch these domains. Without a fallback the list does "
            "nothing. For example: .ru, .рф, .su."
        ),
        item=_ZONE,
        group=_ZONES,
    ),
    IntField(
        key="default_pages",
        label="Pages per search",
        description="How many links to take from the results when a search sets no number of its own.",
        default_=DEFAULT_PAGES_DEFAULT,
        min=1,
        max=50,
        group=_LIMITS,
    ),
    IntField(
        key="max_concurrent_searches",
        label="Searches at once",
        description="Per search engine. Over this number a search waits for its turn instead of failing.",
        default_=MAX_CONCURRENT_SEARCHES_DEFAULT,
        min=1,
        max=50,
        group=_LIMITS,
    ),
    IntField(
        key="fetch_concurrency",
        label="Fetch requests at once",
        description="Per search. How many pages go into one request depends on the engine.",
        default_=FETCH_CONCURRENCY_DEFAULT,
        min=1,
        max=50,
        group=_LIMITS,
    ),
)


def _setting(field_key: str, fallback):
    """A setting from the store; ``fallback`` while the store is not loaded (a script, a test)."""
    try:
        return getattr(get_module_store(MODULE), field_key)
    except RuntimeError:
        return fallback


def search_engine() -> str:
    return _setting("search_engine", SEARCH_ENGINE_DEFAULT)


def fetch_engine() -> str:
    """The code of the primary fetch route."""
    return _setting("fetch_engine", FETCH_ENGINE_DEFAULT)


def fetch_engine_fallback() -> str:
    """The code of the fallback route; ``NO_FALLBACK`` — there is none."""
    return _setting("fetch_engine_fallback", NO_FALLBACK)


def fetch_retries() -> int:
    """How many automatic retries a page gets after a temporary failure; 0 — none."""
    return _setting("fetch_retries", FETCH_RETRIES_DEFAULT)


def fetch_engine_zones() -> tuple[str, ...]:
    """The zones fetched by the primary route only."""
    return tuple(_setting("fetch_engine_zones", ()))


def fetch_engine_fallback_zones() -> tuple[str, ...]:
    """The zones fetched by the fallback route only."""
    return tuple(_setting("fetch_engine_fallback_zones", ()))


def default_pages() -> int:
    return _setting("default_pages", DEFAULT_PAGES_DEFAULT)


def max_concurrent_searches() -> int:
    """The ceiling of runs of one search engine in ``processing``; over it a run waits."""
    return _setting("max_concurrent_searches", MAX_CONCURRENT_SEARCHES_DEFAULT)


def fetch_concurrency() -> int:
    """How many fetch requests of one run go at once."""
    return _setting("fetch_concurrency", FETCH_CONCURRENCY_DEFAULT)


__all__ = [
    "MODULE",
    "SCHEMA",
    "default_pages",
    "fetch_concurrency",
    "fetch_engine",
    "fetch_engine_fallback",
    "fetch_engine_fallback_zones",
    "fetch_engine_zones",
    "fetch_retries",
    "max_concurrent_searches",
    "search_engine",
    "search_engine_options",
]
