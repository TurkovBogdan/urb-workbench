"""The simple-web-scraper connector: a thin client to the daemon + the request parameter models."""

from src.modules.core_connectors.connectors.simple_web_scraper.connector import (
    SimpleWebScraperConnector,
)
from src.modules.core_connectors.connectors.simple_web_scraper.params import (
    SimpleWebScraperScrapBatchParams,
)

__all__ = [
    "SimpleWebScraperConnector",
    "SimpleWebScraperScrapBatchParams",
]
