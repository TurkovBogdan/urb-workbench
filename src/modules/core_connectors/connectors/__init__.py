"""Connectors: what exists in this installation — a folder per external service.

The registry holds classes. The built-in ones are registered when this package is imported: they
belong to the module itself, and their set depends neither on the application build nor on the
database — so the registry is complete in a script and in a test, not only inside a running
application. Another module registers its connectors from its ``configure()`` (or later — the
registry is dynamic). Registering the same pair (class, owner) again is a no-op, so a re-import and
a rebuild of the application are safe.
"""

from src.modules.core_connectors.connectors.base import Connector, HttpConnector
from src.modules.core_connectors.connectors.firecrawl import FirecrawlConnector
from src.modules.core_connectors.connectors.groups import (
    CONNECTOR_GROUPS,
    ConnectorGroup,
    groups,
)
from src.modules.core_connectors.connectors.openrouter import OpenRouterConnector
from src.modules.core_connectors.connectors.passport import (
    BalanceMetric,
    ConnectorBalance,
    ConnectorCheck,
    ConnectorPassport,
)
from src.modules.core_connectors.connectors.registry import (
    ConnectorsRegistry,
    connectors_registry,
)
from src.modules.core_connectors.connectors.simple_web_scraper import SimpleWebScraperConnector
from src.modules.core_connectors.connectors.tavily import TavilyConnector
from src.modules.core_connectors.connectors.xai import XaiConnector

BUILTIN_CONNECTORS: tuple[type[Connector], ...] = (
    TavilyConnector,
    FirecrawlConnector,
    XaiConnector,
    OpenRouterConnector,
    SimpleWebScraperConnector,
)


OWNER = "core_connectors"


def register_builtin_connectors(owner: str = OWNER) -> None:
    """Register the built-in connectors on behalf of the owner module (idempotent)."""
    for connector in BUILTIN_CONNECTORS:
        connectors_registry.register(connector, owner=owner)


register_builtin_connectors()


__all__ = [
    "Connector",
    "HttpConnector",
    "ConnectorPassport",
    "ConnectorBalance",
    "BalanceMetric",
    "ConnectorCheck",
    "ConnectorGroup",
    "CONNECTOR_GROUPS",
    "groups",
    "ConnectorsRegistry",
    "connectors_registry",
    "BUILTIN_CONNECTORS",
    "OWNER",
    "register_builtin_connectors",
    "TavilyConnector",
    "FirecrawlConnector",
    "XaiConnector",
    "OpenRouterConnector",
    "SimpleWebScraperConnector",
]
