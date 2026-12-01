"""Synthetic urb-research snapshots (``.urbk``), written the way urb-research's FORMAT.md describes,
with knobs to break them.

``world()`` is one archive of every case the import meets: a page with material, one without, one
that failed with material, two urls that are one page here, a page in flight; a run done, one
failed, one left pending; result lines and sources over the merged page; a research without a
group; a search whose run and a source whose page the archive lacks; texts with control
characters, line separators and old 22-character codes. ``write()`` turns it into a file.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.modules.data_migration.constants import (
    MANIFEST_ENTRY,
    MIMETYPE_ENTRY,
    SNAPSHOT_FORMAT,
    SNAPSHOT_FORMAT_VERSION,
    SNAPSHOT_MEDIA_TYPE,
)

# ``(name, type, nullable)`` of every column, in FORMAT.md's order; the text column of a table is
# one of them and travels in a file of its own.
COLUMNS: dict[str, list[tuple[str, str, bool]]] = {
    "web_search_page": [
        ("code", "VARCHAR(25)", False),
        ("status", "VARCHAR(16)", False),
        ("fetch_engine", "VARCHAR(64)", True),
        ("fetch_access_id", "INTEGER", True),
        ("domain", "VARCHAR(255)", True),
        ("url", "TEXT", False),
        ("title", "VARCHAR(512)", True),
        ("body_hash", "VARCHAR(22)", True),
        ("body", "TEXT", True),
        ("error", "VARCHAR(64)", True),
        ("fetched_at", "DATETIME", True),
        ("created_at", "DATETIME", False),
        ("updated_at", "DATETIME", False),
    ],
    "web_search_query": [
        ("code", "VARCHAR(25)", False),
        ("search_engine", "VARCHAR(64)", False),
        ("fetch_engine", "VARCHAR(64)", False),
        ("status", "VARCHAR(16)", False),
        ("query", "TEXT", False),
        ("params", "JSON", True),
        ("error", "VARCHAR(64)", True),
        ("finished_at", "DATETIME", True),
        ("created_at", "DATETIME", False),
        ("updated_at", "DATETIME", False),
    ],
    "web_search_query_result": [
        ("id", "INTEGER", False),
        ("query_code", "VARCHAR(25)", False),
        ("page_code", "VARCHAR(25)", False),
        ("rank", "INTEGER", True),
        ("score", "FLOAT", True),
        ("summary", "TEXT", True),
        ("meta", "JSON", True),
        ("created_at", "DATETIME", False),
    ],
    "research_group": [
        ("code", "VARCHAR(25)", False),
        ("title", "VARCHAR(96)", False),
        ("description", "VARCHAR(512)", False),
        ("icon", "VARCHAR(64)", False),
        ("color", "VARCHAR(32)", False),
        ("sort", "INTEGER", False),
        ("created_at", "DATETIME", False),
        ("updated_at", "DATETIME", False),
    ],
    "research_index": [
        ("code", "VARCHAR(25)", False),
        ("group_code", "VARCHAR(25)", True),
        ("title", "VARCHAR(96)", False),
        ("description", "VARCHAR(512)", False),
        ("body", "TEXT", False),
        ("created_at", "DATETIME", False),
        ("updated_at", "DATETIME", False),
    ],
    "research_area": [
        ("code", "VARCHAR(25)", False),
        ("research_code", "VARCHAR(25)", False),
        ("title", "VARCHAR(96)", False),
        ("description", "VARCHAR(512)", False),
        ("objective", "VARCHAR(1024)", False),
        ("scope", "VARCHAR(1024)", False),
        ("expectations", "VARCHAR(1024)", False),
        ("body", "TEXT", False),
        ("created_at", "DATETIME", False),
        ("updated_at", "DATETIME", False),
    ],
    "research_note": [
        ("code", "VARCHAR(25)", False),
        ("research_code", "VARCHAR(25)", False),
        ("kind", "VARCHAR(16)", False),
        ("title", "VARCHAR(96)", False),
        ("description", "VARCHAR(512)", False),
        ("body", "TEXT", False),
        ("created_at", "DATETIME", False),
        ("updated_at", "DATETIME", False),
    ],
    "research_source_query": [
        ("code", "VARCHAR(25)", False),
        ("research_code", "VARCHAR(25)", False),
        ("area_code", "VARCHAR(25)", False),
        ("search_code", "VARCHAR(25)", False),
        ("query", "TEXT", False),
        ("created_at", "DATETIME", False),
    ],
    "research_source_document": [
        ("code", "VARCHAR(25)", False),
        ("research_code", "VARCHAR(25)", False),
        ("area_code", "VARCHAR(25)", False),
        ("query_code", "VARCHAR(25)", False),
        ("page_code", "VARCHAR(25)", False),
        ("status", "VARCHAR(16)", False),
        ("relevance", "INTEGER", True),
        ("summary", "TEXT", False),
        ("note", "TEXT", False),
        ("created_at", "DATETIME", False),
        ("updated_at", "DATETIME", False),
    ],
}

# The tables in the manifest's order and the column each moves into files.
TABLE_ORDER = list(COLUMNS)
TEXT_COLUMNS = {
    "web_search_page": ("body", "pages"),
    "research_index": ("body", "bodies/research_index"),
    "research_area": ("body", "bodies/research_area"),
    "research_note": ("body", "bodies/research_note"),
}

T0 = "2026-07-06 18:51:16"
T1 = "2026-07-06 18:51:21"
T2 = "2026-07-07 09:00:00"


def page_code(url: str) -> str:
    """urb-research's page code: ``text_hash`` of its url — any 22 hex do for the import."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:22]


