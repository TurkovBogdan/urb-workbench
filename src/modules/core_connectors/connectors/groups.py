"""The group reference: what an external service is by its nature.

A group answers «what kind of service is this» (a search API, a scraper, a model provider), not
«what do we need it for today»: a vendor's role in a pipeline is often more than one (Firecrawl
both searches and fetches pages) and changes with the settings, while the nature of the service
does not.

The reference is closed and lives in code next to the registry: a group is a way to lay the cards
out on the page, not a user entity. A connector has **one group, and it may be empty** — the
interface folds an unknown or empty code into «Other», so another module with its own group breaks
nothing.

The texts are English literals; the frontend translates them by the code
(``core_connectors.group.<code>``) and shows the literal for a group it does not know — the backend
has no i18n of its own. ``icon`` is a tabler kebab name: the frontend's mirror registry
(``web/src/shared/icons.ts``) turns it into a drawing, because icons get into the bundle only by
explicit imports.

The tuple's order is the order of the groups on the page.
"""

from __future__ import annotations

from pydantic import BaseModel

GROUP_SEARCH = "search"
GROUP_SCRAPING = "scraping"
GROUP_MODELS = "models"


class ConnectorGroup(BaseModel):
    code: str
    name: str
    description: str
    icon: str  # a tabler kebab name from the frontend's mirror registry


CONNECTOR_GROUPS: tuple[ConnectorGroup, ...] = (
    ConnectorGroup(
        code=GROUP_SEARCH,
        name="Search services",
        description="Services that search content by a text query",
        icon="search",
    ),
    ConnectorGroup(
        code=GROUP_SCRAPING,
        name="Fetching page content",
        description="Services that fetch the content of pages",
        icon="sitemap",
    ),
    ConnectorGroup(
        code=GROUP_MODELS,
        name="Models",
        description="LLM providers",
        icon="brain",
    ),
)

_BY_CODE = {group.code: group for group in CONNECTOR_GROUPS}


def groups() -> list[ConnectorGroup]:
    return list(CONNECTOR_GROUPS)


def group(code: str) -> ConnectorGroup | None:
    return _BY_CODE.get(code)


__all__ = [
    "CONNECTOR_GROUPS",
    "GROUP_MODELS",
    "GROUP_SCRAPING",
    "GROUP_SEARCH",
    "ConnectorGroup",
    "group",
    "groups",
]
