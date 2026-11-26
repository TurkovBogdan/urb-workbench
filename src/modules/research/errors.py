"""Refusals of the ``research`` module that have a name.

The interface looks the code ``research.<entity>.<reason>`` up in its dictionary
(``research.error.<entity>.<reason>``) and words it in the person's language; the text is the
English fallback, and the one an agent reads. The CRUD raises ``ResearchRuleError`` with the code
— the rule holds for every surface that writes — and the HTTP layer turns its reason into a
status: ``not_found`` — 404, ``deleted`` / ``not_deleted`` — 409, the rest — 400.
"""

from __future__ import annotations

GROUP_NOT_FOUND = "research.group.not_found"
GROUP_DELETED = "research.group.deleted"
GROUP_NOT_DELETED = "research.group.not_deleted"
GROUP_MOVE_TARGET_REQUIRED = "research.group.move_target_required"
"""``researches=move`` without ``move_to``: there is nowhere to move them."""
GROUP_MOVE_TARGET_SELF = "research.group.move_target_self"
"""``move_to`` names the group being deleted."""
RESEARCH_NOT_FOUND = "research.research.not_found"
RESEARCH_DELETED = "research.research.deleted"
RESEARCH_NOT_DELETED = "research.research.not_deleted"
AREA_NOT_FOUND = "research.area.not_found"
AREA_DELETED = "research.area.deleted"
AREA_NOT_DELETED = "research.area.not_deleted"
NOTE_NOT_FOUND = "research.note.not_found"
NOTE_DELETED = "research.note.deleted"
NOTE_NOT_DELETED = "research.note.not_deleted"
QUERY_NOT_FOUND = "research.query.not_found"
QUERY_DELETED = "research.query.deleted"
QUERY_NOT_DELETED = "research.query.not_deleted"
SOURCE_NOT_FOUND = "research.source.not_found"
SOURCE_STATUS_UNKNOWN = "research.source.status_unknown"
"""A status filter outside ``DOC_STATUSES`` — a typo would otherwise read as «nothing left»."""
SOURCE_NO_CONTENT = "research.source.no_content"
"""A review of a source whose page has no text: there is nothing to judge it by."""
ROUTE_NOT_READY = "research.route.not_ready"
"""No fetch route of content_search can work: the refetch is refused before the network."""
FIELD_TOO_LONG = "research.field.too_long"
"""A text longer than its column: refused with the numbers, never cut."""
FIELD_CONTROL_CHARACTER = "research.field.control_character"
"""A control character in a text (``src.core.utils.text``) — U+0000 above all, which PostgreSQL
cannot store."""


class ResearchRuleError(ValueError):
    """A refusal of a module rule with a machine-readable name.

    A ``ValueError`` on purpose: a caller that only needs the text — the agent surface — catches
    one type for every refusal. ``params`` carry what a surface needs to word it: the code of the
    entity at fault, prefixed, as the interface holds it.
    """

    def __init__(self, code: str, message: str, *, params: dict[str, str | int] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.params = params or {}


__all__ = [
    "AREA_DELETED",
    "AREA_NOT_DELETED",
    "AREA_NOT_FOUND",
    "FIELD_CONTROL_CHARACTER",
    "FIELD_TOO_LONG",
    "GROUP_DELETED",
    "GROUP_MOVE_TARGET_REQUIRED",
    "GROUP_MOVE_TARGET_SELF",
    "GROUP_NOT_DELETED",
    "GROUP_NOT_FOUND",
    "NOTE_DELETED",
    "NOTE_NOT_DELETED",
    "NOTE_NOT_FOUND",
    "QUERY_DELETED",
    "QUERY_NOT_DELETED",
    "QUERY_NOT_FOUND",
    "RESEARCH_DELETED",
    "RESEARCH_NOT_DELETED",
    "RESEARCH_NOT_FOUND",
    "ROUTE_NOT_READY",
    "ResearchRuleError",
    "SOURCE_NOT_FOUND",
    "SOURCE_NO_CONTENT",
    "SOURCE_STATUS_UNKNOWN",
]
