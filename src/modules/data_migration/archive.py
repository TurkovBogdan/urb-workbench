"""A urb-research snapshot (``.urbk``): opened, checked as its FORMAT.md asks, read table by table.

The checks come before the import writes anything, in the order of the format's «Reading an
archive»: the first entry is the stored ``mimetype`` with the snapshot's media type; the manifest
names this format and a version this reader knows; the entries are exactly the inventory, and each
has the size and sha256 it promises and is UTF-8 text — counted as it is read, since a zip header
is the archive's word, not a measurement. The rows are checked by the tables (``tables``).

The archive is foreign input. What it may unpack to is bounded before anything is read whole — the
inventory as a whole, an entry, the manifest — and an entry is read in blocks, so a header lying
about a size costs a block, not the memory. Entry names are looked up in the zip and never become
paths on disk.
"""

from __future__ import annotations

import codecs
import hashlib
import json
import re
import struct
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.modules.data_migration.constants import (
    ENTRY_MAX_BYTES,
    MANIFEST_ENTRY,
    MANIFEST_MAX_BYTES,
    MIMETYPE_ENTRY,
    READ_BLOCK_BYTES,
    SNAPSHOT_FORMAT,
    SNAPSHOT_FORMAT_VERSION,
    SNAPSHOT_MAX_BYTES,
    SNAPSHOT_MEDIA_TYPE,
)
from src.modules.data_migration.errors import (
    ARCHIVE_DAMAGED,
    ARCHIVE_ENTRY_DAMAGED,
    ARCHIVE_FOREIGN_FORMAT,
    ARCHIVE_INVENTORY_MISMATCH,
    ARCHIVE_MANIFEST_INVALID,
    ARCHIVE_NEWER_FORMAT,
    ARCHIVE_NOT_SNAPSHOT,
    ARCHIVE_ROW_UNREADABLE,
    ARCHIVE_TEXT_INVALID,
    ARCHIVE_TOO_LARGE,
)

_SHA256 = re.compile(r"[0-9a-f]{64}")
# How many names a refusal lists: enough to find the fault, not the whole inventory.
_NAMES_SHOWN = 5
# What opening or reading a damaged or unusual zip raises: a bad CRC or header, a cut or corrupt
# stream, a name flagged UTF-8 that is not, an encrypted entry, a compression the library lacks.
_UNREADABLE = (
    zipfile.BadZipFile,
    zlib.error,
    OSError,
    EOFError,
    ValueError,
    RuntimeError,
    NotImplementedError,
)
# PostgreSQL stores no U+0000 in a text, SQLite does: a text holding one would land on one provider
# and stop the import half-way on the other.
_NUL = b"\x00"
# The local header every zip entry starts with (APPNOTE 4.3.7): signature, version needed, flags,
# compression method, time, date, CRC-32, compressed and uncompressed size, name and extra lengths.
_LOCAL_HEADER = struct.Struct("<4sHHHHHIIIHH")
_LOCAL_SIGNATURE = b"PK\x03\x04"
_ENCRYPTED_FLAG = 0x1


