"""A run: the copy first, the map and the plan next, then the pieces the page sends one by one.

**The page leads the run.** No runner in the application does one-off work and shows how it goes,
so the page sends the pieces itself, the next after the answer to the last — as the refetch of a
research's sources does. A person who leaves the page stops the run after the current piece.

**The run lives in the process.** Its map, its plan and the cursor of every kind are kept in memory
under its code; one run at a time — a new one takes the place of the last, and the last one's next
piece is told it is gone, as after a restart. The cursor is the server's: a piece names its kind and
its size, and the rows come after the last one taken, so «the run is over» means every row of every
kind was walked. Then, and only then, the content version becomes 2. Starting again is safe: a
rewritten reference carries a current word and a ten-character code, which the next run keeps.

**The copy comes first.** ``back_up`` takes the database and the stored files while the
application runs; without the copy there is no run.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path

from src.core.backup import MADE_BY_MANUAL, back_up
from src.core.config import get_config
from src.core.loggers import get_logger
from src.core.module_state import module_store
from src.core.utils.hashing import random_hash
from src.modules.content_repair.code_map import CodeMap, build_code_map
from src.modules.content_repair.constants import (
    CONTENT_VERSION_INITIAL,
    CONTENT_VERSION_KEY,
    CONTENT_VERSION_REPAIRED,
    LOG_CHANNEL,
    MODULE_NAME,
    RUN_CODE_LEN,
)
from src.modules.content_repair.crud.texts import TextRow, text_count, text_piece, text_row
from src.modules.content_repair.kinds import KINDS, Key, TextKind, Written, column_width
from src.modules.content_repair.references import reference_pattern, rewrite
from src.modules.content_repair.words import OLD_WORDS, resolve
from src.modules.core_lookup import registered_types

_LOG = get_logger(LOG_CHANNEL)


class RunNotFoundError(LookupError):
    """No run under the code: another one took its place, or the server restarted."""


class UnknownKindError(LookupError):
    """The piece names a kind the run does not walk."""


@dataclass
class KindProgress:
    """Where a run is in one kind: its cursor and what it has done there."""

    kind: TextKind
    total: int
    after: Key | None = None
    processed: int = 0
    fixed: int = 0
    done: bool = False


@dataclass(frozen=True)
class SkippedText:
    """A text whose rewritten form does not fit its column — left as it was."""

    kind: str
    codes: tuple[str, ...]
    field: str
    references: int
    length: int
    limit: int


@dataclass(frozen=True)
class Piece:
    """What one piece did: rows walked, references rewritten, texts left as they were."""

    kind: str
    processed: int
    fixed: int
    skipped: tuple[SkippedText, ...]
    written: dict[Written, int]
    done: bool
    finished: bool


@dataclass
class Run:
    """A run under way: the copy taken before it, its map of codes, the words it reads, and where
    it is in each kind; the lock lets one piece at a time move the cursors."""

    code: str
    backup: Path
    code_map: CodeMap
    references: re.Pattern[str]
    kinds: dict[str, KindProgress]
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    finished: bool = False


_current: Run | None = None


async def content_version() -> int:
    """The version of the installation's content: 1 until a run finishes, 2 after."""
    return await module_store(MODULE_NAME).get(CONTENT_VERSION_KEY, CONTENT_VERSION_INITIAL)


async def kind_totals() -> dict[str, int]:
    """How many rows each kind holds — deleted ones too."""
    return {kind.key: await text_count(kind) for kind in KINDS}


def references_read() -> re.Pattern[str]:
    """The references a run reads: the old words, and every word the installation answers for —
    a current word's long code is shortened too. The lookup's registry fills from the modules'
    ``configure()``, after this file is imported, so it is asked when a run starts."""
    words = [old.word for old in OLD_WORDS] + [kind.prefix for kind in registered_types()]
    return reference_pattern(words)


async def run_start() -> Run:
    """Take the copy, build the map and the plan, and make the run the current one.

    ``BackupRefused`` — no copy, and no run.
    """
    global _current
    backup = await asyncio.to_thread(back_up, get_config(), made_by=MADE_BY_MANUAL)
    code_map = await build_code_map()
    totals = await kind_totals()
    run = Run(
        code=random_hash(RUN_CODE_LEN).upper(),
        backup=backup.target,
        code_map=code_map,
        references=references_read(),
        kinds={kind.key: KindProgress(kind=kind, total=totals[kind.key]) for kind in KINDS},
    )
    _current = run
    _LOG.info(
        "content repair %s: the copy is %s, %d rows in %d kinds",
        run.code,
        backup.target,
        sum(totals.values()),
        len(totals),
    )
    return run


