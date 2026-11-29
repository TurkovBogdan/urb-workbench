"""CRUD of ``web_search``: a file per table, mirroring ``models/``; the writes that touch a page,
its text and its fetch log together — ``fetching``; what every write shares — ``writing``."""

from src.modules.web_search.crud import fetching, page, page_body, page_fetch, result, search

__all__ = ["fetching", "page", "page_body", "page_fetch", "result", "search"]
