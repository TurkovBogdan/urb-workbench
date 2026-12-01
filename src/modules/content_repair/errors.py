"""Refusals of the ``content_repair`` API — the codes the interface translates
(``features/content_repair/locales``, branch ``error``); the text is the English fallback."""

from __future__ import annotations

# The run is not this process's current one: another run took its place, or the server restarted.
RUN_NOT_FOUND = "content_repair.run.not_found"
# A piece named a kind the run does not walk.
KIND_NOT_FOUND = "content_repair.kind.not_found"
# The copy of the installation could not be taken, so the run did not start.
BACKUP_REFUSED = "content_repair.backup.refused"

__all__ = ["BACKUP_REFUSED", "KIND_NOT_FOUND", "RUN_NOT_FOUND"]
