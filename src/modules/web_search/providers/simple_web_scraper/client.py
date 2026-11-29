"""SimpleWebScraper over its ``core_connectors`` connector — fetching only.

The daemon scrapes a batch of up to ``pages_per_request`` urls through the connection the route
chose (directly, through a VPN). A page is judged by the daemon's ``outcome`` and the page's own
``target_status``, not by whether ``content`` came back: on a bot wall the content is the wall.
The outcomes map to the vocabulary in ``_code``: ``ok`` and ``redirected`` bring the material;
``not_found`` stays ``not_found``; ``access_denied`` is ``access_denied`` on 401 and 403,
``rate_limited`` on 429 and ``blocked`` otherwise; ``upstream_error`` goes by the page's status;
``upstream_down`` is ``upstream_down``, or ``unsupported`` for a direct PDF the browser does not
render, told apart by its url; ``empty`` and ``timeout`` keep their names; anything else — an
``internal`` failure of the worker or an outcome a newer daemon added — is ``engine_error``.

A retried batch loads its pages until the network is idle and with a larger load budget — the
daemon's own advice for ``timeout`` and ``empty`` (its ``docs/api.md``, the outcome table). For the
same reason an empty page of the first round earns a retry here, while elsewhere empty is final.
"""

from __future__ import annotations

from typing import Any, ClassVar, cast
from urllib.parse import urlsplit

from src.modules.web_search.constants import (
    ACCESS_DENIED,
    BLOCKED,
    EMPTY,
    ENGINE_ERROR,
    NOT_FOUND,
    RATE_LIMITED,
    TIMEOUT,
    UNSUPPORTED,
    UPSTREAM_DOWN,
    UPSTREAM_ERROR,
)
from src.modules.web_search.providers.base import Failure, FetchEngine, FetchOutcome
from src.modules.web_search.providers.errors import http_status, no_answer, status_failure
from src.modules.core_connectors.connectors.simple_web_scraper import (
    SimpleWebScraperConnector,
    SimpleWebScraperScrapBatchParams,
)
from src.modules.core_connectors.service import open_connector

# The outcomes whose ``content`` is the page itself; anything else is no material.
_SUCCESS_OUTCOMES = frozenset({"ok", "redirected"})
_DOCUMENT_SUFFIXES = (".pdf",)
# Four times the daemon's default of 5 s, within its ceiling of 60: a hanging page then costs about
# 45 s, and a wave of the retry task still fits the daemon's 180 s per call.
RETRY_LOAD_SECONDS = 20


class SimpleWebScraperEngine(FetchEngine):
    code: ClassVar[str] = "simple_web_scraper"
    pages_per_request: ClassVar[int] = 10

    async def fetch_pages(
        self, urls: list[str], *, access: int | None = None, retry: int = 0
    ) -> dict[str, FetchOutcome]:
        connector = cast(SimpleWebScraperConnector, await open_connector(self.code, access=access))
        data = await connector.scrap_batch(batch_params(urls, retry=retry))
        outcomes = {url: no_answer() for url in urls}
        for item in data.get("results") or []:
            if item.get("url") in outcomes:
                outcomes[item["url"]] = outcome_of(item)
        return outcomes

    def retryable(self, error: str, retry: int) -> bool:
        return error == EMPTY and retry == 0


def batch_params(urls: list[str], *, retry: int) -> SimpleWebScraperScrapBatchParams:
    """The daemon's options for a batch: its defaults on the first round, a patient load after."""
    if retry == 0:
        return SimpleWebScraperScrapBatchParams(urls=urls)
    return SimpleWebScraperScrapBatchParams(urls=urls, use_idle=True, timeout=RETRY_LOAD_SECONDS)


def outcome_of(item: dict[str, Any]) -> FetchOutcome:
    """The outcome of one item of the daemon's answer."""
    outcome = item.get("outcome")
    if outcome in _SUCCESS_OUTCOMES:
        content = item.get("content")
        if content and content.strip():
            return FetchOutcome(content=content)
        return FetchOutcome(failure=Failure(EMPTY, None, f"outcome {outcome} without content"))
    status = http_status(item.get("target_status"))
    text = f"outcome {outcome}" + (f", target HTTP {status}" if status is not None else "")
    return FetchOutcome(failure=Failure(_code(outcome, status, item.get("url") or ""), status, text))


def _code(outcome: object, status: int | None, url: str) -> str:
    if outcome == "not_found":
        return NOT_FOUND
    if outcome == "access_denied":
        if status in (401, 403):
            return ACCESS_DENIED
        if status == 429:
            return RATE_LIMITED
        return BLOCKED
    if outcome == "upstream_error":
        failure = status_failure(status)
        return failure.code if failure is not None else UPSTREAM_ERROR
    if outcome == "upstream_down":
        return UNSUPPORTED if urlsplit(url).path.lower().endswith(_DOCUMENT_SUFFIXES) else UPSTREAM_DOWN
    if outcome == "empty":
        return EMPTY
    if outcome == "timeout":
        return TIMEOUT
    # ``internal`` — the url failed inside the worker; an outcome a newer daemon added.
    return ENGINE_ERROR


__all__ = ["RETRY_LOAD_SECONDS", "SimpleWebScraperEngine", "batch_params", "outcome_of"]
