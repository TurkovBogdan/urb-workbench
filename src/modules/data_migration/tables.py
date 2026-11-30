"""The nine tables of a snapshot: what the import reads of each, how a row is checked before the
first write, and how it lands here.

``TABLES`` is in the order of dependencies — pages and runs before the result lines that join them,
groups before the researches filed in them, and down the tree — and a run walks it so.

**Checking** (``check_rows``) reads every row of every table before anything is written: its count
against the manifest; each value against what it is written into — a code is hex of ten characters
or more, a date is ``YYYY-MM-DD HH:MM:SS``, a status and a kind are of their lists, a text fits its
column here; every hard reference to a row the archive holds. Codes cut to ten characters must
stay apart: two runs under one code would merge, and a run has nothing else to be told by.

**Landing.** A code is its first ten characters, upper case — the 22 of a run and a page and the
ten of a research row alike — and so is a soft reference to a run (``search_code``). A page lands
by its url (``page_import_many``), and the run's map of pages (``Context.pages``) sends the result
lines and the sources to the page it landed on, a page found here included; a source whose page the
archive lacks keeps the page's own code, cut. Texts land as they are. A page with material lands
``done``, one without ``error``; a run left ``pending`` or ``processing`` at the snapshot lands
``error``: nothing wakes the reaper or the retry task of web search.
"""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.core.utils.date import datetime_from_agent
from src.modules.data_migration.archive import (
    ArchiveRefused,
    Snapshot,
    SnapshotReader,
    SnapshotTable,
)
from src.modules.data_migration.constants import (
    CODE_LEN,
    PIECE_ROWS,
    PIECE_ROWS_BODIES,
    PIECE_ROWS_PAGES,
    SNAPSHOT_STATUS_DONE,
    SNAPSHOT_STATUS_ERROR,
    SNAPSHOT_STATUSES,
)
from src.modules.data_migration.errors import (
    ARCHIVE_CODE_COLLISION,
    ARCHIVE_MANIFEST_INVALID,
    ARCHIVE_REFERENCE_BROKEN,
    ARCHIVE_ROW_INVALID,
    ARCHIVE_ROWS_MISMATCH,
)
from src.modules.research.constants import (
    DOC_STATUSES,
    NOTE_KINDS,
    RELEVANCE_MAX,
    RELEVANCE_MIN,
)
from src.modules.research.crud import imports as research
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceQuery,
)
from src.modules.web_search import service as web_search

Row = dict[str, Any]

PAGES = "web_search_page"
RUNS = "web_search_query"
RESULTS = "web_search_query_result"
GROUPS = "research_group"
RESEARCHES = "research_index"
AREAS = "research_area"
NOTES = "research_note"
QUERIES = "research_source_query"
SOURCES = "research_source_document"

_HEX = re.compile(r"[0-9a-fA-F]+")
# The range of ``INTEGER`` on PostgreSQL: SQLite would keep a wider number, PostgreSQL would refuse
# the row in the middle of the import.
_INTEGER_MIN = -(2**31)
_INTEGER_MAX = 2**31 - 1
_ABSENT = object()

# urb-research named a failed fetch by the outcome its scraper gave — mostly words of this
# installation's vocabulary — or by the class of the exception that broke the call to the engine.
# The classes are read the way ``call_failure`` of web search reads them: a timeout of the call,
# a call that did not reach the engine, an engine that answered with an error status.
_CALL_TIMEOUTS = frozenset({"ConnectTimeout", "ReadTimeout", "WriteTimeout", "PoolTimeout"})
_CALL_UNREACHED = frozenset(
    {"ConnectError", "ReadError", "WriteError", "RemoteProtocolError", "ProxyError"}
)
_ROUTE_OFF = "fetch_engine_disabled"

UNFINISHED_RUN = "The run was {status} when the urb-research snapshot was taken"
UNFINISHED_FETCH = "The fetch was under way when the urb-research snapshot was taken"


class Unfit(Exception):
    """A value the import cannot write as it is; ``field`` names it."""

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(reason)
        self.field = field


@dataclass
class Context:
    """What a run's pieces share: the archive; where each page of it landed here — the snapshot's
    code of a page → the code of its page here; the codes of the snapshot's runs."""

    reader: SnapshotReader
    snapshot: Snapshot
    pages: dict[str, str] = field(default_factory=dict)
    runs: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class Landed:
    """What became of a piece's rows: written; left because they are here already — the code, the
    pair or, for a page, the url; left because what they hang on is not here. ``dangling`` — of
    the rows written, those whose soft reference names a run or a page the archive does not hold
    (FORMAT.md asks to report them): they land with the code cut, and name nothing here."""

    added: int = 0
    skipped: int = 0
    missing: int = 0
    dangling: int = 0