def run_code(seed: str) -> str:
    return hashlib.sha256(f"run:{seed}".encode()).hexdigest()[:22]


def code10(seed: str) -> str:
    """A research code of urb-research: ten hex, lower case."""
    return hashlib.sha256(f"research:{seed}".encode()).hexdigest()[:10]


@dataclass
class Build:
    """An archive in the making: the rows of each table (without their text column) and the
    texts by table and code."""

    rows: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: {t: [] for t in COLUMNS})
    texts: dict[str, dict[str, str]] = field(default_factory=lambda: {t: {} for t in TEXT_COLUMNS})

    def add(self, table: str, row: dict[str, Any], text: str | None = None) -> dict[str, Any]:
        self.rows[table].append(row)
        if text is not None:
            self.texts[table][row["code"]] = text
        return row


# ── the world ─────────────────────────────────────────────────────────────────

URL_A = "https://example.com/a"
URL_B = "https://example.com/b"
URL_C = "https://example.com/c"
# Two finds of one resource: workbench drops ``utm_*`` from the url it keys a page by.
URL_D = "https://example.com/d"
URL_D_TRACKED = "https://example.com/d?utm_source=feed"
URL_IDN = "https://Пример.рф/путь"
URL_IN_FLIGHT = "https://example.com/in-flight"

# Texts that must land byte for byte: old words and long codes the content repair rewrites later,
# a control character the research module refuses on an edit, line and paragraph separators a line
# reader would cut at.
LINE_SEPARATOR, PARAGRAPH_SEPARATOR, NEXT_LINE = chr(0x2028), chr(0x2029), chr(0x85)
BODY_A = (
    f"Material A.{LINE_SEPARATOR}Second line{PARAGRAPH_SEPARATOR} and a tail{NEXT_LINE} — ok.\n"
)
# A row field with the separators a line reader cuts at: the chunk is cut on a line feed alone.
NOTE_WITH_SEPARATORS = f"Off topic{LINE_SEPARATOR}and{NEXT_LINE} still one row"
OLD_WORDS_TEXT = (
    "See SEARCH@{run} and PAGE@{page}, NOTE@{note} and GROUP@{group}.\x0b Tail"
    + LINE_SEPARATOR
    + "end."
)
LONG_SUMMARY = "Snippet " + "x" * 2100 + "\x14 end"


