"""Constants of the ``data_migration`` module: the snapshot format it reads, the bounds it reads it
within, the size of a piece."""

from __future__ import annotations

# The module's name — the folder of its uploads — and the one place that names its log channel.
MODULE_NAME = "data_migration"
LOG_CHANNEL = "data_migration"

# The urb-research snapshot (FORMAT.md of urb-research): the file is told by its first entry, not by
# its extension; a newer version may change what an entry means and is not read.
SNAPSHOT_EXTENSION = ".urbk"
SNAPSHOT_MEDIA_TYPE = "application/vnd.uroboros.research-snapshot+zip"
SNAPSHOT_FORMAT = "uroboros.research.snapshot"
SNAPSHOT_FORMAT_VERSION = 1
MIMETYPE_ENTRY = "mimetype"
MANIFEST_ENTRY = "manifest.json"

# The archive is foreign input: what it may unpack to is bounded before anything is read whole. A
# chunk stays at 16 MiB unless one row alone is larger, and the largest page material known is a
# few megabytes; the stable export unpacks to 843 MB.
MANIFEST_MAX_BYTES = 64 * 1024 * 1024
ENTRY_MAX_BYTES = 64 * 1024 * 1024
SNAPSHOT_MAX_BYTES = 4 * 1024 * 1024 * 1024
READ_BLOCK_BYTES = 1024 * 1024

# urb-research's statuses of a run and of a page — the snapshot's vocabulary, not this one's.
SNAPSHOT_STATUS_DONE = "done"
SNAPSHOT_STATUS_ERROR = "error"
SNAPSHOT_STATUSES = ("pending", "processing", SNAPSHOT_STATUS_DONE, SNAPSHOT_STATUS_ERROR)

# Every code here is ten hex characters, upper case; urb-research gave its runs and pages 22 and
# its research rows ten, lower case. A code is its first ten, upper case.
CODE_LEN = 10

# A run is named by a random code: only the page that started it goes on with it.
RUN_CODE_LEN = 10

# How many rows one piece writes. A piece of pages carries their material — a few megabytes — and a
# piece of research bodies texts without a cap; the rest are short rows. A piece must end well
# inside the client's wait.
PIECE_ROWS_PAGES = 200
PIECE_ROWS_BODIES = 100
PIECE_ROWS = 1000
# A piece also ends once its text files reach this much — a text may be megabytes, and a piece
# holds its texts at once: a run of large pages makes smaller pieces, never a heavier one. A single
# larger text still goes, alone.
PIECE_TEXT_BYTES = 32 * 1024 * 1024

__all__ = [
    "CODE_LEN",
    "ENTRY_MAX_BYTES",
    "LOG_CHANNEL",
    "MANIFEST_ENTRY",
    "MANIFEST_MAX_BYTES",
    "MIMETYPE_ENTRY",
    "MODULE_NAME",
    "PIECE_ROWS",
    "PIECE_ROWS_BODIES",
    "PIECE_ROWS_PAGES",
    "PIECE_TEXT_BYTES",
    "READ_BLOCK_BYTES",
    "RUN_CODE_LEN",
    "SNAPSHOT_EXTENSION",
    "SNAPSHOT_FORMAT",
    "SNAPSHOT_FORMAT_VERSION",
    "SNAPSHOT_MAX_BYTES",
    "SNAPSHOT_MEDIA_TYPE",
    "SNAPSHOT_STATUSES",
    "SNAPSHOT_STATUS_DONE",
    "SNAPSHOT_STATUS_ERROR",
]
