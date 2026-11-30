"""Content field of a handbook page: its ``body``.

The handler serves the whole ``HANDBOOK@`` prefix — a handbook and its page share it. A page's
``body`` is its text; the handbook's own — its root page — holds the rules of working in its area.
Either is written only through a mount that lets the agent write (``entities/handbook.py``); the
check reads the active workspace inside the edit. ``title``, ``description`` and ``segment`` are
not content — ``handbook_update`` sets them.
"""

from __future__ import annotations

from src.modules.handbook.constants import BODY_MAX
from src.modules.handbook.models import Handbook, HandbookPage
from src.modules.workbench import session
from src.modules.workbench.content.base import McpContentHandler
from src.modules.workbench.entities.handbook import HandbookFence, require_writable_handbook


class McpHandbookPageBodyHandler(HandbookFence, McpContentHandler):
    field = "body"
    limit = BODY_MAX
    what = "the page body"
    overflow_hint = "A page past this size is two pages: split it with handbook_add."

    async def load(self, s, bare: str):
        return await s.get(Handbook, bare) or await s.get(HandbookPage, bare)

    async def check_row(self, s, row, code: str) -> None:
        if row.deleted_at is not None:
            raise ValueError(f"{code} is deleted — a person restores it, then it can be edited.")
        handbook_code = row.code if isinstance(row, Handbook) else row.handbook_code
        await require_writable_handbook(handbook_code, await session.require_active())


__all__ = ["McpHandbookPageBodyHandler"]
