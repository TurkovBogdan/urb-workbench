"""An import over the tables: the copy first, the rows of every table landing by the manifest's
count less what is here already, codes cut to ten characters, texts as they came, the links of
sources and result lines to their pages kept; a second import changes nothing, a stopped one is
finished by the next, and nothing it lays down wakes the background tasks of web search."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from src.core.backup import BackupRefused
from src.core.database import session_scope, write_scope
from src.core.utils.hashing import text_hash
from src.modules.data_migration import runs, tables
from src.modules.data_migration.archive import ArchiveRefused
from src.modules.data_migration.tables import TABLES, short
from src.modules.research.models import (
    Research,
    ResearchArea,
    ResearchGroup,
    ResearchNote,
    ResearchSourceDocument,
    ResearchSourceQuery,
)
from src.modules.web_search import settings as web_search_settings
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.models import (
    WebSearch,
    WebSearchPage,
    WebSearchPageBody,
    WebSearchPageFetch,
    WebSearchResult,
)
from src.modules.web_search.providers import registry
from src.modules.web_search.providers.base import FetchEngine, FetchOutcome
from src.modules.web_search.services.fetch_routes import NO_FALLBACK
from src.modules.web_search.services.fetching import retry_waiting
from src.modules.web_search.services.reaper import reap
from src.modules.web_search.urls import canonical_url, url_hash

from tests.modules.data_migration import snapshots
from tests.modules.data_migration.conftest import imported, upload, walk

pytestmark = pytest.mark.db

TABLE_MODELS = {
    "web_search_page": WebSearchPage,
    "web_search_query": WebSearch,
    "web_search_query_result": WebSearchResult,
    "research_group": ResearchGroup,
    "research_index": Research,
    "research_area": ResearchArea,
    "research_note": ResearchNote,
    "research_source_query": ResearchSourceQuery,
    "research_source_document": ResearchSourceDocument,
}

# What the world lands as on an empty base: two finds of one resource make one page, and the
# result line and the source over the second find are the first one's pair.
WORLD_LANDS = {
    "web_search_page": (7, 6, 1, 0),
    "web_search_query": (3, 3, 0, 0),
    "web_search_query_result": (5, 4, 1, 0),
    "research_group": (2, 2, 0, 0),
    "research_index": (3, 3, 0, 0),
    "research_area": (3, 3, 0, 0),
    "research_note": (2, 2, 0, 0),
    "research_source_query": (3, 3, 0, 0),
    "research_source_document": (6, 5, 1, 0),
}


async def rows_of(model) -> list[Any]:
    async with session_scope() as s:
        return list((await s.execute(select(model))).scalars().all())


async def count_of(model) -> int:
    return len(await rows_of(model))


async def everything() -> dict[str, list[tuple]]:
    """Every row of every table the import writes, as plain values — to compare two states."""
    state: dict[str, list[tuple]] = {}
    for model in (*TABLE_MODELS.values(), WebSearchPageBody, WebSearchPageFetch):
        columns = list(model.__table__.columns)
        async with session_scope() as s:
            found = await s.execute(select(*columns).order_by(*model.__table__.primary_key.columns))
        state[model.__tablename__] = [tuple(row) for row in found.all()]
    return state


def by_table(pieces: list[runs.Piece]) -> dict[str, tuple[int, int, int, int]]:
    """``table → (processed, added, skipped, missing)`` over every piece."""
    totals: dict[str, list[int]] = {}
    for piece in pieces:
        if piece.table is None:
            continue
        counts = totals.setdefault(piece.table, [0, 0, 0, 0])
        for index, value in enumerate((piece.processed, piece.added, piece.skipped, piece.missing)):
            counts[index] += value
    return {table: tuple(counts) for table, counts in totals.items()}


async def page_by_url(url: str) -> WebSearchPage:
    key = url_hash(canonical_url(url))
    async with session_scope() as s:
        return (await s.execute(select(WebSearchPage).where(WebSearchPage.url_hash == key))).scalar_one()


async def attempts_of(page_code: str) -> list[WebSearchPageFetch]:
    async with session_scope() as s:
        found = await s.execute(
            select(WebSearchPageFetch).where(WebSearchPageFetch.page_code == page_code)
        )
        return list(found.scalars().all())


async def get(model, code: str):
    async with session_scope() as s:
        return await s.get(model, code)


# ── the copy, and refusals that write nothing ────────────────────────────────


async def test_the_import_starts_with_the_copy(db, copies, world_archive):
    path, _ = world_archive

    run = await runs.run_start(await upload(path))

    assert copies.taken == [run.backup]
    assert await count_of(WebSearchPage) == 0


async def nothing_written() -> bool:
    return all(rows == [] for rows in (await everything()).values())


def uploaded_files(uploads_folder: Path) -> list[Path]:
    folder = uploads_folder / "data_migration" / "import"
    return sorted(folder.iterdir()) if folder.is_dir() else []


async def test_a_refused_copy_starts_no_import_and_keeps_the_upload(db, copies, world_archive):
    path, _ = world_archive
    upload_id = await upload(path)
    copies.refusal = "DB_PATH=:memory: — there is nothing on disk to copy"

    with pytest.raises(BackupRefused):
        await runs.run_start(upload_id)

    with pytest.raises(runs.RunNotFoundError):
        runs.run_get("ANYTHING")
    assert runs.UPLOADS.get(upload_id).path.is_file()
    assert await nothing_written()


async def test_a_refused_archive_writes_nothing_takes_no_copy_and_drops_its_upload(
    db, copies, tmp_path, uploads_folder
):
    build, _ = snapshots.world()
    build.rows["research_note"][0]["kind"] = "rumour"
    upload_id = await upload(snapshots.write(tmp_path / "broken.urbk", build))

    with pytest.raises(ArchiveRefused):
        await runs.run_start(upload_id)

    assert copies.taken == []
    assert await nothing_written()
    assert uploaded_files(uploads_folder) == []


# ── what lands ────────────────────────────────────────────────────────────────


async def test_every_table_lands_its_manifest_count_less_what_is_here_already(
    db, copies, world_archive
):
    path, _ = world_archive

    run, pieces = await imported(path)

    assert by_table(pieces) == WORLD_LANDS
    for name, (processed, added, skipped, missing) in WORLD_LANDS.items():
        assert processed == added + skipped + missing
        assert await count_of(TABLE_MODELS[name]) == added, name
    assert [progress.table.name for progress in run.tables] == [table.name for table in TABLES]
    assert pieces[-1].finished


def pieces_of(rows: int) -> tuple[tables.Table, ...]:
    return tuple(replace(table, piece_rows=rows) for table in TABLES)


async def test_pieces_go_table_by_table_in_the_order_of_dependencies(
    db, copies, world_archive, monkeypatch
):
    path, _ = world_archive
    monkeypatch.setattr(runs, "TABLES", pieces_of(2))

    _, pieces = await imported(path)

    order = [piece.table for piece in pieces]
    assert order == sorted(order, key=[table.name for table in TABLES].index)
    assert max(piece.processed for piece in pieces) == 2
    assert [piece.done for piece in pieces if piece.table == "web_search_page"] == [
        False,
        False,
        False,
        True,
    ]
    assert by_table(pieces) == WORLD_LANDS


async def test_codes_land_cut_to_ten_characters_upper_case(db, copies, world_archive):
    path, world = world_archive

    await imported(path)

    assert {run.code for run in await rows_of(WebSearch)} == {short(code) for code in world.runs.values()}
    page_a = await page_by_url(snapshots.URL_A)
    assert page_a.code == world.pages["a"][:10].upper()
    assert {row.code for row in await rows_of(Research)} == {
        code.upper() for code in world.researches.values()
    }
    queries = {row.code: row for row in await rows_of(ResearchSourceQuery)}
    assert queries[world.queries["q1"].upper()].search_code == short(world.runs["done"])
    # The run of q3 is not in the archive: the soft reference keeps its code, cut.
    assert queries[world.queries["q3"].upper()].search_code == short(world.missing_run)
    research_x1 = await get(Research, world.researches["x1"].upper())
    assert research_x1.group_code == world.groups["one"].upper()


async def test_texts_land_byte_for_byte(db, copies, world_archive):
    path, world = world_archive
    build, _ = snapshots.world()

    await imported(path)

    research_x1 = await get(Research, world.researches["x1"].upper())
    assert research_x1.body == build.texts["research_index"][world.researches["x1"]]
    assert "SEARCH@" + world.runs["done"] in research_x1.body
    assert "\x0b" in research_x1.body and chr(0x2028) in research_x1.body
    note = await get(ResearchNote, world.notes["n1"].upper())
    assert note.body == research_x1.body
    assert (await get(ResearchNote, world.notes["n2"].upper())).body == ""
    assert (await get(ResearchArea, world.areas["a2"].upper())).body == ""
    group = await get(ResearchGroup, world.groups["one"].upper())
    assert group.description == f"Group one, see RESEARCH@{world.researches['x1']}"
    sources = {row.code: row for row in await rows_of(ResearchSourceDocument)}
    s1 = sources[world.sources["s1"].upper()]
    assert s1.summary == snapshots.LONG_SUMMARY and s1.note == "Useful\x14 note"
    assert sources[world.sources["s2"].upper()].note == snapshots.NOTE_WITH_SEPARATORS
    page_a = await page_by_url(snapshots.URL_A)
    async with session_scope() as s:
        body = await s.get(WebSearchPageBody, page_a.code)
    assert body.body == snapshots.BODY_A
    results = await rows_of(WebSearchResult)
    assert snapshots.LONG_SUMMARY in {row.summary for row in results}


async def test_sources_and_result_lines_keep_their_pages(db, copies, world_archive):
    path, world = world_archive

    await imported(path)

    pages = {name: await page_by_url(url) for name, url in (
        ("a", snapshots.URL_A),
        ("b", snapshots.URL_B),
        ("c", snapshots.URL_C),
        ("d", snapshots.URL_D),
    )}
    assert (await page_by_url(snapshots.URL_D_TRACKED)).code == pages["d"].code
    sources = {row.code: row for row in await rows_of(ResearchSourceDocument)}
    assert sources[world.sources["s1"].upper()].page_code == pages["a"].code
    assert sources[world.sources["s2"].upper()].page_code == pages["d"].code
    assert sources[world.sources["s4"].upper()].page_code == pages["b"].code
    assert sources[world.sources["s6"].upper()].page_code == pages["c"].code
    # The second find of D in the same search is the pair of s2: it is not written.
    assert world.sources["s3"].upper() not in sources
    # The page of s5 is not in the archive: the soft reference keeps its code, cut.
    assert sources[world.sources["s5"].upper()].page_code == short(world.missing_page)
    lines = {(row.search_code, row.page_code): row for row in await rows_of(WebSearchResult)}
    assert set(lines) == {
        (short(world.runs["done"]), pages["a"].code),
        (short(world.runs["done"]), pages["d"].code),
        (short(world.runs["failed"]), pages["b"].code),
        (short(world.runs["pending"]), pages["c"].code),
    }
    # urb-research put a line without a rank first: here its rank is 0.
    assert lines[(short(world.runs["failed"]), pages["b"].code)].rank == 0


async def test_the_chain_of_a_source_is_its_parents(db, copies, world_archive):
    path, world = world_archive

    await imported(path)

    for source in await rows_of(ResearchSourceDocument):
        query = await get(ResearchSourceQuery, source.query_code)
        area = await get(ResearchArea, query.area_code)
        assert (source.research_code, source.area_code) == (area.research_code, area.code)


# ── what is here already ──────────────────────────────────────────────────────


async def test_a_page_whose_url_is_here_is_reused(db, copies, world_archive):
    path, world = world_archive
    here = await page_crud.page_upsert(snapshots.URL_A, title="Found by a search here")

    await imported(path)

    assert (await page_by_url(snapshots.URL_A)).code == here.code
    sources = {row.code: row for row in await rows_of(ResearchSourceDocument)}
    assert sources[world.sources["s1"].upper()].page_code == here.code
    page = await get(WebSearchPage, here.code)
    assert page.title == "Found by a search here"
    assert await attempts_of(here.code) == []


async def test_a_page_whose_code_another_page_holds_takes_a_free_one(db, copies, world_archive):
    path, world = world_archive
    elsewhere = await page_crud.page_upsert("https://elsewhere.example/page")
    taken = world.pages["a"][:10].upper()
    async with write_scope() as s:
        page = await s.get(WebSearchPage, elsewhere.code)
        page.code = taken

    await imported(path)

    page_a = await page_by_url(snapshots.URL_A)
    assert page_a.code != taken
    sources = {row.code: row for row in await rows_of(ResearchSourceDocument)}
    assert sources[world.sources["s1"].upper()].page_code == page_a.code


async def test_two_pages_whose_codes_begin_alike_land_apart(db, copies, tmp_path):
    build, world = snapshots.world()
    first = build.rows["web_search_page"][0]
    twin = {**first, "code": first["code"][:10] + "e" * 12, "url": "https://example.com/twin"}
    build.add("web_search_page", twin, "Twin material")

    await imported(snapshots.write(tmp_path / "twins.urbk", build))

    page_a = await page_by_url(snapshots.URL_A)
    page_twin = await page_by_url("https://example.com/twin")
    assert page_a.code == short(first["code"])
    assert page_twin.code != page_a.code


async def test_a_row_whose_code_is_here_is_skipped_not_written_over(db, copies, world_archive):
    path, world = world_archive
    code = world.researches["x3"].upper()
    async with write_scope() as s:
        s.add(Research(code=code, title="Kept as it is", description="", body="Here"))

    _, pieces = await imported(path)

    research = await get(Research, code)
    assert (research.title, research.body) == ("Kept as it is", "Here")
    assert by_table(pieces)["research_index"] == (3, 2, 1, 0)
    # Its areas, notes and searches land under it.
    assert (await get(ResearchArea, world.areas["a3"].upper())).research_code == code


async def test_a_run_whose_code_is_here_is_taken_for_the_archive_s(db, copies, world_archive):
    """A run has nothing but its code to be told by: a run here under the same ten characters is
    the archive's run for the import — kept as it is, and the result lines land on it. Two
    different runs meeting so is a 40-bit coincidence; the stand-in below forces it."""
    path, world = world_archive
    code = short(world.runs["done"])
    async with write_scope() as s:
        s.add(
            WebSearch(
                code=code, search_engine="tavily", status="done", query="here", created_at=datetime(2026, 1, 1)
            )
        )

    _, pieces = await imported(path)

    assert (await get(WebSearch, code)).query == "here"
    assert by_table(pieces)["web_search_query"] == (3, 2, 1, 0)
    lines = [row for row in await rows_of(WebSearchResult) if row.search_code == code]
    assert len(lines) == 2


async def test_a_piece_crosses_the_chunks_of_its_table(db, copies, tmp_path, monkeypatch):
    """Chunks of two rows, pieces of three: the cursor carries on from one chunk into the next."""
    build, _ = snapshots.world()
    monkeypatch.setattr(runs, "TABLES", pieces_of(3))

    _, pieces = await imported(snapshots.write(tmp_path / "chunks.urbk", build, chunk_rows=2))

    assert by_table(pieces) == WORLD_LANDS
    assert {piece.processed for piece in pieces if piece.table == "web_search_page"} == {3, 1}


async def test_a_piece_holds_no_more_text_than_its_budget(db, copies, world_archive, monkeypatch):
    """The texts of a piece are read at once: a budget cuts a piece of large texts short, and a
    text above the budget still goes, alone."""
    path, _ = world_archive
    monkeypatch.setattr(runs, "PIECE_TEXT_BYTES", 20)

    _, pieces = await imported(path)

    page_pieces = [piece.processed for piece in pieces if piece.table == "web_search_page"]
    assert max(page_pieces) <= 2
    assert sum(page_pieces) == 7
    assert by_table(pieces) == WORLD_LANDS


async def test_soft_references_to_what_the_archive_lacks_are_counted(db, copies, world_archive):
    """FORMAT.md asks to report the orphans of the soft references: the search whose run the
    archive lacks and the source whose page it lacks land, and are counted apart."""
    path, _ = world_archive

    _, pieces = await imported(path)

    dangling = {
        piece.table: piece.dangling for piece in pieces if piece.table and piece.dangling
    }
    assert dangling == {"research_source_query": 1, "research_source_document": 1}


async def test_a_page_and_a_run_caught_mid_work_land_settled(db, copies, tmp_path):
    """The snapshot caught a page being fetched again with its material from before, and a run in
    processing: the page keeps its material and its attempt says it was cut off; the run closes."""
    build, world = snapshots.world()
    page_d = next(row for row in build.rows["web_search_page"] if row["code"] == world.pages["d"])
    page_d["status"] = "pending"
    run = next(row for row in build.rows["web_search_query"] if row["code"] == world.runs["failed"])
    run.update(status="processing", error=None, finished_at=None)

    await imported(snapshots.write(tmp_path / "mid-work.urbk", build))

    stored = await page_by_url(snapshots.URL_D)
    assert stored.status == "done"
    [attempt] = await attempts_of(stored.code)
    assert (attempt.error, attempt.error_text) == ("abandoned", tables.UNFINISHED_FETCH)
    closed = await get(WebSearch, short(world.runs["failed"]))
    assert (closed.status, closed.error_text) == (
        "error",
        tables.UNFINISHED_RUN.format(status="processing"),
    )


async def test_tables_without_rows_are_walked_by_nothing(db, copies, tmp_path):
    build, _ = snapshots.world()
    for table in ("research_note", "research_group"):
        build.rows[table] = []
        build.texts.pop(table, None)
    for row in build.rows["research_index"]:
        row["group_code"] = None

    _, pieces = await imported(snapshots.write(tmp_path / "sparse.urbk", build))

    assert pieces[-1].finished
    assert "research_note" not in by_table(pieces)
    assert await count_of(ResearchNote) == 0
    assert await count_of(Research) == 3


async def test_an_archive_without_rows_finishes_at_its_first_piece(db, copies, tmp_path):
    empty = snapshots.Build()

    run, pieces = await imported(snapshots.write(tmp_path / "empty.urbk", empty))

    assert [(piece.table, piece.finished) for piece in pieces] == [(None, True)]
    assert run.finished
    assert await nothing_written()


async def test_a_second_import_of_the_same_archive_changes_nothing(db, copies, world_archive):
    path, _ = world_archive
    await imported(path)
    first = await everything()

    _, pieces = await imported(path)

    assert await everything() == first
    assert all(piece.added == 0 for piece in pieces)
    assert {table: counts[1] for table, counts in by_table(pieces).items()} == {
        table: 0 for table in WORLD_LANDS
    }


async def test_a_stopped_import_is_finished_by_the_next_run(db, copies, world_archive, monkeypatch):
    path, _ = world_archive
    monkeypatch.setattr(runs, "TABLES", pieces_of(2))
    upload_id = await upload(path)
    stopped = await runs.run_start(upload_id)
    await walk(stopped, pieces=5)

    assert runs.UPLOADS.get(upload_id).path.is_file()
    run = await runs.run_start(upload_id)
    pieces = await walk(run)

    assert pieces[-1].finished
    for name, (_, added, _, _) in WORLD_LANDS.items():
        assert await count_of(TABLE_MODELS[name]) == added, name


async def test_the_upload_is_removed_when_the_import_is_over(
    db, copies, world_archive, uploads_folder
):
    path, _ = world_archive
    upload_id = await upload(path)
    run = await runs.run_start(upload_id)
    assert uploaded_files(uploads_folder) != []

    pieces = await walk(run)

    assert pieces[-1].finished
    assert uploaded_files(uploads_folder) == []
    # A piece asked after the end is told the run is over.
    assert (await runs.run_piece(run.code)).finished


async def test_a_new_run_takes_the_place_of_the_last(db, copies, world_archive):
    path, _ = world_archive
    upload_id = await upload(path)
    first = await runs.run_start(upload_id)
    await runs.run_start(upload_id)

    with pytest.raises(runs.RunNotFoundError):
        await runs.run_piece(first.code)


async def test_a_failed_piece_ends_its_run_and_the_next_run_goes_on(
    db, copies, world_archive, monkeypatch
):
    path, _ = world_archive
    upload_id = await upload(path)
    run = await runs.run_start(upload_id)
    failing = run.tables[1]

    async def broken(context, rows):
        raise RuntimeError("the base went away")

    monkeypatch.setattr(failing, "table", replace(failing.table, land=broken))
    with pytest.raises(RuntimeError):
        await walk(run)

    with pytest.raises(runs.RunNotFoundError):
        await runs.run_piece(run.code)
    pieces = await walk(await runs.run_start(upload_id))
    assert pieces[-1].finished
    assert await count_of(WebSearch) == 3


# ── settled: nothing wakes the background tasks ───────────────────────────────


async def test_pages_land_settled_and_say_how_their_fetch_went(db, copies, world_archive):
    path, world = world_archive

    await imported(path)

    page_a = await page_by_url(snapshots.URL_A)
    assert (page_a.status, page_a.revision) == ("done", 1)
    assert page_a.body_hash == text_hash(snapshots.BODY_A)
    assert page_a.body_size == len(snapshots.BODY_A)
    assert page_a.fetched_at == datetime(2026, 7, 6, 18, 51, 21)
    [attempt] = await attempts_of(page_a.code)
    assert (attempt.fetch_engine, attempt.error, attempt.retry) == ("simple_web_scraper", None, 0)
    assert attempt.fetch_access_id is None

    page_b = await page_by_url(snapshots.URL_B)
    assert (page_b.status, page_b.body_hash, page_b.revision) == ("error", None, 0)
    [attempt] = await attempts_of(page_b.code)
    assert (attempt.error, attempt.error_text) == ("engine_unreachable", "ConnectError")
    assert attempt.finished_at is not None

    # It failed after its material came: the page keeps the material.
    page_c = await page_by_url(snapshots.URL_C)
    assert page_c.status == "done"
    [attempt] = await attempts_of(page_c.code)
    assert (attempt.error, attempt.error_text) == ("empty", "empty")

    in_flight = await page_by_url(snapshots.URL_IN_FLIGHT)
    assert in_flight.status == "error"
    [attempt] = await attempts_of(in_flight.code)
    assert (attempt.fetch_engine, attempt.error) == ("", "abandoned")
    assert attempt.error_text == tables.UNFINISHED_FETCH

    # The url and the host are kept as this installation keys a page: canonical, in punycode.
    idn = await page_by_url(snapshots.URL_IDN)
    assert idn.url == canonical_url(snapshots.URL_IDN)
    assert idn.host == "xn--e1afmkfd.xn--p1ai"
    tracked = await page_by_url(snapshots.URL_D)
    assert tracked.url == "https://example.com/d"


async def test_runs_land_closed(db, copies, world_archive):
    path, world = world_archive

    await imported(path)

    runs_here = {row.code: row for row in await rows_of(WebSearch)}
    done = runs_here[short(world.runs["done"])]
    assert (done.status, done.error_text, done.fetch_route) == ("done", None, "simple_web_scraper")
    assert done.params == {"max_results": 5}
    failed = runs_here[short(world.runs["failed"])]
    assert (failed.status, failed.error_text, failed.error_status) == ("error", "HTTPStatusError", None)
    pending = runs_here[short(world.runs["pending"])]
    assert pending.status == "error"
    assert pending.error_text == tables.UNFINISHED_RUN.format(status="pending")
    # The connection id names a connection of the other installation: the route keeps the engine.
    assert pending.fetch_route == "simple_web_scraper"
    assert pending.status_at == datetime(2026, 7, 6, 18, 51, 21)


class _Fetcher(FetchEngine):
    """A ready fetch engine that remembers every url it was asked for."""

    code = "fetcher"
    pages_per_request = 20

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def available(self, access: int | None = None) -> bool:
        return True

    async def fetch_pages(self, urls, *, access=None, retry=0):
        self.seen.extend(urls)
        return {url: FetchOutcome(content="Fetched again") for url in urls}


@pytest.fixture
def fetcher(monkeypatch) -> _Fetcher:
    engine = _Fetcher()
    monkeypatch.setitem(registry.fetch_engines._engines, engine.code, engine)
    monkeypatch.setattr(web_search_settings, "fetch_engine", lambda: engine.code)
    monkeypatch.setattr(web_search_settings, "fetch_engine_fallback", lambda: NO_FALLBACK)
    monkeypatch.setattr(web_search_settings, "fetch_retries", lambda: 5)
    return engine


async def _age_everything() -> None:
    """Let every pause and every term of the background tasks run out."""
    old = datetime(2026, 1, 1)
    async with write_scope() as s:
        for model in (WebSearch, WebSearchPage):
            for row in (await s.execute(select(model))).scalars().all():
                row.status_at = old


async def test_after_the_import_the_background_tasks_fetch_nothing(db, copies, world_archive, fetcher):
    path, _ = world_archive
    await imported(path)
    await _age_everything()
    before = await everything()

    retried = await retry_waiting()
    reaped = await reap()

    assert fetcher.seen == []
    assert (retried.wave, retried.given_up) == (0, 0)
    assert (reaped.pending_runs, reaped.processing_runs, reaped.pages) == (0, 0, 0)
    after = await everything()
    assert after["web_search_page"] == before["web_search_page"]
    assert after["web_search"] == before["web_search"]


async def test_the_background_check_can_see_a_waiting_page(db, fetcher):
    """The check above is no empty pass: a page waiting for a retry is fetched by the same call."""
    page = await page_crud.page_upsert("https://example.com/waits")
    async with write_scope() as s:
        s.add(
            WebSearchPageFetch(
                page_code=page.code,
                fetch_engine="fetcher",
                retry=0,
                error="timeout",
                finished_at=datetime(2026, 1, 1),
                created_at=datetime(2026, 1, 1),
            )
        )
    await _age_everything()

    await retry_waiting()

    assert fetcher.seen == ["https://example.com/waits"]


# ── the rules of the tree ─────────────────────────────────────────────────────


async def test_a_row_under_a_deleted_parent_takes_its_mark(db, copies, world_archive):
    path, world = world_archive
    mark = datetime(2026, 11, 1, 10, 0, 0)
    code = world.researches["x1"].upper()
    async with write_scope() as s:
        s.add(Research(code=code, title="Deleted here", description="", body="", deleted_at=mark))

    await imported(path)

    for model, codes in (
        (ResearchArea, (world.areas["a1"], world.areas["a2"])),
        (ResearchNote, (world.notes["n1"],)),
    ):
        for child in codes:
            assert (await get(model, child.upper())).deleted_at == mark
    # Down the tree: the searches of a deleted area, and the sources of a deleted search.
    assert (await get(ResearchSourceQuery, world.queries["q1"].upper())).deleted_at == mark
    assert (await get(ResearchSourceDocument, world.sources["s1"].upper())).deleted_at == mark
    assert (await get(ResearchArea, world.areas["a3"].upper())).deleted_at is None
    # The deleted research itself is left as it was.
    research = await get(Research, code)
    assert (research.title, research.deleted_at) == ("Deleted here", mark)


async def test_a_row_takes_the_mark_of_its_own_parent(db, copies, world_archive):
    """An area deleted on its own keeps a mark of its own: the searches and sources that land under
    it take that one, and a restore of the area brings them back with it."""
    path, world = world_archive
    area_mark = datetime(2026, 11, 2, 9, 0, 0)
    research = world.researches["x1"].upper()
    async with write_scope() as s:
        s.add(Research(code=research, title="Live here", description="", body=""))
        await s.flush()
        s.add(
            ResearchArea(
                code=world.areas["a1"].upper(),
                research_code=research,
                title="Deleted on its own",
                deleted_at=area_mark,
            )
        )

    await imported(path)

    assert (await get(ResearchSourceQuery, world.queries["q1"].upper())).deleted_at == area_mark
    assert (await get(ResearchSourceDocument, world.sources["s1"].upper())).deleted_at == area_mark
    assert (await get(ResearchArea, world.areas["a2"].upper())).deleted_at is None
    assert (await get(ResearchSourceQuery, world.queries["q2"].upper())).deleted_at is None


async def test_a_page_in_the_trash_found_by_its_url_stays_there(db, copies, world_archive):
    """The import writes over nothing here: a page the person deleted is the page of the sources
    that land on it, and stays in the trash. A source reads its page deleted or not."""
    path, world = world_archive
    here = await page_crud.page_upsert(snapshots.URL_A)
    async with write_scope() as s:
        (await s.get(WebSearchPage, here.code)).deleted_at = datetime(2026, 11, 3)

    await imported(path)

    page = await get(WebSearchPage, here.code)
    assert page.deleted_at == datetime(2026, 11, 3)
    sources = {row.code: row for row in await rows_of(ResearchSourceDocument)}
    assert sources[world.sources["s1"].upper()].page_code == here.code


async def test_a_research_whose_group_is_deleted_lands_without_a_group(db, copies, world_archive):
    path, world = world_archive
    group = world.groups["two"].upper()
    async with write_scope() as s:
        s.add(ResearchGroup(code=group, title="In the trash", deleted_at=datetime(2026, 11, 1)))

    await imported(path)

    assert (await get(Research, world.researches["x3"].upper())).group_code is None
    assert (await get(Research, world.researches["x1"].upper())).group_code == world.groups[
        "one"
    ].upper()


async def test_the_dates_are_the_snapshot_s(db, copies, world_archive):
    path, world = world_archive

    await imported(path)

    research = await get(Research, world.researches["x1"].upper())
    assert (research.created_at, research.updated_at) == (
        datetime(2026, 7, 6, 18, 51, 16),
        datetime(2026, 7, 7, 9, 0, 0),
    )
    query = await get(ResearchSourceQuery, world.queries["q1"].upper())
    assert query.created_at == datetime(2026, 7, 6, 18, 51, 16)


@pytest.mark.parametrize(
    ("reason", "code"),
    [
        ("empty", "empty"),
        ("access_denied", "access_denied"),
        ("upstream_down", "upstream_down"),
        ("timeout", "timeout"),
        ("not_found", "not_found"),
        ("ConnectError", "engine_unreachable"),
        ("RemoteProtocolError", "engine_unreachable"),
        ("ConnectTimeout", "engine_timeout"),
        ("ReadTimeout", "engine_timeout"),
        ("HTTPStatusError", "engine_error"),
        ("fetch_engine_disabled", "route_unavailable"),
        ("SomethingNobodyKnows", "engine_error"),
    ],
)
def test_a_fetch_reason_reads_as_a_code_of_the_vocabulary(reason, code):
    assert tables.fetch_error_of(reason) == code