@dataclass(frozen=True)
class Table:
    """A table of the snapshot as the import reads it.

    ``columns`` — what the import reads of a row, each listed by the manifest; ``text_column`` —
    the column it reads from the text files instead, which the manifest must name as moved there;
    ``check`` — whether a row's values fit what they are written into; ``references`` —
    ``(column, table)`` of each hard reference, NULL allowed where the column takes it;
    ``unique_codes`` — the codes cut to ten characters must stay apart; ``land`` — the piece
    written here.
    """

    name: str
    columns: tuple[str, ...]
    piece_rows: int
    check: Callable[[Row], None]
    land: Callable[[Context, list[Row]], Awaitable[Landed]]
    text_column: str | None = None
    references: tuple[tuple[str, str], ...] = ()
    unique_codes: bool = True


def short(code: str) -> str:
    """A code as it lives here: its first ten characters, upper case."""
    return code[:CODE_LEN].upper()


def moment(value: str | None) -> datetime | None:
    return None if value is None else datetime_from_agent(value)


def fetch_error_of(reason: str) -> str:
    """The code of this installation's vocabulary a fetch reason of urb-research stands for."""
    if reason in web_search.FETCH_ERRORS:
        return reason
    if reason in _CALL_TIMEOUTS:
        return web_search.ENGINE_TIMEOUT
    if reason in _CALL_UNREACHED:
        return web_search.ENGINE_UNREACHABLE
    if reason == _ROUTE_OFF:
        return web_search.ROUTE_UNAVAILABLE
    # An error status of the engine, and any outcome or exception nobody here knows — as
    # ``call_failure`` and the scraper's ``outcome_of`` read them.
    return web_search.ENGINE_ERROR


# ── checking ──────────────────────────────────────────────────────────────────


def check_rows(reader: SnapshotReader, snapshot: Snapshot) -> None:
    """Every row of every table, read before the first write: the manifest lists what the import
    reads, each table holds the rows it says, every value fits, every hard reference holds, the
    codes stay apart. ``ArchiveRefused`` names the first fault."""
    codes: dict[str, set[str]] = {}
    for table in TABLES:
        listed = _listed(snapshot, table)
        coded = "code" in table.columns
        seen: list[str] = []
        count = 0
        for count, row in enumerate(reader.rows(listed), start=1):
            where = {"table": table.name, "row": count}
            try:
                table.check(row)
            except Unfit as unfit:
                raise ArchiveRefused(
                    ARCHIVE_ROW_INVALID,
                    f"{table.name}, row {count}: {unfit.field} — {unfit}",
                    {**where, "field": unfit.field},
                ) from unfit
            _check_references(table, row, codes, where)
            if coded:
                seen.append(row["code"])
        if count != listed.rows:
            raise ArchiveRefused(
                ARCHIVE_ROWS_MISMATCH,
                f"{table.name} holds {count} rows, the manifest says {listed.rows}",
                {"table": table.name, "rows": count, "expected": listed.rows},
            )
        _check_codes_apart(table, seen)
        codes[table.name] = set(seen)


def _check_codes_apart(table: Table, codes: list[str]) -> None:
    """No code twice; and unless the table's rows are told apart by something else, no two codes
    that are one here once cut to ten characters."""
    twice = [code for code, times in Counter(codes).items() if times > 1]
    merged = [code for code, times in Counter(map(short, codes)).items() if times > 1]
    collision = twice or (merged if table.unique_codes else [])
    if collision:
        raise ArchiveRefused(
            ARCHIVE_CODE_COLLISION,
            f"{table.name}: two rows would land under one code, {short(collision[0])}",
            {"table": table.name, "code": short(collision[0])},
        )


def _listed(snapshot: Snapshot, table: Table) -> SnapshotTable:
    listed = snapshot.tables.get(table.name)
    if listed is None:
        raise ArchiveRefused(
            ARCHIVE_MANIFEST_INVALID,
            f"The manifest lists no table {table.name}",
            {"field": f"tables.{table.name}"},
        )
    for column in table.columns:
        if column not in listed.columns:
            raise ArchiveRefused(
                ARCHIVE_MANIFEST_INVALID,
                f"The manifest lists no column {table.name}.{column}",
                {"field": f"tables.{table.name}.columns.{column}"},
            )
    if table.text_column is not None and listed.text_column != table.text_column:
        raise ArchiveRefused(
            ARCHIVE_MANIFEST_INVALID,
            f"The manifest does not move {table.name}.{table.text_column} into text files",
            {"field": f"tables.{table.name}.text_column"},
        )
    return listed


