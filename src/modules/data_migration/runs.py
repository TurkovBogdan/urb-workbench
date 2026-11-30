"""A run: the archive checked, the copy taken, then the tables written piece by piece as the page
asks for them.

**The page leads the run**, as on the error repair page: no runner in the application does one-off
work and shows how it goes, so the page sends the pieces itself, the next after the answer to the
last. A person who leaves the page stops the run after the current piece.

**The run lives in the process.** Its archive, its map of pages and the cursor of every table are
kept in memory under its code; one run at a time — a new one takes the place of the last, and the
last one's next piece is told it is gone, as after a restart or a failed piece. The server picks
the table of each piece: the tables go in the order of their dependencies (``tables.TABLES``), and
a piece of a later table would find nothing to hang on.

**Starting again is safe.** A new run walks every table from its first row: what landed before is
here and is skipped — a code taken, a pair held, a page found by its url — so a stopped import is
finished by the next run, and a finished one changes nothing. The map of pages is rebuilt on the
way, from the pages found.

**Before the first write** the archive is checked whole and the installation copied (``back_up``,
taken while the application runs). A refused archive is removed with its upload; a refused copy
starts nothing. The upload is removed when the run is over.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from src.core.backup import MADE_BY_MANUAL, back_up
from src.core.config import get_config
from src.core.loggers import get_logger
from src.core.utils.hashing import random_hash
from src.modules.core_transfer.uploads import StoredUpload, UploadArea
from src.modules.data_migration.archive import ArchiveRefused, Snapshot, SnapshotReader, verify
from src.modules.data_migration.constants import (
    LOG_CHANNEL,
    MODULE_NAME,
    PIECE_TEXT_BYTES,
    RUN_CODE_LEN,
    SNAPSHOT_EXTENSION,
)
from src.modules.data_migration.tables import TABLES, Context, Row, Table, check_rows

_LOG = get_logger(LOG_CHANNEL)

# The archive waits for its run in a temporary folder of the module, past the file storage: it is
# no file of the installation, and the storage takes nothing over 128 MB.
UPLOADS = UploadArea(MODULE_NAME, SNAPSHOT_EXTENSION)


class RunNotFoundError(LookupError):
    """No run under the code: another one took its place, the server restarted, or a piece of it
    failed."""


@dataclass
class TableProgress:
    """Where a run is in one table: its cursor, and what became of the rows it took. ``held`` — a
    row the cursor gave and the last piece left for the next: its text would not fit the piece."""

    table: Table
    total: int
    rows: Iterator[Row] | None = None
    held: Row | None = None
    processed: int = 0
    added: int = 0
    skipped: int = 0
    missing: int = 0
    dangling: int = 0

    @property
    def done(self) -> bool:
        return self.processed >= self.total


@dataclass(frozen=True)
class Piece:
    """What one piece did — the counts of ``tables.Landed``. ``done`` — its table is walked;
    ``finished`` — the whole run is; ``table`` ``None`` — the run had nothing left."""

    table: str | None
    processed: int
    added: int
    skipped: int
    missing: int
    dangling: int
    done: bool
    finished: bool


@dataclass
class Run:
    """A run under way: the copy taken before it, its upload and archive, where it is in each
    table; the lock lets one piece at a time move the cursors."""

    code: str
    backup: Path
    upload: StoredUpload
    snapshot: Snapshot
    context: Context
    tables: list[TableProgress]
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    finished: bool = False


_current: Run | None = None


def checked_snapshot(path: Path) -> Snapshot:
    """The archive checked whole before the first write: as a container (``archive.verify``) and
    row by row (``tables.check_rows``). ``ArchiveRefused`` names the first fault."""
    snapshot = verify(path)
    reader = SnapshotReader(path)
    try:
        check_rows(reader, snapshot)
    finally:
        reader.close()
    return snapshot


async def run_start(upload_id: str) -> Run:
    """Check the uploaded archive, take the copy, make the run the current one.

    ``TransferError`` — no such upload; ``ArchiveRefused`` — the archive is not taken, and its
    upload is removed; ``BackupRefused`` — no copy, and no run.
    """
    global _current
    upload = UPLOADS.get(upload_id)
    try:
        snapshot = await asyncio.to_thread(checked_snapshot, upload.path)
    except ArchiveRefused as refusal:
        UPLOADS.drop(upload_id)
        _LOG.warning("data migration: %s refused — %s", upload.file_name, refusal)
        raise
    backup = await asyncio.to_thread(back_up, get_config(), made_by=MADE_BY_MANUAL)
    run = Run(
        code=random_hash(RUN_CODE_LEN).upper(),
        backup=backup.target,
        upload=upload,
        snapshot=snapshot,
        context=Context(reader=SnapshotReader(upload.path), snapshot=snapshot),
        tables=[
            TableProgress(table=table, total=snapshot.tables[table.name].rows) for table in TABLES
        ],
    )
    previous, _current = _current, run
    if previous is not None:
        await _retire(previous)
    _LOG.info(
        "data migration %s: %s (archive %s of %s), the copy is %s, %d rows in %d tables",
        run.code,
        upload.file_name,
        snapshot.archive_id,
        snapshot.install_id,
        backup.target,
        sum(progress.total for progress in run.tables),
        len(run.tables),
    )
    return run


def run_get(code: str) -> Run:
    if _current is None or _current.code != code:
        raise RunNotFoundError(code)
    return _current


async def run_piece(code: str) -> Piece:
    """Write the next rows of the first table not walked yet."""
    run = run_get(code)
    async with run.lock:
        # The run may have been replaced while this piece waited for the one before it.
        if _current is not run:
            raise RunNotFoundError(code)
        progress = next((progress for progress in run.tables if not progress.done), None)
        if progress is None:
            _finish(run)
            return Piece(
                table=None,
                processed=0,
                added=0,
                skipped=0,
                missing=0,
                dangling=0,
                done=True,
                finished=True,
            )
        try:
            rows = await asyncio.to_thread(_next_rows, run, progress)
            landed = await progress.table.land(run.context, rows)
        except BaseException:
            # The rows were taken from the cursor and not written: the run cannot go on from here,
            # and the next one walks the tables again.
            _forget(run)
            raise
        progress.processed += len(rows)
        progress.added += landed.added
        progress.skipped += landed.skipped
        progress.missing += landed.missing
        progress.dangling += landed.dangling
        if not rows:
            # The chunks ran out before the count — the check makes it impossible; a cursor that
            # gave nothing must not be asked again.
            progress.processed = progress.total
        if progress.done:
            _log_table(run, progress)
        if all(progress.done for progress in run.tables):
            _finish(run)
        return Piece(
            table=progress.table.name,
            processed=len(rows),
            added=landed.added,
            skipped=landed.skipped,
            missing=landed.missing,
            dangling=landed.dangling,
            done=progress.done,
            finished=run.finished,
        )


def _next_rows(run: Run, progress: TableProgress) -> list[Row]:
    """The next rows of the table: up to its piece's count, and only as many texts as a piece may
    hold — the row that would overflow it waits for the next piece; a piece takes one row at least."""
    listed = run.snapshot.tables[progress.table.name]
    if progress.rows is None:
        progress.rows = run.context.reader.rows(listed)
    rows: list[Row] = []
    text_bytes = 0
    while len(rows) < progress.table.piece_rows:
        row, progress.held = progress.held, None
        if row is None:
            row = next(progress.rows, None)
        if row is None:
            break
        size = run.context.reader.text_size(listed, row["code"]) if "code" in row else 0
        if rows and text_bytes + size > PIECE_TEXT_BYTES:
            progress.held = row
            break
        rows.append(row)
        text_bytes += size
    return rows


def _forget(run: Run) -> None:
    global _current
    if _current is run:
        _current = None
    run.context.reader.close()


async def _retire(run: Run) -> None:
    """Close a replaced run's archive once the piece it has in flight is over."""
    async with run.lock:
        run.context.reader.close()


def _finish(run: Run) -> None:
    if run.finished:
        return
    run.finished = True
    run.context.reader.close()
    UPLOADS.drop(run.upload.upload_id)
    _LOG.info(
        "data migration %s: finished — %d rows added, %d skipped, %d missing, %d dangling; "
        "the upload is removed",
        run.code,
        sum(progress.added for progress in run.tables),
        sum(progress.skipped for progress in run.tables),
        sum(progress.missing for progress in run.tables),
        sum(progress.dangling for progress in run.tables),
    )


def _log_table(run: Run, progress: TableProgress) -> None:
    _LOG.info(
        "data migration %s: %s — %d rows: %d added, %d skipped, %d missing, %d dangling",
        run.code,
        progress.table.name,
        progress.processed,
        progress.added,
        progress.skipped,
        progress.missing,
        progress.dangling,
    )


__all__ = [
    "UPLOADS",
    "Piece",
    "Run",
    "RunNotFoundError",
    "TableProgress",
    "checked_snapshot",
    "run_get",
    "run_piece",
    "run_start",
]
