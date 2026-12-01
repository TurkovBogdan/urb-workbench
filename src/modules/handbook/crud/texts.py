"""The texts of the module's rows written as given — the content repair's write.

Rewriting the codes a text quotes (``content_repair``) moves data, it does not edit it: the rules of
editing — a deleted handbook or page is closed, a title is never empty, a service caps a field —
do not hold here, and the repair comes here where the module's own update refuses. What does hold
is the column: a text longer than it is refused, because PostgreSQL would refuse the row and
SQLite would keep it silently.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.core.database import write_scope
from src.modules.handbook.models import Handbook, HandbookFile, HandbookPage

# The text columns of each table — what a person or the agent writes there; never a code, a
# segment of a path or a colour. The content repair walks exactly these.
TEXT_COLUMNS: dict[type, tuple[str, ...]] = {
    Handbook: ("title", "description", "body"),
    HandbookPage: ("title", "description", "body"),
    HandbookFile: ("title", "description"),
}


def _checked(model: type, texts: Mapping[str, str]) -> None:
    """Refuse anything but the table's text columns within their width — before any write."""
    columns = TEXT_COLUMNS.get(model, ())
    for field, text in texts.items():
        if field not in columns:
            raise ValueError(
                f"{model.__name__}.{field} is not a text column of the handbook module."
            )
        width = model.__table__.columns[field].type.length
        if width is not None and len(text) > width:
            raise ValueError(
                f"{model.__tablename__}.{field} takes {width} characters, the text has {len(text)}."
            )


async def texts_put(model: type, key: str | tuple[str, ...], texts: Mapping[str, str]) -> bool:
    """Write ``texts`` into the row of ``model`` under ``key`` — a deleted row too.

    ``key`` is the primary key: a code, or ``(page_code, file_code)`` for a file of a page.
    ``False`` — no such row.
    """
    _checked(model, texts)
    async with write_scope() as s:
        row = await s.get(model, key)
        if row is None:
            return False
        for field, text in texts.items():
            setattr(row, field, text)
    return True


__all__ = ["TEXT_COLUMNS", "texts_put"]