def _check_references(
    table: Table, row: Row, codes: Mapping[str, set[str]], where: Mapping[str, Any]
) -> None:
    for column, target in table.references:
        value = row[column]
        if value is None or value in codes[target]:
            continue
        raise ArchiveRefused(
            ARCHIVE_REFERENCE_BROKEN,
            f"{table.name}, row {where['row']}: {column} {value} is not in {target}",
            {**where, "field": column, "code": value, "target": target},
        )


def _value(row: Row, name: str) -> Any:
    value = row.get(name, _ABSENT)
    if value is _ABSENT:
        raise Unfit(name, "the row has no such key")
    return value


def _code(row: Row, name: str, *, nullable: bool = False) -> None:
    value = _value(row, name)
    if value is None and nullable:
        return
    if not (isinstance(value, str) and len(value) >= CODE_LEN and _HEX.fullmatch(value)):
        raise Unfit(name, f"not a code of {CODE_LEN} hex characters or more")


def _moment(row: Row, name: str, *, nullable: bool = False) -> None:
    value = _value(row, name)
    if value is None and nullable:
        return
    try:
        datetime_from_agent(value)
    except (TypeError, ValueError) as error:
        raise Unfit(name, "not a date of the form YYYY-MM-DD HH:MM:SS") from error


def _width(model: type, column: str) -> int | None:
    """How many characters a column here takes; ``None`` — no cap."""
    return getattr(model.__table__.columns[column].type, "length", None)


def _text(row: Row, name: str, *, nullable: bool = False, model: type | None = None) -> None:
    """A string the base stores; with ``model`` — one that fits the column of that name here."""
    value = _value(row, name)
    if value is None and nullable:
        return
    if not isinstance(value, str):
        raise Unfit(name, "not a string")
    _storable(name, value)
    _fits(name, value, None if model is None else _width(model, name))


def _storable(name: str, value: str) -> None:
    """Refuse what a base would refuse half-way through the import: U+0000, which PostgreSQL does
    not store, and a lone surrogate, which a JSON escape can carry and no UTF-8 can."""
    if "\x00" in value:
        raise Unfit(name, "holds U+0000")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise Unfit(name, "holds a lone surrogate") from error


def _object(row: Row, name: str) -> None:
    """A JSON object or NULL — what this installation reads the column back as — with every text
    in it storable."""
    value = _value(row, name)
    if value is None:
        return
    if not isinstance(value, dict):
        raise Unfit(name, "not a JSON object")
    unseen: list[Any] = [value]
    while unseen:
        item = unseen.pop()
        if isinstance(item, str):
            _storable(name, item)
        elif isinstance(item, dict):
            unseen.extend(item.keys())
            unseen.extend(item.values())
        elif isinstance(item, list):
            unseen.extend(item)


def _fits(name: str, value: str, width: int | None) -> None:
    if width is not None and len(value) > width:
        raise Unfit(name, f"{len(value)} characters, the column here takes {width}")


def _one_of(row: Row, name: str, choices: Iterable[str]) -> None:
    allowed = tuple(choices)
    if _value(row, name) not in allowed:
        raise Unfit(name, f"not one of {', '.join(allowed)}")


def _whole(
    row: Row,
    name: str,
    *,
    nullable: bool = False,
    low: int = _INTEGER_MIN,
    high: int = _INTEGER_MAX,
) -> None:
    value = _value(row, name)
    if value is None and nullable:
        return
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise Unfit(name, f"not a whole number from {low} to {high}")


def _number(row: Row, name: str) -> None:
    value = _value(row, name)
    if value is not None and (not isinstance(value, int | float) or isinstance(value, bool)):
        raise Unfit(name, "not a number")


def _check_page(row: Row) -> None:
    _code(row, "code")
    _one_of(row, "status", SNAPSHOT_STATUSES)
    _text(row, "fetch_engine", nullable=True, model=web_search.WebSearchPageFetch)
    _text(row, "url")
    _text(row, "title", nullable=True)
    _text(row, "error", nullable=True)
    _moment(row, "fetched_at", nullable=True)
    _moment(row, "created_at")
    _moment(row, "updated_at")


