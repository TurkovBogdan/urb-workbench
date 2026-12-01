"""Refusals of the ``data_migration`` API — the codes the interface translates
(``features/data_migration/locales``, branch ``error``); the text is the English fallback. An upload
that is gone or too large keeps the transfer's codes (``transfer_upload_not_found``,
``transfer_archive_too_large``): the file is taken in by ``core_transfer``'s upload area."""

from __future__ import annotations

# The run is not this process's current one: another run took its place, the server restarted, or
# a piece failed and ended it.
RUN_NOT_FOUND = "data_migration.run.not_found"
# The copy of the installation could not be taken, so the import did not start.
BACKUP_REFUSED = "data_migration.backup.refused"

# The archive refused before the first write — the steps of FORMAT.md, then the rows.
# Not a zip, or its first entry is not the stored media type of a snapshot.
ARCHIVE_NOT_SNAPSHOT = "data_migration.archive.not_snapshot"
# The file opens with a snapshot's first entry, and the zip does not read: cut short — a download
# or a copy that broke off loses the directory at the end — or damaged.
ARCHIVE_DAMAGED = "data_migration.archive.damaged"
# The manifest cannot be read, or lacks what the import reads: a table, a column, a field.
ARCHIVE_MANIFEST_INVALID = "data_migration.archive.manifest_invalid"
ARCHIVE_FOREIGN_FORMAT = "data_migration.archive.foreign_format"
ARCHIVE_NEWER_FORMAT = "data_migration.archive.newer_format"
# The entries are not the ones the inventory lists — one missing, one extra, one twice.
ARCHIVE_INVENTORY_MISMATCH = "data_migration.archive.inventory_mismatch"
# An entry's size or sha256 is not the inventory's, or it is not UTF-8 text.
ARCHIVE_ENTRY_DAMAGED = "data_migration.archive.entry_damaged"
# A text holds U+0000: PostgreSQL stores none, so no text here may.
ARCHIVE_TEXT_INVALID = "data_migration.archive.text_invalid"
# The archive would unpack to more than the import reads.
ARCHIVE_TOO_LARGE = "data_migration.archive.too_large"
# A table holds another number of rows than its manifest says.
ARCHIVE_ROWS_MISMATCH = "data_migration.archive.rows_mismatch"
# A line of a chunk is not a JSON object.
ARCHIVE_ROW_UNREADABLE = "data_migration.archive.row_unreadable"
# A value of a row does not fit what the import writes it into.
ARCHIVE_ROW_INVALID = "data_migration.archive.row_invalid"
# A row names a parent the archive does not hold.
ARCHIVE_REFERENCE_BROKEN = "data_migration.archive.reference_broken"
# Two rows of a table would land under one code here.
ARCHIVE_CODE_COLLISION = "data_migration.archive.code_collision"

__all__ = [
    "ARCHIVE_CODE_COLLISION",
    "ARCHIVE_DAMAGED",
    "ARCHIVE_ENTRY_DAMAGED",
    "ARCHIVE_FOREIGN_FORMAT",
    "ARCHIVE_INVENTORY_MISMATCH",
    "ARCHIVE_MANIFEST_INVALID",
    "ARCHIVE_NEWER_FORMAT",
    "ARCHIVE_NOT_SNAPSHOT",
    "ARCHIVE_REFERENCE_BROKEN",
    "ARCHIVE_ROWS_MISMATCH",
    "ARCHIVE_ROW_INVALID",
    "ARCHIVE_ROW_UNREADABLE",
    "ARCHIVE_TEXT_INVALID",
    "ARCHIVE_TOO_LARGE",
    "BACKUP_REFUSED",
    "RUN_NOT_FOUND",
]