class ArchiveRefused(Exception):
    """The archive is not one the import takes; ``code`` and ``params`` say why."""

    def __init__(self, code: str, message: str, params: Mapping[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.params = dict(params or {})


@dataclass(frozen=True)
class SnapshotTable:
    """A table as the manifest lists it; ``columns`` — each column and whether it takes NULL."""

    name: str
    rows: int
    columns: Mapping[str, bool]
    text_column: str | None
    text_directory: str | None
    chunks: tuple[str, ...]


@dataclass(frozen=True)
class Snapshot:
    """What the manifest says of the archive and its tables."""

    archive_id: str
    file_name: str
    created_at: str
    install_id: str
    app_version: str
    tables: Mapping[str, SnapshotTable]


def verify(path: Path) -> Snapshot:
    """The archive checked as a container — its type, its manifest, its inventory, every entry's
    size, sha256 and encoding; ``ArchiveRefused`` names the first fault."""
    archive = _opened(path)
    with archive:
        manifest = _manifest(archive)
        snapshot = _snapshot(manifest)
        _check_inventory(archive, manifest, snapshot)
    return snapshot


class SnapshotReader:
    """The rows and texts of a checked snapshot, one chunk and one text at a time."""

    def __init__(self, path: Path) -> None:
        self._archive = zipfile.ZipFile(path)
        # Checked against the inventory before the reader is made, so the sizes are measured ones.
        self._sizes = {entry.filename: entry.file_size for entry in self._archive.infolist()}

    def rows(self, table: SnapshotTable) -> Iterator[dict[str, Any]]:
        """The rows of a table in their order, chunk after chunk."""
        for chunk in table.chunks:
            text = self._archive.read(chunk).decode("utf-8")
            # Material carries U+2028, U+2029 and U+0085, which ``splitlines`` would take for line
            # ends: a row is cut on ``\n`` alone.
            for number, line in enumerate(text.split("\n"), start=1):
                if line:
                    yield _row(line, table=table.name, chunk=chunk, number=number)

    def texts(self, table: SnapshotTable, codes: Sequence[str]) -> dict[str, str]:
        """The text files of these rows that the archive holds, by code; a row without one is not
        in the answer."""
        found: dict[str, str] = {}
        for code in codes:
            entry = _text_entry(table, code)
            if entry in self._sizes:
                found[code] = self._archive.read(entry).decode("utf-8")
        return found

    def text_size(self, table: SnapshotTable, code: str) -> int:
        """How many bytes the text file of a row holds; 0 — it has none."""
        if table.text_column is None:
            return 0
        return self._sizes.get(_text_entry(table, code), 0)

    def close(self) -> None:
        self._archive.close()


def _text_entry(table: SnapshotTable, code: str) -> str:
    return f"{table.text_directory}/{code}.md"


def _not_json(constant: str) -> Any:
    raise ValueError(f"{constant} is no JSON value")


def _row(line: str, *, table: str, chunk: str, number: int) -> dict[str, Any]:
    """The row a line of a chunk holds; ``number`` — the line's, from 1. ``NaN`` and ``Infinity``,
    which Python's reader takes and JSON has not, make the line unreadable: PostgreSQL would refuse
    them in a JSON column."""
    where = {"table": table, "chunk": chunk, "line": number}
    try:
        row = json.loads(line, parse_constant=_not_json)
    except (ValueError, RecursionError) as error:
        raise ArchiveRefused(
            ARCHIVE_ROW_UNREADABLE, f"{chunk}, line {number}: not JSON ({error})", where
        ) from error
    if not isinstance(row, dict):
        raise ArchiveRefused(
            ARCHIVE_ROW_UNREADABLE, f"{chunk}, line {number}: not a JSON object", where
        )
    return row


def _opened(path: Path) -> zipfile.ZipFile:
    """The zip, if its first entry is the stored media type of a snapshot. A file that opens as a
    snapshot and does not read as a zip is a snapshot cut short or damaged, not a foreign file."""
    try:
        archive = zipfile.ZipFile(path)
    except _UNREADABLE as error:
        raise _unreadable(path, f"the zip does not read ({error})") from error
    entries = archive.infolist()
    first = entries[0] if entries else None
    stored_mimetype = (
        first is not None
        and first.filename == MIMETYPE_ENTRY
        and first.compress_type == zipfile.ZIP_STORED
    )
    media_type = SNAPSHOT_MEDIA_TYPE.encode("ascii")
    try:
        is_snapshot = (
            stored_mimetype
            and _read_whole(archive, MIMETYPE_ENTRY, len(media_type)) == media_type
        )
    except _UNREADABLE as error:
        archive.close()
        raise _unreadable(path, f"its first entry does not read ({error})") from error
    if not is_snapshot:
        archive.close()
        raise ArchiveRefused(
            ARCHIVE_NOT_SNAPSHOT,
            f"The first entry is not a stored {MIMETYPE_ENTRY} of {SNAPSHOT_MEDIA_TYPE}",
        )
    return archive


def _unreadable(path: Path, reason: str) -> ArchiveRefused:
    if _opens_as_snapshot(path):
        return ArchiveRefused(ARCHIVE_DAMAGED, f"The snapshot is damaged or incomplete: {reason}")
    return ArchiveRefused(ARCHIVE_NOT_SNAPSHOT, f"Not a snapshot: {reason}")


def _opens_as_snapshot(path: Path) -> bool:
    """The file starts with a snapshot's first entry — exactly its media type, stored, neither
    compressed nor encrypted. Read from the entry's own header, which a file cut short keeps;
    ``zipfile`` reads the directory, which lies at the end."""
    name = MIMETYPE_ENTRY.encode("ascii")
    media_type = SNAPSHOT_MEDIA_TYPE.encode("ascii")
    try:
        with path.open("rb") as stream:
            header = stream.read(_LOCAL_HEADER.size)
            if len(header) < _LOCAL_HEADER.size:
                return False
            (signature, _, flags, method, _, _, _, compressed, size, name_length, extra_length) = (
                _LOCAL_HEADER.unpack(header)
            )
            rest = stream.read(name_length + extra_length + len(media_type))
    except OSError:
        return False
    return (
        signature == _LOCAL_SIGNATURE
        and method == zipfile.ZIP_STORED
        and not flags & _ENCRYPTED_FLAG
        and compressed == size == len(media_type)
        and rest[:name_length] == name
        and rest[name_length + extra_length :] == media_type
    )


def _read_whole(archive: zipfile.ZipFile, name: str, limit: int) -> bytes | None:
    """The entry's bytes, or ``None`` when it holds more than ``limit``."""
    with archive.open(name) as stream:
        data = stream.read(limit + 1)
    return None if len(data) > limit else data


def _manifest(archive: zipfile.ZipFile) -> dict[str, Any]:
    if MANIFEST_ENTRY not in archive.namelist():
        raise _invalid(MANIFEST_ENTRY)
    try:
        data = _read_whole(archive, MANIFEST_ENTRY, MANIFEST_MAX_BYTES)
    except _UNREADABLE as error:
        raise _damaged(MANIFEST_ENTRY, f"unreadable ({error})") from error
    if data is None:
        raise ArchiveRefused(
            ARCHIVE_TOO_LARGE,
            f"{MANIFEST_ENTRY} is over {MANIFEST_MAX_BYTES} bytes",
            {"path": MANIFEST_ENTRY, "limit": MANIFEST_MAX_BYTES},
        )
    try:
        manifest = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise _invalid(MANIFEST_ENTRY) from error
    if not isinstance(manifest, dict):
        raise _invalid(MANIFEST_ENTRY)
    if manifest.get("format") != SNAPSHOT_FORMAT:
        raise ArchiveRefused(
            ARCHIVE_FOREIGN_FORMAT,
            f"The archive is {manifest.get('format')!r}, not {SNAPSHOT_FORMAT}",
            {"format": str(manifest.get("format"))},
        )
    version = manifest.get("format_version")
    if not _whole_number(version) or version < 1:
        raise _invalid("format_version")
    if version > SNAPSHOT_FORMAT_VERSION:
        raise ArchiveRefused(
            ARCHIVE_NEWER_FORMAT,
            f"Format version {version} is newer than {SNAPSHOT_FORMAT_VERSION}, the one read here",
            {"version": version, "supported": SNAPSHOT_FORMAT_VERSION},
        )
    return manifest


def _snapshot(manifest: Mapping[str, Any]) -> Snapshot:
    source = manifest.get("source")
    if not isinstance(source, dict):
        raise _invalid("source")
    tables = manifest.get("tables")
    if not isinstance(tables, list):
        raise _invalid("tables")
    by_name: dict[str, SnapshotTable] = {}
    for item in tables:
        table = _table(item)
        if table.name in by_name:
            raise _invalid(f"tables.{table.name}")
        by_name[table.name] = table
    return Snapshot(
        archive_id=_string(manifest, "archive_id"),
        file_name=_string(manifest, "file_name", required=False),
        created_at=_string(manifest, "created_at"),
        install_id=_string(source, "install_id", field="source.install_id"),
        app_version=_string(source, "app_version", field="source.app_version", required=False),
        tables=by_name,
    )


def _table(item: Any) -> SnapshotTable:
    if not isinstance(item, dict) or not isinstance(item.get("name"), str):
        raise _invalid("tables")
    name = item["name"]
    rows = item.get("rows")
    columns = item.get("columns")
    chunks = item.get("chunks")
    if not _whole_number(rows) or rows < 0:
        raise _invalid(f"tables.{name}.rows")
    if not isinstance(columns, list) or not all(_column(column) for column in columns):
        raise _invalid(f"tables.{name}.columns")
    if not isinstance(chunks, list) or not all(isinstance(chunk, str) for chunk in chunks):
        raise _invalid(f"tables.{name}.chunks")
    text_column = item.get("text_column")
    text_directory = item.get("text_directory")
    text_named = isinstance(text_column, str) and isinstance(text_directory, str)
    if text_column is not None and not text_named:
        raise _invalid(f"tables.{name}.text_column")
    return SnapshotTable(
        name=name,
        rows=rows,
        columns={column["name"]: column["nullable"] for column in columns},
        text_column=text_column,
        text_directory=text_directory if text_column is not None else None,
        chunks=tuple(chunks),
    )


def _column(column: Any) -> bool:
    return (
        isinstance(column, dict)
        and isinstance(column.get("name"), str)
        and isinstance(column.get("nullable"), bool)
    )


def _check_inventory(
    archive: zipfile.ZipFile, manifest: Mapping[str, Any], snapshot: Snapshot
) -> None:
    """The entries are exactly the inventory, and each is what the inventory promises."""
    promised = _inventory(manifest)
    names = Counter(entry.filename for entry in archive.infolist())
    twice = sorted(name for name, count in names.items() if count > 1)
    present = set(names) - {MIMETYPE_ENTRY, MANIFEST_ENTRY}
    missing = sorted(set(promised) - present)
    extra = sorted(present - set(promised))
    if twice or missing or extra:
        raise ArchiveRefused(
            ARCHIVE_INVENTORY_MISMATCH,
            f"The entries are not the inventory of the manifest: missing {missing[:_NAMES_SHOWN]}, "
            f"extra {extra[:_NAMES_SHOWN]}, twice {twice[:_NAMES_SHOWN]}",
            {
                "missing": ", ".join(missing[:_NAMES_SHOWN]),
                "extra": ", ".join(extra[:_NAMES_SHOWN]),
                "twice": ", ".join(twice[:_NAMES_SHOWN]),
            },
        )
    unlisted_chunks = sorted(
        chunk
        for table in snapshot.tables.values()
        for chunk in table.chunks
        if chunk not in promised
    )
    if unlisted_chunks:
        raise _invalid(f"chunks: {', '.join(unlisted_chunks[:_NAMES_SHOWN])}")
    total = sum(size for size, _ in promised.values())
    if total > SNAPSHOT_MAX_BYTES:
        raise ArchiveRefused(
            ARCHIVE_TOO_LARGE,
            f"The archive unpacks to {total} bytes, more than {SNAPSHOT_MAX_BYTES}",
            {"bytes": total, "limit": SNAPSHOT_MAX_BYTES},
        )
    for path, (size, digest) in promised.items():
        _check_entry(archive, path, size, digest)


def _inventory(manifest: Mapping[str, Any]) -> dict[str, tuple[int, str]]:
    """``path → (bytes, sha256)`` of every entry the manifest lists."""
    files = manifest.get("files")
    if not isinstance(files, list):
        raise _invalid("files")
    promised: dict[str, tuple[int, str]] = {}
    for item in files:
        well_formed = (
            isinstance(item, dict)
            and isinstance(item.get("path"), str)
            and _whole_number(item.get("bytes"))
            and item["bytes"] >= 0
            and isinstance(item.get("sha256"), str)
            and _SHA256.fullmatch(item["sha256"]) is not None
        )
        if not well_formed:
            raise _invalid("files")
        if item["path"] in promised:
            raise ArchiveRefused(
                ARCHIVE_INVENTORY_MISMATCH,
                f"{item['path']} is listed twice",
                {"missing": "", "extra": "", "twice": item["path"]},
            )
        promised[item["path"]] = (item["bytes"], item["sha256"])
    return promised


def _check_entry(archive: zipfile.ZipFile, path: str, size: int, digest: str) -> None:
    """Read the entry in blocks: no more bytes than promised, the promised sha256, UTF-8 text
    without U+0000."""
    if size > ENTRY_MAX_BYTES:
        raise ArchiveRefused(
            ARCHIVE_TOO_LARGE,
            f"{path} is {size} bytes, more than an entry may hold ({ENTRY_MAX_BYTES})",
            {"path": path, "bytes": size, "limit": ENTRY_MAX_BYTES},
        )
    sha256 = hashlib.sha256()
    decoder = codecs.getincrementaldecoder("utf-8")()
    read = 0
    holds_nul = False
    try:
        with archive.open(path) as stream:
            while block := stream.read(READ_BLOCK_BYTES):
                read += len(block)
                if read > size:
                    raise _damaged(path, f"it holds more than the {size} bytes the inventory lists")
                sha256.update(block)
                decoder.decode(block)
                holds_nul = holds_nul or _NUL in block
        decoder.decode(b"", final=True)
    # A decoding failure is a ``ValueError`` too: it is told apart first.
    except UnicodeDecodeError as error:
        raise _damaged(path, f"not UTF-8 text ({error.reason})") from error
    except _UNREADABLE as error:
        raise _damaged(path, f"unreadable ({error})") from error
    if read != size or sha256.hexdigest() != digest:
        raise _damaged(path, "its size or sha256 is not the inventory's")
    if holds_nul:
        raise ArchiveRefused(
            ARCHIVE_TEXT_INVALID, f"{path} holds U+0000, which no text here may", {"path": path}
        )


def _damaged(path: str, reason: str) -> ArchiveRefused:
    return ArchiveRefused(ARCHIVE_ENTRY_DAMAGED, f"{path} is damaged: {reason}", {"path": path})


def _invalid(field: str) -> ArchiveRefused:
    return ArchiveRefused(
        ARCHIVE_MANIFEST_INVALID,
        f"{MANIFEST_ENTRY}: {field} is missing or malformed",
        {"field": field},
    )


def _string(
    source: Mapping[str, Any], key: str, *, field: str | None = None, required: bool = True
) -> str:
    value = source.get(key)
    if isinstance(value, str):
        return value
    if value is None and not required:
        return ""
    raise _invalid(field or key)


def _whole_number(value: Any) -> bool:
    """An integer, and not a ``bool`` — JSON's ``true`` would pass ``isinstance(value, int)``."""
    return isinstance(value, int) and not isinstance(value, bool)


__all__ = ["ArchiveRefused", "Snapshot", "SnapshotReader", "SnapshotTable", "verify"]