def _check_run(row: Row) -> None:
    _code(row, "code")
    _text(row, "search_engine", model=web_search.WebSearch)
    _text(row, "fetch_engine")
    route = _route(row["fetch_engine"]) or ""
    _fits("fetch_engine", route, _width(web_search.WebSearch, "fetch_route"))
    _one_of(row, "status", SNAPSHOT_STATUSES)
    _text(row, "query")
    _object(row, "params")
    _text(row, "error", nullable=True)
    _moment(row, "finished_at", nullable=True)
    _moment(row, "created_at")
    _moment(row, "updated_at")


def _check_result(row: Row) -> None:
    _code(row, "query_code")
    _code(row, "page_code")
    _whole(row, "rank", nullable=True)
    _number(row, "score")
    _text(row, "summary", nullable=True)
    _object(row, "meta")
    _moment(row, "created_at")


def _check_group(row: Row) -> None:
    _code(row, "code")
    for name in ("title", "description", "icon", "color"):
        _text(row, name, model=ResearchGroup)
    _whole(row, "sort")
    _moment(row, "created_at")
    _moment(row, "updated_at")


def _check_research(row: Row) -> None:
    _code(row, "code")
    _code(row, "group_code", nullable=True)
    for name in ("title", "description"):
        _text(row, name, model=Research)
    _moment(row, "created_at")
    _moment(row, "updated_at")


def _check_area(row: Row) -> None:
    _code(row, "code")
    _code(row, "research_code")
    for name in ("title", "description", "objective", "scope", "expectations"):
        _text(row, name, model=ResearchArea)
    _moment(row, "created_at")
    _moment(row, "updated_at")


def _check_note(row: Row) -> None:
    _code(row, "code")
    _code(row, "research_code")
    _one_of(row, "kind", NOTE_KINDS)
    for name in ("title", "description"):
        _text(row, name, model=ResearchNote)
    _moment(row, "created_at")
    _moment(row, "updated_at")


def _check_query(row: Row) -> None:
    _code(row, "code")
    _code(row, "research_code")
    _code(row, "area_code")
    _code(row, "search_code")
    _text(row, "query", model=ResearchSourceQuery)
    _moment(row, "created_at")


def _check_source(row: Row) -> None:
    _code(row, "code")
    for name in ("research_code", "area_code", "query_code", "page_code"):
        _code(row, name)
    _one_of(row, "status", DOC_STATUSES)
    _whole(row, "relevance", nullable=True, low=RELEVANCE_MIN, high=RELEVANCE_MAX)
    _text(row, "summary")
    _text(row, "note")
    _moment(row, "created_at")
    _moment(row, "updated_at")


# ── landing ───────────────────────────────────────────────────────────────────


def _route(fetch_engine: str | None) -> str | None:
    """The route a run fetched by, without the connection of the other installation — its id
    names nothing here."""
    if not fetch_engine:
        return None
    return fetch_engine.split(":", 1)[0] or None


async def _texts(context: Context, table: str, rows: list[Row]) -> dict[str, str]:
    listed = context.snapshot.tables[table]
    return await asyncio.to_thread(context.reader.texts, listed, [row["code"] for row in rows])


def _page(row: Row, body: str | None) -> web_search.PageImport:
    updated_at = datetime_from_agent(row["updated_at"])
    fetched_at = moment(row["fetched_at"])
    reason = row["error"]
    unfinished = row["status"] not in (SNAPSHOT_STATUS_DONE, SNAPSHOT_STATUS_ERROR)
    if reason:
        error, error_text = fetch_error_of(reason), reason
    elif unfinished:
        error, error_text = web_search.ABANDONED, UNFINISHED_FETCH
    elif body is not None:
        error, error_text = None, None
    else:
        error, error_text = web_search.FETCH_FAILED, None
    succeeded_at = fetched_at if error is None else None
    return web_search.PageImport(
        code=short(row["code"]),
        url=row["url"],
        title=row["title"],
        status=web_search.STATUS_ERROR if body is None else web_search.STATUS_DONE,
        status_at=updated_at,
        body=body,
        fetched_at=fetched_at,
        created_at=datetime_from_agent(row["created_at"]),
        updated_at=updated_at,
        attempt=web_search.AttemptImport(
            fetch_engine=row["fetch_engine"] or "",
            error=error,
            error_text=error_text,
            finished_at=succeeded_at or updated_at,
        ),
    )


