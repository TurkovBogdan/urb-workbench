"""The SimpleWebScraper engine. The import registers it for fetching only."""

from src.modules.content_search.providers.registry import fetch_engines
from src.modules.content_search.providers.simple_web_scraper.client import SimpleWebScraperEngine

fetch_engines.register(SimpleWebScraperEngine())

__all__ = ["SimpleWebScraperEngine"]
