"""Case-insensitive substring — compared in Python, never in SQL.

SQLite's ``lower()`` and ``ILIKE`` fold ASCII only: a capitalised Cyrillic query would not find
the same word in lower case there, yet would on PostgreSQL — one and the same search would answer
differently on the two providers. Chats, models and prompts number in hundreds at most, so
filtering in the application costs nothing next to that difference.
"""

from __future__ import annotations


def text_hit(query: str, *fields: str | None) -> bool:
    """Whether any field holds ``query``, case aside."""
    needle = query.casefold()
    return any(field and needle in field.casefold() for field in fields)


__all__ = ["text_hit"]
