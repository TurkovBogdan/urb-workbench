"""Grok (xAI) as a search engine over its ``core_connectors`` connector — search only.

xAI has no search endpoint: a «search» is a ``responses()`` inference with the server-side
``web_search`` tool and a strict structured output. The model ranks what it found and returns the
links with a summary, a reason and a relevance — which raw citations do not give. But the model
prints the urls itself, so only the links the search actually visited are kept: the ``links[]``
urls are checked against ``web_search_call.action.sources``. Domains: ``include_domains`` →
``allowed_domains`` (up to 5), otherwise ``exclude_domains`` → ``excluded_domains``; xAI web
search has no ``time_range``.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar, cast

from src.modules.content_search.providers.base import SearchEngine, SearchHit
from src.modules.content_search.providers.request import SearchRequest
from src.modules.core_connectors.connectors.xai import (
    GROK_FLAGSHIP,
    XaiConnector,
    XaiResponsesParams,
    XaiWebSearchFilters,
    XaiWebSearchTool,
    json_schema_text,
)
from src.modules.core_connectors.service import open_connector

_MAX_DOMAIN_FILTERS = 5

AGENT_INSTRUCTION = (
    "You are a research assistant. Find the most relevant sources on the web for the user's "
    "query (official documentation, authoritative articles, analyses). Return only links, "
    "sorted by relevance, highest first; never invent a URL — take it from the search. For each "
    "link give a summary — what the page says in the context of the query, in 2–3 sentences — "
    "and a reason why it is relevant."
)

LINKS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "links": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "title": {"type": "string"},
                    "summary": {"type": "string"},
                    "reason": {"type": "string"},
                    "relevance": {"type": "number"},
                },
                "required": ["url", "title", "summary", "reason", "relevance"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["links"],
    "additionalProperties": False,
}


class XaiSearchEngine(SearchEngine):
    code: ClassVar[str] = "xai"

    async def search(self, request: SearchRequest) -> list[SearchHit]:
        params = XaiResponsesParams(
            model=GROK_FLAGSHIP,
            instructions=AGENT_INSTRUCTION,
            input=request.query,
            tools=[XaiWebSearchTool(filters=_domain_filters(request))],
            text=json_schema_text("relevant_links", LINKS_SCHEMA),
        )
        connector = cast(XaiConnector, await open_connector(self.code))
        data = await connector.responses(params)
        grounded = grounded_links(parsed_links(data), searched_urls(data))
        return [
            SearchHit(
                url=link["url"],
                rank=rank,
                title=link.get("title"),
                score=link.get("relevance"),
                summary=link.get("summary"),
                meta={"reason": link.get("reason")},
            )
            for rank, link in enumerate(grounded[: request.max_results], 1)
        ]


def _domain_filters(request: SearchRequest) -> XaiWebSearchFilters | None:
    """``allowed_domains`` by the include list OR ``excluded_domains``; xAI takes one of the two."""
    if request.include_domains:
        return XaiWebSearchFilters(allowed_domains=list(request.include_domains)[:_MAX_DOMAIN_FILTERS])
    if request.exclude_domains:
        return XaiWebSearchFilters(excluded_domains=list(request.exclude_domains)[:_MAX_DOMAIN_FILTERS])
    return None


def _norm_url(url: str | None) -> str:
    return (url or "").rstrip("/").lower()


def parsed_links(data: dict[str, Any]) -> list[dict[str, Any]]:
    """The ``links`` of the final message's strict JSON; empty when it does not parse."""
    for item in reversed(data.get("output") or []):
        if item.get("type") != "message":
            continue
        for block in item.get("content") or []:
            text = block.get("text")
            if not text:
                continue
            try:
                links = json.loads(text).get("links") or []
            except (json.JSONDecodeError, AttributeError):
                return []
            return [link for link in links if isinstance(link, dict) and link.get("url")]
    return []


def searched_urls(data: dict[str, Any]) -> set[str]:
    """The urls the search actually visited (``web_search_call.action.sources``), normalised."""
    searched: set[str] = set()
    for item in data.get("output") or []:
        if item.get("type") != "web_search_call":
            continue
        for source in (item.get("action") or {}).get("sources") or []:
            url = source if isinstance(source, str) else source.get("url")
            searched.add(_norm_url(url))
    return searched


def grounded_links(links: list[dict[str, Any]], searched: set[str]) -> list[dict[str, Any]]:
    """Only the links a real search met, in the model's order."""
    return [link for link in links if _norm_url(link.get("url")) in searched]


__all__ = ["XaiSearchEngine", "grounded_links", "parsed_links", "searched_urls"]
