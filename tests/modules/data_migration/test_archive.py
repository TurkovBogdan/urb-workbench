"""The archive is checked whole before the first write, as urb-research's FORMAT.md asks: the type
of the file, the format and its version, the inventory, the size and sha256 of every entry; then
every row — its count, its values, its references, the codes it lands under. A foreign or damaged
archive is refused with a code that names the fault."""

from __future__ import annotations

import hashlib
import json
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from src.modules.data_migration import archive as archive_module
from src.modules.data_migration import errors
from src.modules.data_migration.archive import ArchiveRefused, SnapshotReader
from src.modules.data_migration.constants import SNAPSHOT_MEDIA_TYPE
from src.modules.data_migration.runs import checked_snapshot
from src.modules.data_migration.tables import TABLES

from tests.modules.data_migration.snapshots import Breakage, Build, run_code, world, write

pytestmark = pytest.mark.pure


def _refusal(path: Path) -> ArchiveRefused:
    with pytest.raises(ArchiveRefused) as caught:
        checked_snapshot(path)
    return caught.value


def _written(tmp_path: Path, change: Callable[[Build], Any] | None = None, **options) -> Path:
    build, _ = world()
    if change is not None:
        change(build)
    return write(tmp_path / "snapshot.urbk", build, **options)


def _row(build: Build, table: str, index: int = 0) -> dict[str, Any]:
    return build.rows[table][index]


def _cut(path: Path, keep: int) -> Path:
    """The first ``keep`` bytes of the archive, as a broken-off download or copy leaves it."""
    cut = path.with_name(f"cut-{path.name}")
    cut.write_bytes(path.read_bytes()[:keep])
    return cut


def _second_entry(path: Path) -> int:
    """Where the entry after the type entry begins: the type entry ends right before it."""
    return path.read_bytes().find(b"PK\x03\x04", 1)


def test_the_world_passes_and_its_rows_read_back_whole(tmp_path):
    path = _written(tmp_path, chunk_rows=2)

    snapshot = checked_snapshot(path)

    build, _ = world()
    reader = SnapshotReader(path)
    try:
        for table in TABLES:
            listed = snapshot.tables[table.name]
            assert list(reader.rows(listed)) == build.rows[table.name]
    finally:
        reader.close()
    assert snapshot.archive_id == "01JDZ6K3W7Y4R2M5N8P0Q1S3T5"
    assert snapshot.install_id == "01M2QQD2K9AABQ4FMZVHW6CF8H"
    assert snapshot.app_version == "1.2.0"


def test_a_row_is_cut_on_a_line_feed_alone(tmp_path):
    """Material carries U+2028 and U+0085: a reader splitting on every line end would cut a row
    in half, and the JSON would not read."""
    path = _written(tmp_path)
    snapshot = checked_snapshot(path)
    reader = SnapshotReader(path)
    try:
        sources = list(reader.rows(snapshot.tables["research_source_document"]))
    finally:
        reader.close()

    assert chr(0x2028) in sources[1]["note"] and chr(0x85) in sources[1]["note"]


def test_a_file_that_is_no_zip_is_refused(tmp_path):
    path = tmp_path / "snapshot.urbk"
    path.write_bytes(b"PK\x03\x04 not really a zip")

    assert _refusal(path).code == errors.ARCHIVE_NOT_SNAPSHOT


