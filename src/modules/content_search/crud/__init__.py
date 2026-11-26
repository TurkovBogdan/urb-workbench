"""CRUD of ``content_search``: a file per entity, mirroring ``models/``."""

from src.modules.content_search.crud import page, query, query_result

__all__ = ["page", "query", "query_result"]
