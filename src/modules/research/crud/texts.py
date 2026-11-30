"""The texts of the module's rows written as given — the content repair's write.

Rewriting the codes a text quotes (``content_repair``) moves data, it does not edit it: the rules of
editing — a deleted research is closed, a field takes no control character, a service caps a
field — do not hold here, and the repair comes here where the module's own update refuses or has
no update at all (a search's query, a source's summary and note). What does hold is the column: a
text longer than it is refused, because PostgreSQL would refuse the row and SQLite would keep it
silently.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.core.database import write_scope
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)

# The text columns of each table — what a person, the agent or a search wrote there; never a
# code, a kind, a status or a colour. The content repair walks exactly these.
TEXT_COLUMNS: dict[type, tuple[str, ...]] = {
    ResearchGroup: ("title", "description"),
    Research: ("title", "description", "body"),
    ResearchArea: ("title", "description", "objective", "scope", "expectations", "body"),
    ResearchSourceQuery: ("query",),
    ResearchSourceDocument: ("summary", "note"),
    ResearchNote: ("title", "description", "body"),
}


def _checked(model: type, texts: Mapping[str, str]) -> None:
    """Refuse anything but the table's text columns within their width — before any write."""
    columns = TEXT_COLUMNS.get(model, ())
    for field, text in texts.items():
        if field not in columns:
            raise ValueError(
                f"{model.__name__}.{field} is not a text column of the research module."
            )
        width = model.__table__.columns[field].type.length
        if width is not None and len(text) > width:
            raise ValueError(
                f"{model.__tablename__}.{field} takes {width} characters, the text has {len(text)}."
            )


async def texts_put(model: type, key: str, texts: Mapping[str, str]) -> bool:
    """Write ``texts`` into the row of ``model`` under the code ``key`` — a deleted row too.
    ``False`` — no such row."""
    _checked(model, texts)
    async with write_scope() as s:
        row = await s.get(model, key)
        if row is None:
            return False
        for field, text in texts.items():
            setattr(row, field, text)
    return True


__all__ = ["TEXT_COLUMNS", "texts_put"]
