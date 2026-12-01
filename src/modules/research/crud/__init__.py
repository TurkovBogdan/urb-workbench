"""CRUD of ``research``: a file per entity, mirroring ``models/``; ``tree`` — what hangs under what
and how one deletion marks a branch; ``common`` — codes, clipping, the caller's transaction."""

from src.modules.research.crud import area, group, note, research, source_document, source_query

__all__ = ["area", "group", "note", "research", "source_document", "source_query"]
