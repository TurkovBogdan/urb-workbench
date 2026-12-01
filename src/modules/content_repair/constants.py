"""Constants of the ``content_repair`` module: the content version, the size of a piece, the code
lengths a reference is read by."""

from __future__ import annotations

# The module's name — the key of its state — and the one place that names its log channel.
MODULE_NAME = "content_repair"
LOG_CHANNEL = "content_repair"

# The version of the installation's content, kept in the module's state (``core_modules_state``):
# 1 until a run has walked every text, 2 after. Nothing decides by it yet — the page runs a check
# whenever the person asks.
CONTENT_VERSION_KEY = "content_version"
CONTENT_VERSION_INITIAL = 1
CONTENT_VERSION_REPAIRED = 2

# How many rows one piece walks. A title and a description are cheap; a document of up to 64K, a
# research body without a cap or a downloaded page are not, and a piece must end well inside the
# client's wait. The page sends the size the plan names; ``PIECE_ROWS_MAX`` caps what it may ask.
PIECE_ROWS_SHORT = 200
PIECE_ROWS_LONG = 50
PIECE_ROWS_MAX = 500

# A code is ten hex characters in every module. urb-research gave its codes 22 — the core's default
# hash length — and such a code is read by its first ten (``words.resolve``); a hex run of any other
# length past ten is a code with text stuck to it.
CODE_LEN = 10
LONG_CODE_LEN = 22

# A run is named by a random code: only the page that started it goes on with it.
RUN_CODE_LEN = 10

__all__ = [
    "CODE_LEN",
    "CONTENT_VERSION_INITIAL",
    "CONTENT_VERSION_KEY",
    "CONTENT_VERSION_REPAIRED",
    "LOG_CHANNEL",
    "LONG_CODE_LEN",
    "MODULE_NAME",
    "PIECE_ROWS_LONG",
    "PIECE_ROWS_MAX",
    "PIECE_ROWS_SHORT",
    "RUN_CODE_LEN",
]