async def _land_pages(context: Context, rows: list[Row]) -> Landed:
    bodies = await _texts(context, PAGES, rows)
    pages = [_page(row, bodies.get(row["code"])) for row in rows]
    landings = await web_search.page_import_many(pages)
    for row, landing in zip(rows, landings, strict=True):
        if landing.code is not None:
            context.pages[row["code"]] = landing.code
    return Landed(
        added=sum(landing.created for landing in landings),
        skipped=sum(landing.code is not None and not landing.created for landing in landings),
        missing=sum(landing.code is None for landing in landings),
    )


def _run(row: Row) -> web_search.SearchImport:
    status = row["status"]
    closed = status in (SNAPSHOT_STATUS_DONE, SNAPSHOT_STATUS_ERROR)
    updated_at = datetime_from_agent(row["updated_at"])
    if not closed:
        error_text = UNFINISHED_RUN.format(status=status)
    elif status == SNAPSHOT_STATUS_ERROR:
        error_text = row["error"]
    else:
        error_text = None
    return web_search.SearchImport(
        code=short(row["code"]),
        search_engine=row["search_engine"],
        fetch_route=_route(row["fetch_engine"]),
        # A run left pending or processing is closed: an error, with what it was in the text.
        status=web_search.STATUS_DONE if status == SNAPSHOT_STATUS_DONE else web_search.STATUS_ERROR,
        status_at=moment(row["finished_at"]) or updated_at,
        query=row["query"],
        params=row["params"],
        error_text=error_text,
        created_at=datetime_from_agent(row["created_at"]),
        updated_at=updated_at,
    )


async def _land_runs(context: Context, rows: list[Row]) -> Landed:
    added = await web_search.search_import_many([_run(row) for row in rows])
    context.runs.update(row["code"] for row in rows)
    return Landed(added=len(added), skipped=len(rows) - len(added))


async def _land_results(context: Context, rows: list[Row]) -> Landed:
    lines = [
        web_search.ResultImport(
            search_code=short(row["query_code"]),
            page_code=context.pages[row["page_code"]],
            # urb-research ordered a run's results by ``rank, id``, and SQLite puts NULL first.
            rank=0 if row["rank"] is None else row["rank"],
            score=row["score"],
            summary=row["summary"],
            meta=row["meta"],
            created_at=datetime_from_agent(row["created_at"]),
        )
        for row in rows
        if row["page_code"] in context.pages
    ]
    landed = await web_search.result_import_many(lines)
    return Landed(
        added=landed.added,
        skipped=landed.existing,
        missing=landed.missing + len(rows) - len(lines),
    )


def _dated(row: Row, *names: str) -> dict[str, datetime]:
    return {name: datetime_from_agent(row[name]) for name in names or _DATES}


def _landed(imported: research.Imported, *, dangling: int = 0) -> Landed:
    return Landed(
        added=len(imported.added),
        skipped=len(imported.existing),
        missing=len(imported.orphans),
        dangling=dangling,
    )


async def _land_groups(context: Context, rows: list[Row]) -> Landed:
    groups = [
        {
            "code": short(row["code"]),
            "title": row["title"],
            "description": row["description"],
            "icon": row["icon"],
            "color": row["color"],
            "sort": row["sort"],
            **_dated(row),
        }
        for row in rows
    ]
    return _landed(await research.group_import_many(groups))


async def _land_researches(context: Context, rows: list[Row]) -> Landed:
    bodies = await _texts(context, RESEARCHES, rows)
    researches = [
        {
            "code": short(row["code"]),
            "group_code": None if row["group_code"] is None else short(row["group_code"]),
            "title": row["title"],
            "description": row["description"],
            "body": bodies.get(row["code"], ""),
            **_dated(row),
        }
        for row in rows
    ]
    return _landed(await research.research_import_many(researches))


async def _land_areas(context: Context, rows: list[Row]) -> Landed:
    bodies = await _texts(context, AREAS, rows)
    areas = [
        {
            "code": short(row["code"]),
            "research_code": short(row["research_code"]),
            "title": row["title"],
            "description": row["description"],
            "objective": row["objective"],
            "scope": row["scope"],
            "expectations": row["expectations"],
            "body": bodies.get(row["code"], ""),
            **_dated(row),
        }
        for row in rows
    ]
    return _landed(await research.area_import_many(areas))