def run_get(code: str) -> Run:
    if _current is None or _current.code != code:
        raise RunNotFoundError(code)
    return _current


async def run_piece(code: str, kind_key: str, *, limit: int) -> Piece:
    """Walk the next ``limit`` rows of the kind and rewrite the old references they quote."""
    run = run_get(code)
    progress = run.kinds.get(kind_key)
    if progress is None:
        raise UnknownKindError(kind_key)
    async with run.lock:
        if progress.done:
            return Piece(kind_key, 0, 0, (), {}, done=True, finished=run.finished)
        rows = await text_piece(progress.kind, after=progress.after, limit=limit)
        fixed, skipped, written = await _repair(run, progress.kind, rows)
        progress.processed += len(rows)
        progress.fixed += fixed
        if rows:
            progress.after = rows[-1].key
        progress.done = len(rows) < limit
        if progress.done and not run.finished and all(p.done for p in run.kinds.values()):
            await _finish(run)
        return Piece(
            kind_key,
            len(rows),
            fixed,
            tuple(skipped),
            written,
            done=progress.done,
            finished=run.finished,
        )


async def _repair(
    run: Run, kind: TextKind, rows: list[TextRow]
) -> tuple[int, list[SkippedText], dict[Written, int]]:
    fixed = 0
    skipped: list[SkippedText] = []
    written: dict[Written, int] = {}
    for row in rows:
        first_look = _rewritten(run, kind, row)
        if not first_look.texts:
            skipped.extend(first_look.skipped)
            continue
        # The piece was read before its rows are written one by one: the row is read again right
        # before its own write, so an edit made meanwhile is rewritten, not overwritten.
        fresh = await text_row(kind, row.key)
        if fresh is None:
            written[Written.GONE] = written.get(Written.GONE, 0) + 1
            continue
        current = _rewritten(run, kind, fresh)
        skipped.extend(current.skipped)
        if not current.texts:
            continue
        outcome = await kind.write(row.key, current.texts)
        written[outcome] = written.get(outcome, 0) + 1
        if outcome is not Written.GONE:
            fixed += current.references
    for text in skipped:
        _LOG.warning(
            "content repair %s: %s %s.%s left as it was — %d characters after the rewrite, the "
            "column takes %d",
            run.code,
            "/".join(text.codes),
            text.kind,
            text.field,
            text.length,
            text.limit,
        )
    return fixed, skipped, written


@dataclass(frozen=True)
class _Rewrite:
    """A row's texts that change, how many references they rewrite, and the texts that would not
    fit their column."""

    texts: dict[str, str]
    references: int
    skipped: list[SkippedText]


def _rewritten(run: Run, kind: TextKind, row: TextRow) -> _Rewrite:
    def resolver(word: str, code: str) -> str | None:
        return resolve(word, code, home=kind.module, code_map=run.code_map)

    texts: dict[str, str] = {}
    references = 0
    skipped: list[SkippedText] = []
    for column in kind.columns:
        text = row.texts[column.key]
        if not text:
            continue
        new_text, count = rewrite(text, run.references, resolver)
        if count == 0:
            continue
        width = column_width(column)
        if width is not None and len(new_text) > width:
            codes = _codes(kind, row.key)
            skipped.append(SkippedText(kind.key, codes, column.key, count, len(new_text), width))
            continue
        texts[column.key] = new_text
        references += count
    return _Rewrite(texts, references, skipped)


def _codes(kind: TextKind, key: Key) -> tuple[str, ...]:
    """The row named by its codes: ``TASK@…``, or ``TASK@…`` and ``FILE@…`` for a file of a task."""
    return tuple(f"{word}@{code}" for word, code in zip(kind.key_words, key, strict=True))


async def _finish(run: Run) -> None:
    await module_store(MODULE_NAME).set(CONTENT_VERSION_KEY, CONTENT_VERSION_REPAIRED)
    run.finished = True
    _LOG.info(
        "content repair %s: finished — %d references rewritten, the content version is %d",
        run.code,
        sum(progress.fixed for progress in run.kinds.values()),
        CONTENT_VERSION_REPAIRED,
    )


__all__ = [
    "KindProgress",
    "Piece",
    "Run",
    "RunNotFoundError",
    "SkippedText",
    "UnknownKindError",
    "content_version",
    "kind_totals",
    "references_read",
    "run_get",
    "run_piece",
    "run_start",
]
