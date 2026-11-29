"""Content field of a task note: its ``body``, the document itself.

The row and the rule that a deleted note takes no edits are the ``tasks`` module's
(``tasks/rules.py``). ``title`` and ``description`` are not content — ``task_note_update`` sets them
whole.
"""

from __future__ import annotations

from src.modules.tasks.models.note import TasksNote
from src.modules.tasks.rules import NOTE_BODY_LIMIT, note_accepts_edits
from src.modules.workbench.content.task_owned import McpTaskOwnedContentHandler
from src.modules.workbench.entities.tasks import NoteFence


class McpTaskNoteBodyHandler(NoteFence, McpTaskOwnedContentHandler):
    model = TasksNote
    field = "body"
    limit = NOTE_BODY_LIMIT
    what = "the task note body"
    overflow_hint = "A document past this size is two documents: split it with task_note_add."

    def check(self, row, task, code: str) -> None:
        super().check(row, task, code)
        if not note_accepts_edits(row):
            raise ValueError(f"{code} is deleted — a person restores it, then it can be edited.")


__all__ = ["McpTaskNoteBodyHandler"]
