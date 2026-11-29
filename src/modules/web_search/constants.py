"""Constants of the ``web_search`` module — codes, statuses, the fetch error vocabulary, sizes.

A single source for the ORM models (``String(n)``, ``CHECK``), the CRUD and the HTTP bodies.
A migration spells the same numbers and lists out as of its date — a revision is a snapshot —
and the schema test holds the two in step.
"""

from __future__ import annotations

from datetime import timedelta

# The one place that names the module's log channel.
LOG_CHANNEL = "web_search"

# The database holds the bare hex code; the type word is added on output and stripped on input
# (``web_search.codes``). The word carries the system: bare ``SEARCH`` and ``PAGE`` belong to no
# system and would be taken by the next one that searches or keeps pages.
SEARCH_CODE_PREFIX = "WEB_SEARCH"
PAGE_CODE_PREFIX = "WEB_PAGE"
# Retired words read as their current ones on input and never given out: a code quoted before the
# rename keeps resolving.
LEGACY_CODE_PREFIXES = {"SEARCH": SEARCH_CODE_PREFIX, "PAGE": PAGE_CODE_PREFIX}
# The width every entity code of the project has: a page code lands in the consumers' tables.
CODE_LEN = 10
# A fresh code is checked against the table, deleted rows included; a collision at 40 bits is
# rare enough that the loop costs nothing, and the bound makes a broken generator fail loudly.
CODE_ATTEMPTS = 8

# One state machine for a search run and for a page: ``pending → processing → done | error``.
STATUS_PENDING = "pending"
STATUS_PROCESSING = "processing"
STATUS_DONE = "done"
STATUS_ERROR = "error"
STATUSES: tuple[str, ...] = (STATUS_PENDING, STATUS_PROCESSING, STATUS_DONE, STATUS_ERROR)

PAGE_TYPE_WEB = "web"
PAGE_TYPES: tuple[str, ...] = (PAGE_TYPE_WEB,)

# ── fetch errors: why an attempt brought no material ─────────────────────────
# The call to the engine failed as a whole: every page of the batch gets the code.
ROUTE_UNAVAILABLE = "route_unavailable"
ENGINE_UNREACHABLE = "engine_unreachable"
ENGINE_TIMEOUT = "engine_timeout"
ENGINE_RATE_LIMITED = "engine_rate_limited"
ENGINE_REJECTED = "engine_rejected"
ENGINE_ERROR = "engine_error"
# The engine answered about this url.
NOT_FOUND = "not_found"
ACCESS_DENIED = "access_denied"
BLOCKED = "blocked"
RATE_LIMITED = "rate_limited"
UPSTREAM_ERROR = "upstream_error"
UPSTREAM_DOWN = "upstream_down"
TIMEOUT = "timeout"
EMPTY = "empty"
UNSUPPORTED = "unsupported"
FETCH_FAILED = "fetch_failed"
TOO_LARGE = "too_large"
# The reaper closed an attempt nobody finished.
ABANDONED = "abandoned"

FETCH_ERRORS: tuple[str, ...] = (
    ROUTE_UNAVAILABLE,
    ENGINE_UNREACHABLE,
    ENGINE_TIMEOUT,
    ENGINE_RATE_LIMITED,
    ENGINE_REJECTED,
    ENGINE_ERROR,
    NOT_FOUND,
    ACCESS_DENIED,
    BLOCKED,
    RATE_LIMITED,
    UPSTREAM_ERROR,
    UPSTREAM_DOWN,
    TIMEOUT,
    EMPTY,
    UNSUPPORTED,
    FETCH_FAILED,
    TOO_LARGE,
    ABANDONED,
)
# The class decides what comes next. A final reason never goes to the fallback route: another
# route will not change it. After a content reason the fallback is allowed; after a temporary
# one both the fallback and a later retry are.
FINAL_ERRORS = frozenset({NOT_FOUND, TOO_LARGE})
CONTENT_ERRORS = frozenset(
    {ENGINE_REJECTED, ACCESS_DENIED, BLOCKED, UPSTREAM_ERROR, EMPTY, UNSUPPORTED, FETCH_FAILED}
)
TEMPORARY_ERRORS = frozenset(
    {
        ROUTE_UNAVAILABLE,
        ENGINE_UNREACHABLE,
        ENGINE_TIMEOUT,
        ENGINE_RATE_LIMITED,
        ENGINE_ERROR,
        RATE_LIMITED,
        UPSTREAM_DOWN,
        TIMEOUT,
        ABANDONED,
    }
)

# ── automatic retries: a page that failed for a reason of the moment waits in ``pending`` ──
# ``route_unavailable`` is retried only when the route never reached the network (no HTTP status):
# a key or a plan the engine refused does not pass with time, a person fixes it.
RETRY_ERRORS = TEMPORARY_ERRORS - {ROUTE_UNAVAILABLE}
# The pause before retry k is ``RETRY_DELAY_BASE × 2^(k−1)``, counted from the failure.
RETRY_DELAY_BASE = timedelta(minutes=5)
RETRY_DELAY_MAX = timedelta(minutes=60)
# Pages one tick of the retry task takes, the oldest first: a wave of SimpleWebScraper with the
# retry's load budget fits the daemon's 180 s per call, so no jitter is needed to spread the queue.
RETRY_WAVE_MAX = 20

