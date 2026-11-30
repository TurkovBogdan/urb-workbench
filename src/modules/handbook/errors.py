"""Refusal codes of the handbook HTTP layer and of the handbook file service.

The interface looks the code ``handbook.<entity>.<reason>`` up in its dictionary
(``web/src/features/handbook/locales`` → ``handbook.error.<entity>.<reason>``); the response text
is the English fallback. A broken tree rule carries no code: its text names the rule and the
numbers, and that is what the person needs to see.
"""

from __future__ import annotations

HANDBOOK_NOT_FOUND = "handbook.handbook.not_found"
HANDBOOK_DELETED = "handbook.handbook.deleted"
HANDBOOK_NOT_DELETED = "handbook.handbook.not_deleted"
PAGE_NOT_FOUND = "handbook.page.not_found"
PAGE_DELETED = "handbook.page.deleted"
PAGE_NOT_DELETED = "handbook.page.not_deleted"
PAGE_HAS_CHILDREN = "handbook.page.has_children"
MOUNT_NOT_FOUND = "handbook.mount.not_found"
FILE_NOT_FOUND = "handbook.file.not_found"
"""The file is not in this page."""
FILE_ALREADY_ATTACHED = "handbook.file.already_attached"
"""The file is in the page already — a file is in a page once."""
FILE_HOLDER_IS_HANDBOOK = "handbook.file.holder_is_handbook"
"""A ``HANDBOOK@`` code of a handbook, not of a page: files are attached to pages only."""
FILE_NOT_STORED = "handbook.file.not_stored"
"""No file under this code in the storage."""
FILE_FOREIGN_STORE = "handbook.file.foreign_store"
"""The stored file lies in a store other than the one handbook files are served from."""
FILE_CONTROL_CHARACTER = "handbook.file.control_character"
"""A file's title or description holds a control character (``params.field`` names which)."""


class HandbookRuleError(ValueError):
    """A refusal with a machine-readable name, for the surfaces to translate.

    A ``ValueError`` like every other refusal of the module, so a handler catching those catches
    this one too; the code rides next to the English text, and ``params`` — what the surface needs
    to word it or act on it (the file a page holds already).
    """

    def __init__(self, code: str, message: str, *, params: dict[str, str | int] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.params = params or {}


__all__ = [
    "FILE_ALREADY_ATTACHED",
    "FILE_CONTROL_CHARACTER",
    "FILE_FOREIGN_STORE",
    "FILE_HOLDER_IS_HANDBOOK",
    "FILE_NOT_FOUND",
    "FILE_NOT_STORED",
    "HANDBOOK_DELETED",
    "HANDBOOK_NOT_DELETED",
    "HANDBOOK_NOT_FOUND",
    "HandbookRuleError",
    "MOUNT_NOT_FOUND",
    "PAGE_DELETED",
    "PAGE_HAS_CHILDREN",
    "PAGE_NOT_DELETED",
    "PAGE_NOT_FOUND",
]