@dataclass(frozen=True)
class World:
    """The codes of the world, as urb-research wrote them."""

    pages: dict[str, str]
    runs: dict[str, str]
    groups: dict[str, str]
    researches: dict[str, str]
    areas: dict[str, str]
    notes: dict[str, str]
    queries: dict[str, str]
    sources: dict[str, str]
    missing_run: str
    missing_page: str


def world() -> tuple[Build, World]:
    build = Build()
    pages = {
        "a": page_code(URL_A),
        "b": page_code(URL_B),
        "c": page_code(URL_C),
        "d": page_code(URL_D),
        "d_tracked": page_code(URL_D_TRACKED),
        "idn": page_code(URL_IDN),
        "in_flight": page_code(URL_IN_FLIGHT),
    }
    runs = {"done": run_code("done"), "failed": run_code("failed"), "pending": run_code("pending")}
    groups = {"one": code10("group-one"), "two": code10("group-two")}
    researches = {"x1": code10("x1"), "x2": code10("x2"), "x3": code10("x3")}
    areas = {"a1": code10("a1"), "a2": code10("a2"), "a3": code10("a3")}
    notes = {"n1": code10("n1"), "n2": code10("n2")}
    queries = {"q1": code10("q1"), "q2": code10("q2"), "q3": code10("q3")}
    sources = {name: code10(name) for name in ("s1", "s2", "s3", "s4", "s5", "s6")}
    missing_run = run_code("not in the archive")
    missing_page = page_code("https://example.com/not-in-the-archive")

    def page(
        name, url, status, *, body=None, error=None, fetched_at=None, engine="simple_web_scraper"
    ):
        return build.add(
            "web_search_page",
            {
                "code": pages[name],
                "status": status,
                "fetch_engine": engine,
                "fetch_access_id": 3,
                "domain": "example.com",
                "url": url,
                "title": f"Page {name}",
                "body_hash": None,
                "error": error,
                "fetched_at": fetched_at,
                "created_at": T0,
                "updated_at": T1,
            },
            body,
        )

    page("a", URL_A, "done", body=BODY_A, fetched_at=T1)
    page("b", URL_B, "error", error="ConnectError")
    page("c", URL_C, "error", body="Old material of C", error="empty", fetched_at=T0)
    page("d", URL_D, "done", body="Material D", fetched_at=T1, engine="firecrawl")
    page("d_tracked", URL_D_TRACKED, "done", body="Material D, found again", fetched_at=T1)
    page("idn", URL_IDN, "done", body="Материал", fetched_at=T1)
    page("in_flight", URL_IN_FLIGHT, "processing", engine=None)

    def run(name, status, *, error=None, finished_at=T1, engine="simple_web_scraper"):
        return build.add(
            "web_search_query",
            {
                "code": runs[name],
                "search_engine": "tavily",
                "fetch_engine": engine,
                "status": status,
                "query": f"query {name}",
                "params": {"max_results": 5},
                "error": error,
                "finished_at": finished_at,
                "created_at": T0,
                "updated_at": T1,
            },
        )

    run("done", "done")
    run("failed", "error", error="HTTPStatusError")
    run("pending", "pending", finished_at=None, engine="simple_web_scraper:7")

    results = [
        ("done", "a", 1, LONG_SUMMARY, {"reason": "xai"}),
        ("done", "d", 2, "D", None),
        # The same resource again: here it is the page of the line above, and the pair is held.
        ("done", "d_tracked", 3, "D again", None),
        ("failed", "b", None, None, None),
        ("pending", "c", 1, "C", None),
    ]
    for number, (run_name, page_name, rank, summary, meta) in enumerate(results, start=1):
        build.add(
            "web_search_query_result",
            {
                "id": number,
                "query_code": runs[run_name],
                "page_code": pages[page_name],
                "rank": rank,
                "score": 0.5 if rank else None,
                "summary": summary,
                "meta": meta,
                "created_at": T1,
            },
        )

    for name, icon, color in (("one", "flask", "blue"), ("two", "", "")):
        build.add(
            "research_group",
            {
                "code": groups[name],
                "title": f"Group {name}",
                "description": f"Group {name}, see RESEARCH@{researches['x1']}",
                "icon": icon,
                "color": color,
                "sort": 500,
                "created_at": T0,
                "updated_at": T1,
            },
        )

    old_words = OLD_WORDS_TEXT.format(
        run=runs["done"], page=pages["a"], note=notes["n1"], group=groups["one"]
    )
    for name, group, body in (
        ("x1", "one", old_words),
        ("x2", None, None),
        ("x3", "two", "Body 3"),
    ):
        build.add(
            "research_index",
            {
                "code": researches[name],
                "group_code": groups[group] if group else None,
                "title": f"Research {name}",
                "description": f"Research {name}",
                "created_at": T0,
                "updated_at": T2,
            },
            body,
        )

    for name, research_name, body in (
        ("a1", "x1", "Area 1 body"),
        ("a2", "x1", None),
        ("a3", "x3", "Area 3"),
    ):
        build.add(
            "research_area",
            {
                "code": areas[name],
                "research_code": researches[research_name],
                "title": f"Area {name}",
                "description": f"Area {name}",
                "objective": "Objective",
                "scope": "Scope",
                "expectations": "Expectations",
                "created_at": T0,
                "updated_at": T1,
            },
            body,
        )

    for name, research_name, kind, body in (
        ("n1", "x1", "result", old_words),
        ("n2", "x3", "question", None),
    ):
        build.add(
            "research_note",
            {
                "code": notes[name],
                "research_code": researches[research_name],
                "kind": kind,
                "title": f"Note {name}",
                "description": "",
                "created_at": T0,
                "updated_at": T1,
            },
            body,
        )

    for name, research_name, area_name, search in (
        ("q1", "x1", "a1", runs["done"]),
        ("q2", "x1", "a2", runs["failed"]),
        ("q3", "x3", "a3", missing_run),
    ):
        build.add(
            "research_source_query",
            {
                "code": queries[name],
                "research_code": researches[research_name],
                "area_code": areas[area_name],
                "search_code": search,
                "query": f"query of {name}",
                "created_at": T0,
            },
        )

    for name, query_name, page_ref, status, relevance, note in (
        ("s1", "q1", pages["a"], "kept", 8, "Useful\x14 note"),
        ("s2", "q1", pages["d"], "filtered", 2, NOTE_WITH_SEPARATORS),
        # The tracked url of D: here it is the page of s2, and one search holds a page once.
        ("s3", "q1", pages["d_tracked"], "kept", 7, "Same resource"),
        ("s4", "q2", pages["b"], "error", None, ""),
        ("s5", "q3", missing_page, "pending", None, ""),
        ("s6", "q1", pages["c"], "error", 3, "Reviewed before it failed"),
    ):
        query_row = next(
            row for row in build.rows["research_source_query"] if row["code"] == queries[query_name]
        )
        build.add(
            "research_source_document",
            {
                "code": sources[name],
                "research_code": query_row["research_code"],
                "area_code": query_row["area_code"],
                "query_code": queries[query_name],
                "page_code": page_ref,
                "status": status,
                "relevance": relevance,
                "summary": LONG_SUMMARY if name == "s1" else f"Summary {name}",
                "note": note,
                "created_at": T0,
                "updated_at": T1,
            },
        )

    return build, World(
        pages=pages,
        runs=runs,
        groups=groups,
        researches=researches,
        areas=areas,
        notes=notes,
        queries=queries,
        sources=sources,
        missing_run=missing_run,
        missing_page=missing_page,
    )


