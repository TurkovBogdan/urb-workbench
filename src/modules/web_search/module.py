"""The ``web_search`` module — searching the web for links and fetching the pages as markdown.

**Level 1**: depends on the core and the platform modules only (``core_connectors`` for the keys
and addresses of the engines, ``core_lookup`` for the previews of its codes) and refers to no
application module. Research builds on it and calls it through ``service.py``; the module knows
nothing of research.

Two roles of an engine: a search engine finds links (Tavily, Firecrawl, Grok), a fetch engine
brings a page's text (Tavily, Firecrawl, SimpleWebScraper) through a route — the engine with one
of its connections, a primary and a fallback with domain zones. Five tables, built by the
``wsm_*`` migrations on portable types; not bound to workspaces — runs and pages are shared by
the whole installation.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from fastapi import FastAPI

from src.core.config import Config
from src.core.module import Module
from src.core.scheduler.registry import get_registry
from src.modules.core_lookup import LookupType, register_type
from src.modules.web_search import models  # noqa: F401 — registers the tables in Base.metadata
from src.modules.web_search.api import router
from src.modules.web_search.constants import LEGACY_CODE_PREFIXES, PAGE_CODE_PREFIX, SEARCH_CODE_PREFIX
from src.modules.web_search.lookup import page_preview, search_preview
from src.modules.web_search.settings import SCHEMA
from src.modules.web_search.tasks.reaper_task import ReaperTask
from src.modules.web_search.tasks.retry_task import RetryTask

_HERE = Path(__file__).resolve().parent


def _retired_words(prefix: str) -> tuple[str, ...]:
    return tuple(word for word, current in LEGACY_CODE_PREFIXES.items() if current == prefix)


LOOKUP_TYPES = (
    LookupType(SEARCH_CODE_PREFIX, search_preview, aliases=_retired_words(SEARCH_CODE_PREFIX)),
    LookupType(PAGE_CODE_PREFIX, page_preview, aliases=_retired_words(PAGE_CODE_PREFIX)),
)
SCHEDULED_TASKS = (ReaperTask, RetryTask)


class WebSearchModule(Module):
    name: ClassVar[str] = "web_search"
    description: ClassVar[str] = (
        "Web search: finds links with search engines and fetches the pages as markdown "
        "through a primary and a fallback route."
    )
    settings_schema = SCHEMA
    migrations_dir = _HERE / "migrations" / "versions"
    internal_router = router
    internal_router_prefix = "/web-search"

    def configure(self, app: FastAPI, config: Config) -> None:
        """Register the codes in the lookup, the reaper that closes what a stopped process left
        half-way and the retry task that fetches again the pages waiting after a temporary
        failure."""
        for kind in LOOKUP_TYPES:
            register_type(kind)
        for task in SCHEDULED_TASKS:
            if get_registry().get(task.MODULE, task.CODE) is None:
                task.register()


__all__ = ["LOOKUP_TYPES", "SCHEDULED_TASKS", "WebSearchModule"]