@pytest.mark.parametrize(
    "keep",
    [_second_entry, lambda path: path.stat().st_size // 2, lambda path: path.stat().st_size - 1],
    ids=["right-after-the-type-entry", "half-way", "one-byte-short"],
)
def test_a_snapshot_cut_short_is_refused_as_damaged_not_foreign(tmp_path, keep):
    """A broken-off download keeps the snapshot's first entry and loses the zip's directory at the
    end: the file is a snapshot, damaged or incomplete, not one of another kind."""
    path = _written(tmp_path)

    refusal = _refusal(_cut(path, keep(path)))

    assert (refusal.code, refusal.params) == (errors.ARCHIVE_DAMAGED, {})


def test_a_file_cut_inside_its_type_entry_is_not_told_from_a_foreign_one(tmp_path):
    """Short of the whole type entry, nothing tells a snapshot's beginning from another file's."""
    path = _written(tmp_path)

    assert _refusal(_cut(path, _second_entry(path) - 1)).code == errors.ARCHIVE_NOT_SNAPSHOT


def test_an_archive_of_another_kind_cut_short_stays_foreign(tmp_path):
    path = tmp_path / "task.urbk"
    with zipfile.ZipFile(path, "w") as other:
        other.writestr(zipfile.ZipInfo("mimetype"), b"application/vnd.uroboros.task+zip")
        other.writestr("manifest.json", json.dumps({"format": "uroboros.task", "pad": "x" * 4096}))

    assert _refusal(_cut(path, path.stat().st_size // 2)).code == errors.ARCHIVE_NOT_SNAPSHOT


def test_a_type_that_only_begins_like_the_snapshot_s_cut_short_stays_foreign(tmp_path):
    path = _written(tmp_path, breakage=Breakage(media_type=f"{SNAPSHOT_MEDIA_TYPE};version=2"))

    assert _refusal(_cut(path, path.stat().st_size // 2)).code == errors.ARCHIVE_NOT_SNAPSHOT


def _with_the_type_entry_crc_broken(data: bytes) -> bytes:
    """The archive with the CRC-32 its directory keeps for the type entry flipped: ``zipfile``
    checks a read against the directory, so the entry no longer reads."""
    broken = bytearray(data)
    broken[broken.find(b"PK\x01\x02") + 16] ^= 0xFF
    return bytes(broken)


def test_a_snapshot_whose_type_entry_does_not_read_is_refused_as_damaged(tmp_path):
    path = _written(tmp_path)
    path.write_bytes(_with_the_type_entry_crc_broken(path.read_bytes()))

    assert _refusal(path).code == errors.ARCHIVE_DAMAGED


def test_a_snapshot_behind_a_preamble_is_told_by_its_first_bytes(tmp_path):
    """``zipfile`` finds a zip behind bytes put before it, while a file that does not read is told
    by its first bytes: a snapshot behind a preamble whose type entry does not read is refused as
    foreign. urb-research writes no preamble."""
    path = _written(tmp_path)
    path.write_bytes(_with_the_type_entry_crc_broken(b"preamble" + path.read_bytes()))

    assert _refusal(path).code == errors.ARCHIVE_NOT_SNAPSHOT


@pytest.mark.parametrize(
    "breakage",
    [
        Breakage(media_type="application/vnd.uroboros.research+zip"),
        Breakage(compress_mimetype=True),
        Breakage(mimetype_first=False),
    ],
    ids=["another-media-type", "compressed-mimetype", "mimetype-not-first"],
)
def test_an_archive_not_opening_with_the_snapshot_type_is_refused(tmp_path, breakage):
    assert _refusal(_written(tmp_path, breakage=breakage)).code == errors.ARCHIVE_NOT_SNAPSHOT


def test_a_task_archive_is_refused_by_its_first_entry(tmp_path):
    path = tmp_path / "task.urbk"
    with zipfile.ZipFile(path, "w") as other:
        other.writestr(zipfile.ZipInfo("mimetype"), b"application/vnd.uroboros.task+zip")
        other.writestr("manifest.json", "{}")

    assert _refusal(path).code == errors.ARCHIVE_NOT_SNAPSHOT


def _flag_encrypted(path: Path, name: bytes) -> None:
    """Mark an entry encrypted in its local and central headers, as an encrypting zip tool would."""
    data = bytearray(path.read_bytes())
    local = data.find(b"PK\x03\x04")
    while local != -1:
        name_length = int.from_bytes(data[local + 26 : local + 28], "little")
        if bytes(data[local + 30 : local + 30 + name_length]) == name:
            data[local + 6] |= 0x01
        local = data.find(b"PK\x03\x04", local + 4)
    central = data.find(b"PK\x01\x02")
    while central != -1:
        name_length = int.from_bytes(data[central + 28 : central + 30], "little")
        if bytes(data[central + 46 : central + 46 + name_length]) == name:
            data[central + 8] |= 0x01
        central = data.find(b"PK\x01\x02", central + 4)
    path.write_bytes(bytes(data))


def test_an_encrypted_type_entry_is_refused_not_failed(tmp_path):
    path = _written(tmp_path)
    _flag_encrypted(path, b"mimetype")

    assert _refusal(path).code == errors.ARCHIVE_NOT_SNAPSHOT


def test_an_encrypted_entry_is_refused_as_damaged(tmp_path):
    build, world_codes = world()
    path = write(tmp_path / "s.urbk", build)
    entry = f"pages/{world_codes.pages['a']}.md"
    _flag_encrypted(path, entry.encode())

    refusal = _refusal(path)

    assert (refusal.code, refusal.params) == (errors.ARCHIVE_ENTRY_DAMAGED, {"path": entry})


def test_a_name_flagged_utf8_that_is_not_is_refused_not_failed(tmp_path):
    """The zip's directory does not read, and the file opens as a snapshot: damaged, not foreign."""
    path = _written(tmp_path, breakage=Breakage(extra_entries={"pages/é.md": b"planted"}))
    path.write_bytes(path.read_bytes().replace("pages/é.md".encode(), b"pages/\xff\xfe.md"))

    assert _refusal(path).code == errors.ARCHIVE_DAMAGED


def test_an_entry_written_twice_is_refused(tmp_path):
    build, world_codes = world()
    entry = f"pages/{world_codes.pages['a']}.md"
    path = write(tmp_path / "s.urbk", build)
    with pytest.warns(UserWarning, match="Duplicate name"):
        with zipfile.ZipFile(path, "a") as archive:
            archive.writestr(entry, b"a second copy")

    refusal = _refusal(path)

    assert refusal.code == errors.ARCHIVE_INVENTORY_MISMATCH
    assert refusal.params["twice"] == entry


def test_an_archive_without_a_manifest_is_refused(tmp_path):
    refusal = _refusal(_written(tmp_path, breakage=Breakage(without_manifest=True)))

    assert refusal.code == errors.ARCHIVE_MANIFEST_INVALID
    assert refusal.params == {"field": "manifest.json"}


def test_a_manifest_that_is_no_json_object_is_refused(tmp_path):
    path = tmp_path / "snapshot.urbk"
    with zipfile.ZipFile(path, "w") as broken:
        broken.writestr(
            zipfile.ZipInfo("mimetype"), b"application/vnd.uroboros.research-snapshot+zip"
        )
        broken.writestr("manifest.json", "[1, 2, 3]")

    refusal = _refusal(path)

    assert refusal.code == errors.ARCHIVE_MANIFEST_INVALID
    assert refusal.params == {"field": "manifest.json"}


def test_another_format_is_refused(tmp_path):
    refusal = _refusal(_written(tmp_path, breakage=Breakage(format="uroboros.research")))

    assert refusal.code == errors.ARCHIVE_FOREIGN_FORMAT
    assert refusal.params == {"format": "uroboros.research"}


def test_a_newer_version_is_refused(tmp_path):
    refusal = _refusal(_written(tmp_path, breakage=Breakage(format_version=2)))

    assert refusal.code == errors.ARCHIVE_NEWER_FORMAT
    assert refusal.params == {"version": 2, "supported": 1}


@pytest.mark.parametrize("version", ["1", True, 0, None, 1.0])
def test_a_version_that_is_no_whole_number_from_one_is_refused(tmp_path, version):
    refusal = _refusal(_written(tmp_path, breakage=Breakage(format_version=version)))

    assert refusal.code == errors.ARCHIVE_MANIFEST_INVALID


def _drop(key: str, *path: str) -> Callable[[dict[str, Any]], None]:
    def change(manifest: dict[str, Any]) -> None:
        target = manifest
        for step in path:
            target = target[step]
        target.pop(key)

    return change


@pytest.mark.parametrize(
    "change",
    [
        _drop("archive_id"),
        _drop("install_id", "source"),
        _drop("tables"),
        _drop("files"),
        lambda manifest: manifest["tables"].pop(0),
        lambda manifest: manifest["tables"][1]["columns"].pop(4),
        lambda manifest: manifest["tables"][0].update(rows="many"),
        lambda manifest: manifest["files"].append({"path": "x", "bytes": -1, "sha256": "0" * 64}),
        lambda manifest: manifest["tables"][4].update(text_column=None, text_directory=None),
        lambda manifest: manifest["tables"][0].update(text_column="body", text_directory=None),
    ],
    ids=[
        "no-archive-id",
        "no-install-id",
        "no-tables",
        "no-inventory",
        "a-table-missing",
        "a-column-missing",
        "rows-not-a-number",
        "a-negative-size",
        "a-body-left-in-the-rows",
        "a-text-column-without-its-folder",
    ],
)
def test_a_manifest_without_what_the_import_reads_is_refused(tmp_path, change):
    refusal = _refusal(_written(tmp_path, breakage=Breakage(manifest=change)))

    assert refusal.code == errors.ARCHIVE_MANIFEST_INVALID


def test_an_entry_the_inventory_does_not_list_is_refused(tmp_path):
    breakage = Breakage(extra_entries={"pages/ffffffffffffffffffffff.md": b"planted"})

    refusal = _refusal(_written(tmp_path, breakage=breakage))

    assert refusal.code == errors.ARCHIVE_INVENTORY_MISMATCH
    assert refusal.params["extra"] == "pages/ffffffffffffffffffffff.md"


def test_an_entry_the_inventory_lists_and_the_archive_lacks_is_refused(tmp_path):
    build, world_codes = world()
    entry = f"pages/{world_codes.pages['a']}.md"

    refusal = _refusal(write(tmp_path / "s.urbk", build, breakage=Breakage(missing_entries=[entry])))

    assert refusal.code == errors.ARCHIVE_INVENTORY_MISMATCH
    assert refusal.params["missing"] == entry


def test_an_entry_listed_twice_is_refused(tmp_path):
    def twice(manifest):
        manifest["files"].append(dict(manifest["files"][0]))

    refusal = _refusal(_written(tmp_path, breakage=Breakage(manifest=twice)))

    assert refusal.code == errors.ARCHIVE_INVENTORY_MISMATCH


@pytest.mark.parametrize(
    "tampered",
    [b"Material B, planted", b"Material A. Other bytes", b""],
    ids=["other-bytes", "other-bytes-same-start", "empty"],
)
def test_an_entry_whose_bytes_are_not_the_inventory_s_is_refused(tmp_path, tampered):
    build, world_codes = world()
    entry = f"pages/{world_codes.pages['a']}.md"

    refusal = _refusal(
        write(tmp_path / "s.urbk", build, breakage=Breakage(tampered={entry: tampered}))
    )

    assert refusal.code == errors.ARCHIVE_ENTRY_DAMAGED
    assert refusal.params == {"path": entry}


def test_an_entry_larger_than_it_says_is_refused_after_one_block(tmp_path, monkeypatch):
    build, world_codes = world()
    entry = f"pages/{world_codes.pages['a']}.md"
    monkeypatch.setattr(archive_module, "READ_BLOCK_BYTES", 4)
    path = write(tmp_path / "s.urbk", build, breakage=Breakage(tampered={entry: b"x" * 10_000}))

    refusal = _refusal(path)

    assert refusal.code == errors.ARCHIVE_ENTRY_DAMAGED


def test_a_text_that_is_not_utf8_is_refused(tmp_path):
    build, world_codes = world()
    entry = f"pages/{world_codes.pages['a']}.md"

    def as_listed(manifest):
        for item in manifest["files"]:
            if item["path"] == entry:
                item.update(bytes=2, sha256=hashlib.sha256(b"\xff\xfe").hexdigest())

    path = write(
        tmp_path / "s.urbk",
        build,
        breakage=Breakage(tampered={entry: b"\xff\xfe"}, manifest=as_listed),
    )

    refusal = _refusal(path)

    assert refusal.code == errors.ARCHIVE_ENTRY_DAMAGED
    assert refusal.params == {"path": entry}


def test_an_entry_over_the_entry_limit_is_refused_before_it_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(archive_module, "ENTRY_MAX_BYTES", 64)

    refusal = _refusal(_written(tmp_path))

    assert refusal.code == errors.ARCHIVE_TOO_LARGE


def test_an_archive_unpacking_over_the_limit_is_refused_before_it_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(archive_module, "SNAPSHOT_MAX_BYTES", 1024)

    refusal = _refusal(_written(tmp_path))

    assert refusal.code == errors.ARCHIVE_TOO_LARGE
    assert refusal.params["limit"] == 1024


def test_a_table_with_another_count_of_rows_is_refused(tmp_path):
    def one_more(manifest):
        manifest["tables"][3]["rows"] += 1

    refusal = _refusal(_written(tmp_path, breakage=Breakage(manifest=one_more)))

    assert refusal.code == errors.ARCHIVE_ROWS_MISMATCH
    assert refusal.params == {"table": "research_group", "rows": 2, "expected": 3}


@pytest.mark.parametrize(
    ("line", "table"),
    [(b"{not json", "research_note"), (b"[1, 2]", "research_group"), (b'"text"', "web_search_query")],
    ids=["not-json", "a-list", "a-string"],
)
def test_a_line_that_is_no_json_object_is_refused(tmp_path, line, table):
    refusal = _refusal(_written(tmp_path, breakage=Breakage(raw_lines={table: [line]})))

    assert refusal.code == errors.ARCHIVE_ROW_UNREADABLE
    assert refusal.params["table"] == table
    assert refusal.params["line"] >= 1


def _set(table: str, field: str, value: Any, index: int = 0) -> Callable[[Build], None]:
    def change(build: Build) -> None:
        build.rows[table][index][field] = value

    return change


def _drop_key(table: str, field: str) -> Callable[[Build], None]:
    def change(build: Build) -> None:
        build.rows[table][0].pop(field)

    return change


@pytest.mark.parametrize(
    ("change", "table", "field"),
    [
        (_set("web_search_page", "code", "not-hex-at-all-code-xx"), "web_search_page", "code"),
        (_set("web_search_page", "code", "abc123"), "web_search_page", "code"),
        (_set("web_search_page", "status", "lost"), "web_search_page", "status"),
        (_set("web_search_page", "url", None), "web_search_page", "url"),
        (_set("web_search_page", "created_at", "2026-07-06T18:51:16Z"), "web_search_page", "created_at"),
        (_set("web_search_query", "status", "paused"), "web_search_query", "status"),
        (_set("web_search_query", "search_engine", "e" * 65), "web_search_query", "search_engine"),
        (_set("web_search_query_result", "rank", "first"), "web_search_query_result", "rank"),
        (_set("web_search_query_result", "rank", 2**31), "web_search_query_result", "rank"),
        (_set("web_search_query_result", "score", True), "web_search_query_result", "score"),
        (_set("research_group", "title", "t" * 97), "research_group", "title"),
        (_set("research_group", "sort", 1.5), "research_group", "sort"),
        (_set("research_index", "description", "d" * 513), "research_index", "description"),
        (_set("research_area", "scope", "s" * 1025), "research_area", "scope"),
        (_set("research_note", "kind", "rumour"), "research_note", "kind"),
        (_set("research_source_document", "relevance", 11), "research_source_document", "relevance"),
        (_set("research_source_document", "relevance", 0), "research_source_document", "relevance"),
        (_set("research_source_document", "status", "maybe"), "research_source_document", "status"),
        (_set("research_source_document", "summary", None), "research_source_document", "summary"),
        (_drop_key("research_area", "objective"), "research_area", "objective"),
        (_set("research_group", "title", "a\x00b"), "research_group", "title"),
        (_set("web_search_page", "url", "https://example.com/\x00"), "web_search_page", "url"),
        (_set("web_search_query", "params", [1, 2]), "web_search_query", "params"),
        (_set("web_search_query", "params", {"q": ["a\x00"]}), "web_search_query", "params"),
        (_set("web_search_query_result", "meta", "text"), "web_search_query_result", "meta"),
    ],
    ids=[
        "page-code-not-hex",
        "page-code-short",
        "page-status",
        "page-url-null",
        "date-format",
        "run-status",
        "engine-too-long",
        "rank-a-word",
        "rank-over-integer",
        "score-a-bool",
        "group-title-too-long",
        "sort-a-fraction",
        "description-too-long",
        "brief-too-long",
        "note-kind",
        "relevance-over-ten",
        "relevance-zero",
        "source-status",
        "summary-null",
        "a-key-missing",
        "nul-in-a-title",
        "nul-in-a-url",
        "params-a-list",
        "nul-inside-params",
        "meta-a-string",
    ],
)
def test_a_value_that_does_not_fit_here_is_refused_by_table_row_and_field(
    tmp_path, change, table, field
):
    refusal = _refusal(_written(tmp_path, change))

    assert refusal.code == errors.ARCHIVE_ROW_INVALID
    assert (refusal.params["table"], refusal.params["field"]) == (table, field)


@pytest.mark.parametrize(
    ("change", "table", "field"),
    [
        (_set("research_index", "group_code", "0123456789"), "research_index", "group_code"),
        (_set("research_area", "research_code", "0123456789"), "research_area", "research_code"),
        (_set("research_note", "research_code", "0123456789"), "research_note", "research_code"),
        (_set("research_source_query", "area_code", "0123456789"), "research_source_query", "area_code"),
        (
            _set("research_source_document", "query_code", "0123456789"),
            "research_source_document",
            "query_code",
        ),
        (
            _set("web_search_query_result", "page_code", "0" * 22),
            "web_search_query_result",
            "page_code",
        ),
        (
            _set("web_search_query_result", "query_code", "0" * 22),
            "web_search_query_result",
            "query_code",
        ),
    ],
    ids=["group", "area-research", "note-research", "query-area", "source-query", "result-page", "result-run"],
)
def test_a_row_naming_a_parent_the_archive_lacks_is_refused(tmp_path, change, table, field):
    refusal = _refusal(_written(tmp_path, change))

    assert refusal.code == errors.ARCHIVE_REFERENCE_BROKEN
    assert (refusal.params["table"], refusal.params["field"]) == (table, field)


def test_two_runs_whose_codes_begin_alike_are_refused(tmp_path):
    """A run has nothing but its code to be told by: cut to ten characters, two runs would merge
    into one, and the results of the second would land on the first."""

    def twin(build: Build) -> None:
        first = build.rows["web_search_query"][0]
        build.rows["web_search_query"].append({**first, "code": first["code"][:10] + "f" * 12})

    refusal = _refusal(_written(tmp_path, twin))

    assert refusal.code == errors.ARCHIVE_CODE_COLLISION
    assert refusal.params == {
        "table": "web_search_query",
        "code": run_code("done")[:10].upper(),
    }


def test_a_research_code_twice_in_another_case_is_refused(tmp_path):
    def twice(build: Build) -> None:
        group = build.rows["research_group"][0]
        build.rows["research_group"].append({**group, "code": group["code"].upper()})

    refusal = _refusal(_written(tmp_path, twice))

    assert refusal.code == errors.ARCHIVE_CODE_COLLISION


def test_two_pages_whose_codes_begin_alike_pass(tmp_path):
    """A page is told by its url: the second takes another code here (``test_import``)."""

    def twin(build: Build) -> None:
        first = build.rows["web_search_page"][0]
        build.rows["web_search_page"].append(
            {**first, "code": first["code"][:10] + "e" * 12, "url": "https://example.com/twin"}
        )

    checked_snapshot(_written(tmp_path, twin))


def test_a_page_code_twice_is_refused(tmp_path):
    def twice(build: Build) -> None:
        first = build.rows["web_search_page"][0]
        build.rows["web_search_page"].append({**first, "url": "https://example.com/elsewhere"})

    refusal = _refusal(_written(tmp_path, twice))

    assert refusal.code == errors.ARCHIVE_CODE_COLLISION


def _row_line(build: Build, table: str, **changes: Any) -> bytes:
    """A row of the table as an ASCII JSON line, which escapes what UTF-8 cannot carry."""
    return json.dumps({**build.rows[table][0], **changes}).encode("ascii")


def test_a_lone_surrogate_in_a_row_is_refused(tmp_path):
    """A JSON escape carries a lone surrogate that no UTF-8 can: the base would refuse the row."""
    build, _ = world()
    line = _row_line(build, "research_group", code="ffffffffff", title="half \ud800 of a pair")

    refusal = _refusal(
        write(tmp_path / "s.urbk", build, breakage=Breakage(raw_lines={"research_group": [line]}))
    )

    assert refusal.code == errors.ARCHIVE_ROW_INVALID
    assert (refusal.params["table"], refusal.params["field"]) == ("research_group", "title")


@pytest.mark.parametrize("constant", [b"NaN", b"Infinity", b"-Infinity"])
def test_a_number_json_has_not_is_refused(tmp_path, constant):
    build, _ = world()
    line = _row_line(build, "web_search_query_result", rank=7)
    line = line.replace(b'"rank": 7', b'"rank": ' + constant)

    refusal = _refusal(
        write(
            tmp_path / "s.urbk",
            build,
            breakage=Breakage(raw_lines={"web_search_query_result": [line]}),
        )
    )

    assert refusal.code == errors.ARCHIVE_ROW_UNREADABLE


def test_a_text_holding_nul_is_refused(tmp_path):
    build, world_codes = world()
    build.texts["web_search_page"][world_codes.pages["a"]] = "Material\x00 with a NUL"

    refusal = _refusal(write(tmp_path / "s.urbk", build))

    assert refusal.code == errors.ARCHIVE_TEXT_INVALID
    assert refusal.params == {"path": f"pages/{world_codes.pages['a']}.md"}


def test_unknown_keys_and_columns_are_ignored(tmp_path):
    """A newer column does not change the format's version: the reader ignores what it does not
    read (FORMAT.md, «Format versioning»)."""

    def newer(build: Build) -> None:
        for rows in build.rows.values():
            for row in rows:
                row["added_later"] = {"any": "value"}

    def listed(manifest):
        manifest["extra"] = "ignored"
        manifest["tables"][0]["columns"].append(
            {"name": "added_later", "type": "JSON", "nullable": True, "primary_key": False}
        )

    checked_snapshot(_written(tmp_path, newer, breakage=Breakage(manifest=listed)))