# ── writing ───────────────────────────────────────────────────────────────────


@dataclass
class Breakage:
    """What to break in the written archive."""

    media_type: str = SNAPSHOT_MEDIA_TYPE
    compress_mimetype: bool = False
    mimetype_first: bool = True
    format: str = SNAPSHOT_FORMAT
    format_version: Any = SNAPSHOT_FORMAT_VERSION
    # The manifest after it is built — change or drop a field.
    manifest: Callable[[dict[str, Any]], None] | None = None
    # Entries written but left out of the inventory; entries the inventory lists but not written.
    extra_entries: dict[str, bytes] = field(default_factory=dict)
    missing_entries: Iterable[str] = ()
    # An entry whose bytes differ from what the inventory promises.
    tampered: dict[str, bytes] = field(default_factory=dict)
    # Raw lines appended to a table's last chunk, counted by nobody.
    raw_lines: dict[str, list[bytes]] = field(default_factory=dict)
    without_manifest: bool = False


def write(
    path: Path,
    build: Build,
    *,
    chunk_rows: int = 1000,
    breakage: Breakage | None = None,
) -> Path:
    """Write the archive; ``chunk_rows`` — rows per chunk, to make a table span several."""
    breakage = breakage or Breakage()
    entries: dict[str, bytes] = {}
    tables = []
    for name in TABLE_ORDER:
        rows = build.rows[name]
        text_column, directory = TEXT_COLUMNS.get(name, (None, None))
        chunks = []
        for start in range(0, len(rows), chunk_rows):
            chunk = f"tables/{name}/{len(chunks) + 1:05d}.jsonl"
            entries[chunk] = b"".join(
                json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n"
                for row in rows[start : start + chunk_rows]
            )
            chunks.append(chunk)
        for line in breakage.raw_lines.get(name, []):
            if not chunks:
                chunk = f"tables/{name}/00001.jsonl"
                chunks.append(chunk)
                entries[chunk] = b""
            entries[chunks[-1]] += line + b"\n"
        for code, text in build.texts.get(name, {}).items():
            entries[f"{directory}/{code}.md"] = text.encode("utf-8")
        tables.append(
            {
                "name": name,
                "rows": len(rows),
                "columns": [
                    {
                        "name": column,
                        "type": kind,
                        "nullable": nullable,
                        "primary_key": column in ("code", "id"),
                        "foreign_key": None,
                    }
                    for column, kind, nullable in COLUMNS[name]
                ],
                "text_column": text_column,
                "text_directory": directory,
                "text_files": len(build.texts.get(name, {})),
                "chunks": chunks,
            }
        )
    files = [
        {"path": entry, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for entry, data in entries.items()
    ]
    manifest = {
        "format": breakage.format,
        "format_version": breakage.format_version,
        "archive_id": "01JDZ6K3W7Y4R2M5N8P0Q1S3T5",
        "file_name": path.name,
        "created_at": "2026-11-30 01:33:53",
        "source": {
            "install_id": "01M2QQD2K9AABQ4FMZVHW6CF8H",
            "app_version": "1.2.0",
            "alembic_heads": ["rem_012_title_desc_length"],
            "db_provider": "sqlite",
        },
        "tables": tables,
        "files": files,
        "dangling_refs": [],
    }
    if breakage.manifest is not None:
        breakage.manifest(manifest)
    for entry in breakage.missing_entries:
        entries.pop(entry, None)
    entries.update(breakage.tampered)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        mimetype = (MIMETYPE_ENTRY, breakage.media_type.encode("ascii"))
        stored = zipfile.ZIP_DEFLATED if breakage.compress_mimetype else zipfile.ZIP_STORED
        if breakage.mimetype_first:
            archive.writestr(zipfile.ZipInfo(MIMETYPE_ENTRY), mimetype[1], compress_type=stored)
        for entry, data in {**entries, **breakage.extra_entries}.items():
            archive.writestr(entry, data)
        if not breakage.mimetype_first:
            archive.writestr(zipfile.ZipInfo(MIMETYPE_ENTRY), mimetype[1], compress_type=stored)
        if not breakage.without_manifest:
            archive.writestr(MANIFEST_ENTRY, json.dumps(manifest, ensure_ascii=False))
    return path


__all__ = [
    "Breakage",
    "Build",
    "COLUMNS",
    "T0",
    "T1",
    "T2",
    "World",
    "code10",
    "page_code",
    "run_code",
    "world",
    "write",
]