async def _land_notes(context: Context, rows: list[Row]) -> Landed:
    bodies = await _texts(context, NOTES, rows)
    notes = [
        {
            "code": short(row["code"]),
            "research_code": short(row["research_code"]),
            "kind": row["kind"],
            "title": row["title"],
            "description": row["description"],
            "body": bodies.get(row["code"], ""),
            **_dated(row),
        }
        for row in rows
    ]
    return _landed(await research.note_import_many(notes))


async def _land_queries(context: Context, rows: list[Row]) -> Landed:
    queries = [
        {
            "code": short(row["code"]),
            "research_code": short(row["research_code"]),
            "area_code": short(row["area_code"]),
            "search_code": short(row["search_code"]),
            "query": row["query"],
            # A search is never edited after it is made: it has no ``updated_at``.
            **_dated(row, "created_at"),
        }
        for row in rows
    ]
    imported = await research.source_query_import_many(queries)
    runless = {short(row["code"]) for row in rows if row["search_code"] not in context.runs}
    return _landed(imported, dangling=len(runless.intersection(imported.added)))


async def _land_sources(context: Context, rows: list[Row]) -> Landed:
    sources = [
        {
            "code": short(row["code"]),
            "research_code": short(row["research_code"]),
            "area_code": short(row["area_code"]),
            "query_code": short(row["query_code"]),
            "page_code": context.pages.get(row["page_code"]) or short(row["page_code"]),
            "status": row["status"],
            "relevance": row["relevance"],
            "summary": row["summary"],
            "note": row["note"],
            **_dated(row),
        }
        for row in rows
    ]
    imported = await research.source_document_import_many(sources)
    pageless = {short(row["code"]) for row in rows if row["page_code"] not in context.pages}
    return _landed(imported, dangling=len(pageless.intersection(imported.added)))


_DATES = ("created_at", "updated_at")

TABLES: tuple[Table, ...] = (
    Table(
        PAGES,
        ("code", "status", "fetch_engine", "url", "title", "error", "fetched_at", *_DATES),
        PIECE_ROWS_PAGES,
        _check_page,
        _land_pages,
        text_column="body",
        # Two pages whose codes begin alike land apart: a page is told by its url (``land``).
        unique_codes=False,
    ),
    Table(
        RUNS,
        ("code", "search_engine", "fetch_engine", "status", "query", "params", "error", "finished_at",
         *_DATES),
        PIECE_ROWS,
        _check_run,
        _land_runs,
    ),
    Table(
        RESULTS,
        ("query_code", "page_code", "rank", "score", "summary", "meta", "created_at"),
        PIECE_ROWS,
        _check_result,
        _land_results,
        references=(("query_code", RUNS), ("page_code", PAGES)),
        unique_codes=False,
    ),
    Table(
        GROUPS,
        ("code", "title", "description", "icon", "color", "sort", *_DATES),
        PIECE_ROWS,
        _check_group,
        _land_groups,
    ),
    Table(
        RESEARCHES,
        ("code", "group_code", "title", "description", *_DATES),
        PIECE_ROWS_BODIES,
        _check_research,
        _land_researches,
        text_column="body",
        references=(("group_code", GROUPS),),
    ),
    Table(
        AREAS,
        ("code", "research_code", "title", "description", "objective", "scope", "expectations",
         *_DATES),
        PIECE_ROWS_BODIES,
        _check_area,
        _land_areas,
        text_column="body",
        references=(("research_code", RESEARCHES),),
    ),
    Table(
        NOTES,
        ("code", "research_code", "kind", "title", "description", *_DATES),
        PIECE_ROWS_BODIES,
        _check_note,
        _land_notes,
        text_column="body",
        references=(("research_code", RESEARCHES),),
    ),
    Table(
        QUERIES,
        ("code", "research_code", "area_code", "search_code", "query", "created_at"),
        PIECE_ROWS,
        _check_query,
        _land_queries,
        references=(("research_code", RESEARCHES), ("area_code", AREAS)),
    ),
    Table(
        SOURCES,
        ("code", "research_code", "area_code", "query_code", "page_code", "status", "relevance",
         "summary", "note", *_DATES),
        PIECE_ROWS,
        _check_source,
        _land_sources,
        references=(("research_code", RESEARCHES), ("area_code", AREAS), ("query_code", QUERIES)),
    ),
)

__all__ = [
    "TABLES",
    "Context",
    "Landed",
    "Table",
    "check_rows",
    "fetch_error_of",
    "moment",
    "short",
]