# ── column widths ─────────────────────────────────────────────────────────────
ENGINE_MAX = 64
# ``<engine>:<connection id>``.
ROUTE_MAX = 80
STATUS_MAX = 16
TYPE_MAX = 16
# ``text_hash`` — 22 hex.
HASH_LEN = 22
HOST_MAX = 255
TITLE_MAX = 512
ERROR_MAX = 32
ERROR_TEXT_MAX = 1024
# How much of a service's answer goes into ``error_text``.
RESPONSE_EXCERPT_MAX = 500
# A summary of a page in the context of the query; the longer tail is cut in the CRUD.
SUMMARY_MAX = 2048

# ── a search run launched over HTTP ───────────────────────────────────────────
QUERY_MAX = 2000
MAX_RESULTS_MAX = 50

# ── the reaper: how long a status may stand before it counts as abandoned ─────
# A run waits for a slot in ``pending``; a burst of searches makes the queue long, and such a
# run holds no slot, so the term is generous.
SEARCH_PENDING_TTL = timedelta(minutes=60)
# Three times the longest run on record and above every engine's call timeout.
SEARCH_PROCESSING_TTL = timedelta(minutes=15)
PAGE_PROCESSING_TTL = timedelta(minutes=15)

# A run waiting for a slot looks again after a random pause, so a crowd of waiters does not
# wake at once.
SLOT_POLL_MIN_SECONDS = 0.5
SLOT_POLL_MAX_SECONDS = 1.5

# The ceiling of one refetch: a big repair is cut into pieces by whoever ordered it, and a piece
# must fit a person's patience, not the engine's.
REFETCH_CHUNK_MAX = 50

# ── bot walls ─────────────────────────────────────────────────────────────────
# A wall page is short: a long article that merely mentions «captcha» is no wall. The same
# threshold and markers SimpleWebScraper applies to the raw page, plus the walls seen on stable.
BLOCKED_TEXT_MAX = 1500
BLOCKED_MARKERS: tuple[str, ...] = (
    "just a moment",
    "cf-browser-verification",
    "cf-challenge",
    "captcha",
    "access denied",
    "attention required",
    "you've been blocked by network security",
    "enable javascript and cookies to continue",
)


def sql_in(values: tuple[str, ...]) -> str:
    """``('a', 'b')`` → ``"'a', 'b'"`` for a ``CHECK`` constraint."""
    return ", ".join(f"'{value}'" for value in values)


__all__ = [
    "ABANDONED",
    "ACCESS_DENIED",
    "BLOCKED",
    "BLOCKED_MARKERS",
    "BLOCKED_TEXT_MAX",
    "CODE_ATTEMPTS",
    "CODE_LEN",
    "CONTENT_ERRORS",
    "EMPTY",
    "ENGINE_ERROR",
    "ENGINE_MAX",
    "ENGINE_RATE_LIMITED",
    "ENGINE_REJECTED",
    "ENGINE_TIMEOUT",
    "ENGINE_UNREACHABLE",
    "ERROR_MAX",
    "ERROR_TEXT_MAX",
    "FETCH_ERRORS",
    "FETCH_FAILED",
    "FINAL_ERRORS",
    "HASH_LEN",
    "HOST_MAX",
    "LEGACY_CODE_PREFIXES",
    "LOG_CHANNEL",
    "MAX_RESULTS_MAX",
    "NOT_FOUND",
    "PAGE_CODE_PREFIX",
    "PAGE_PROCESSING_TTL",
    "PAGE_TYPES",
    "PAGE_TYPE_WEB",
    "QUERY_MAX",
    "RATE_LIMITED",
    "REFETCH_CHUNK_MAX",
    "RESPONSE_EXCERPT_MAX",
    "RETRY_DELAY_BASE",
    "RETRY_DELAY_MAX",
    "RETRY_ERRORS",
    "RETRY_WAVE_MAX",
    "ROUTE_MAX",
    "ROUTE_UNAVAILABLE",
    "SEARCH_CODE_PREFIX",
    "SEARCH_PENDING_TTL",
    "SEARCH_PROCESSING_TTL",
    "SLOT_POLL_MAX_SECONDS",
    "SLOT_POLL_MIN_SECONDS",
    "STATUSES",
    "STATUS_DONE",
    "STATUS_ERROR",
    "STATUS_MAX",
    "STATUS_PENDING",
    "STATUS_PROCESSING",
    "SUMMARY_MAX",
    "TEMPORARY_ERRORS",
    "TIMEOUT",
    "TITLE_MAX",
    "TOO_LARGE",
    "TYPE_MAX",
    "UNSUPPORTED",
    "UPSTREAM_DOWN",
    "UPSTREAM_ERROR",
    "sql_in",
]
