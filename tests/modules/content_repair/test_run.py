"""A run over the tables: the copy first, every kind and every text field walked — the trash too —
old references rewritten by the map, the rest kept; a second run changes nothing; the content
version moves to 2 only when every kind is walked."""

from __future__ import annotations

import pytest

from src.core.backup import BackupRefused
from src.core.database import session_scope, write_scope
from src.core.module_state import module_store
from src.core.utils.hashing import text_hash
from src.modules.content_repair import runs
from src.modules.content_repair.constants import (
    CONTENT_VERSION_INITIAL,
    CONTENT_VERSION_KEY,
    CONTENT_VERSION_REPAIRED,
    MODULE_NAME,
)
from src.modules.content_repair.kinds import KINDS, KINDS_BY_KEY, Written
from src.modules.tasks.models import TasksTask
from src.modules.web_search.service import WebSearchPage, WebSearchPageBody

from tests.modules.content_repair.rows import World, add, delete, set_texts, texts_of

pytestmark = pytest.mark.db

SOFT_DELETED_KINDS = [kind.key for kind in KINDS if hasattr(kind.model, "deleted_at")]


async def walk(run: runs.Run, *, kinds: list[str] | None = None, limit: int | None = None):
    """Send the pieces of ``kinds`` (every kind, in the plan's order) until each is walked."""
    pieces = []
    for key in kinds or list(run.kinds):
        while True:
            size = limit or KINDS_BY_KEY[key].piece_rows
            piece = await runs.run_piece(run.code, key, limit=size)
            pieces.append(piece)
            if piece.done:
                break
    return pieces


def fixed_by_kind(pieces) -> dict[str, int]:
    fixed: dict[str, int] = {}
    for piece in pieces:
        fixed[piece.kind] = fixed.get(piece.kind, 0) + piece.fixed
    return fixed


async def test_the_run_starts_with_the_copy(world, copies):
    run = await runs.run_start()

    assert copies.taken == [run.backup]


async def test_a_refused_copy_starts_no_run(world, copies):
    copies.refusal = "DB_PATH=:memory: — there is nothing on disk to copy"

    with pytest.raises(BackupRefused):
        await runs.run_start()

    with pytest.raises(runs.RunNotFoundError):
        runs.run_get("ANYTHING")


@pytest.mark.parametrize(
    ("old", "entity", "new"),
    [
        ("GROUP@{}", "group", "TASK_GROUP@{}"),
        ("GROUP@{}", "research_group", "RESEARCH_GROUP@{}"),
        ("TASKGROUP@{}", "group", "TASK_GROUP@{}"),
        ("STAGE@{}", "stage", "TASK_STAGE@{}"),
        ("JOURNAL@{}", "journal", "TASK_JOURNAL@{}"),
        ("NOTE@{}", "note", "TASK_NOTE@{}"),
        ("NOTE@{}", "journal", "TASK_JOURNAL@{}"),
        ("NOTE@{}", "research_note", "RESEARCH_NOTE@{}"),
        ("CODEX@{}", "handbook", "HANDBOOK@{}"),
        ("CODEX@{}", "page", "HANDBOOK@{}"),
        ("SEARCH@{}", "search", "WEB_SEARCH@{}"),
        ("PAGE@{}", "web_page", "WEB_PAGE@{}"),
        ("RESEARCHGROUP@{}", "research_group", "RESEARCH_GROUP@{}"),
        ("AREA@{}", "area", "RESEARCH_AREA@{}"),
        ("QUERY@{}", "query", "RESEARCH_QUERY@{}"),
        ("SOURCE@{}", "source", "RESEARCH_SOURCE@{}"),
        ("RESEARCHNOTE@{}", "research_note", "RESEARCH_NOTE@{}"),
    ],
)
async def test_every_old_word_is_rewritten_to_the_entity_the_map_holds(
    world, copies, old, entity, new
):
    code = getattr(world, entity)
    await set_texts("tasks.task", (world.task,), context=f"see {old.format(code)}.")

    pieces = await walk(await runs.run_start(), kinds=["tasks.task"])

    assert (await texts_of("tasks.task", (world.task,)))["context"] == f"see {new.format(code)}."
    assert fixed_by_kind(pieces) == {"tasks.task": 1}


# urb-research gave its codes 22 characters; the import brings its texts over as they are.
TAIL = "0123456789ab"


@pytest.mark.parametrize(
    ("long", "entity", "new"),
    [
        ("search@{}" + TAIL, "search", "WEB_SEARCH@{}"),
        ("PAGE@{}" + TAIL, "web_page", "WEB_PAGE@{}"),
        ("RESEARCH@{}" + TAIL, "research", "RESEARCH@{}"),
        ("research@{}" + TAIL, "research", "RESEARCH@{}"),
        ("AREA@{}" + TAIL, "area", "RESEARCH_AREA@{}"),
        ("NOTE@{}" + TAIL, "research_note", "RESEARCH_NOTE@{}"),
        ("WEB_PAGE@{}" + TAIL, "web_page", "WEB_PAGE@{}"),
        ("TASK@{}" + TAIL, "task", "TASK@{}"),
        ("IMAGE@{}" + TAIL, "file", "IMAGE@{}"),
    ],
)
async def test_a_long_code_is_shortened_to_its_first_ten_under_any_word(
    world, copies, long, entity, new
):
    code = getattr(world, entity)
    long_reference = long.format(code.lower() if long[0].islower() else code)
    await set_texts("tasks.task", (world.task,), context=f"see {long_reference}.")

    pieces = await walk(await runs.run_start(), kinds=["tasks.task"])

    assert (await texts_of("tasks.task", (world.task,)))["context"] == f"see {new.format(code)}."
    assert fixed_by_kind(pieces) == {"tasks.task": 1}


@pytest.mark.parametrize(
    "text",
    [
        "NOTE@FFFFFFFFFF",
        "AREA@EEEEEEEEEE",
        "CODEX@3F",
        "NOTE@A00000000",
        "TASK@A000000002",
        "SUBTASK@A000000002",
        "TASK_NOTE@A000000006",
        "NOTE@A000000002",
        "TASK@009C469BECabc",
        "RESEARCH@a5881de230dd1ecd52ae85",
        "RESEARCH@A000000002" + TAIL,
        "MAIL@CE747AFC74714B881822DC",
        "INTERCOM@215476750827450",
        # Text stuck to a code of this installation: a hex run of any length but 22 is not a code.
        "see TASK@A000000002Added the plan",
        "TASK@A0000000021. First item",
        "TASK@A0000000022026-11-30",
        "TASK@A000000002FILE@A000000007",
        "NOTE@A000000006Added",
        "CODEX@A000000009Fix",
    ],
)
async def test_a_reference_the_map_does_not_answer_stays(world, copies, text):
    """An unknown code, a half-typed one, a current word, a glued word, a hash of another kind, a
    long code whose first ten name nothing here or another entity, a code of another service, and
    text stuck to a code."""
    await set_texts("tasks.task", (world.task,), context=text)

    pieces = await walk(await runs.run_start(), kinds=["tasks.task"])

    assert (await texts_of("tasks.task", (world.task,)))["context"] == text
    assert fixed_by_kind(pieces) == {"tasks.task": 0}
    assert all(not piece.written for piece in pieces)


@pytest.mark.parametrize("kind", [kind.key for kind in KINDS])
async def test_every_text_field_of_every_kind_is_repaired(world, copies, kind):
    key = world.key(kind)
    fields = [column.key for column in KINDS_BY_KEY[kind].columns]
    old_text = f"NOTE@{world.note} · CODEX@{world.page}"
    await set_texts(kind, key, **{field: old_text for field in fields})

    pieces = await walk(await runs.run_start())

    assert await texts_of(kind, key) == {
        field: f"TASK_NOTE@{world.note} · HANDBOOK@{world.page}" for field in fields
    }
    assert fixed_by_kind(pieces)[kind] == 2 * len(fields)


@pytest.mark.parametrize("kind", SOFT_DELETED_KINDS)
async def test_a_deleted_row_is_repaired_too(world, copies, kind):
    key = world.key(kind)
    field = KINDS_BY_KEY[kind].columns[-1].key
    await set_texts(kind, key, **{field: f"see NOTE@{world.note}"})
    await delete(kind, key)

    await walk(await runs.run_start())

    assert (await texts_of(kind, key))[field] == f"see TASK_NOTE@{world.note}"


async def test_the_journal_entry_s_title_and_resolution_are_repaired(world, copies):
    """The module never edits an entry's title or resolution; the run is a transfer, not an edit."""
    key = (world.journal,)
    await set_texts(
        "tasks.journal",
        key,
        title=f"after NOTE@{world.journal}",
        body=f"JOURNAL@{world.journal}",
        resolution=f"STAGE@{world.stage}",
    )

    pieces = await walk(await runs.run_start(), kinds=["tasks.journal"])

    assert await texts_of("tasks.journal", key) == {
        "title": f"after TASK_JOURNAL@{world.journal}",
        "body": f"TASK_JOURNAL@{world.journal}",
        "resolution": f"TASK_STAGE@{world.stage}",
    }
    assert pieces[0].written == {Written.TEXTS_PUT: 1}


async def test_a_live_row_goes_through_its_module_s_own_update(world, copies):
    await set_texts("tasks.task", (world.task,), context=f"NOTE@{world.note}")

    pieces = await walk(await runs.run_start(), kinds=["tasks.task"])

    assert pieces[0].written == {Written.OWN_UPDATE: 1}


async def test_a_row_its_own_update_refuses_goes_through_texts_put(world, copies):
    await set_texts("tasks.task", (world.task,), context=f"NOTE@{world.note}")
    await delete("tasks.task", (world.task,))

    pieces = await walk(await runs.run_start(), kinds=["tasks.task"])

    assert pieces[0].written == {Written.TEXTS_PUT: 1}
    assert (await texts_of("tasks.task", (world.task,)))["context"] == f"TASK_NOTE@{world.note}"


async def test_a_text_the_service_caps_below_its_column_goes_through_texts_put(world, copies):
    """A research's title holds no line break, and its own update refuses one; the run does not
    judge the text, it moves the codes."""
    title = f"two\nlines CODEX@{world.page}"
    await set_texts("research.research", (world.research,), title=title)

    pieces = await walk(await runs.run_start(), kinds=["research.research"])

    assert pieces[0].written == {Written.TEXTS_PUT: 1}
    texts = await texts_of("research.research", (world.research,))
    assert texts["title"] == f"two\nlines HANDBOOK@{world.page}"


async def test_a_text_longer_than_its_column_is_left_and_named(world, copies):
    """The title takes 128 characters; ``NOTE@`` → ``TASK_NOTE@`` adds five. The rest of the row is
    still repaired, and the run goes on to its end."""
    title = ("x" * 110) + f" NOTE@{world.note}"
    await set_texts("tasks.task", (world.task,), title=title, context=f"NOTE@{world.note}")

    pieces = await walk(await runs.run_start())

    texts = await texts_of("tasks.task", (world.task,))
    assert texts["title"] == title
    assert texts["context"] == f"TASK_NOTE@{world.note}"
    skipped = [
        (text.codes, text.field, text.references, text.length, text.limit)
        for piece in pieces
        for text in piece.skipped
    ]
    assert skipped == [((f"TASK@{world.task}",), "title", 1, len(title) + 5, 128)]
    assert fixed_by_kind(pieces)["tasks.task"] == 1
    assert pieces[-1].finished


async def test_a_text_already_longer_than_its_column_is_left_too(world, copies):
    """SQLite keeps what a column does not take; such a text is left as the base holds it."""
    title = ("x" * 140) + f" NOTE@{world.note}"
    await set_texts("tasks.task", (world.task,), title=title)

    pieces = await walk(await runs.run_start(), kinds=["tasks.task"])

    assert (await texts_of("tasks.task", (world.task,)))["title"] == title
    assert [text.field for piece in pieces for text in piece.skipped] == ["title"]


async def test_a_file_of_a_task_is_named_by_its_task_and_its_file(world, copies):
    description = ("x" * 250) + f" NOTE@{world.note}"
    await set_texts("tasks.file", world.key("tasks.file"), description=description)

    pieces = await walk(await runs.run_start(), kinds=["tasks.file"])

    assert [text.codes for piece in pieces for text in piece.skipped] == [
        (f"TASK@{world.task}", f"FILE@{world.file}")
    ]


async def _all_texts(world: World) -> dict[str, dict[str, str | None]]:
    return {kind.key: await texts_of(kind.key, world.key(kind.key)) for kind in KINDS}


async def test_a_second_run_changes_nothing(world, copies):
    for kind in KINDS:
        field = kind.columns[-1].key
        await set_texts(kind.key, world.key(kind.key), **{field: f"NOTE@{world.note}"})
    first = await walk(await runs.run_start())
    after_first = await _all_texts(world)

    second = await walk(await runs.run_start())

    assert sum(piece.fixed for piece in first) == len(KINDS)
    assert sum(piece.fixed for piece in second) == 0
    assert all(not piece.written for piece in second)
    assert await _all_texts(world) == after_first


async def test_the_finished_run_sets_the_content_version_to_2(world, copies):
    assert await runs.content_version() == CONTENT_VERSION_INITIAL

    pieces = await walk(await runs.run_start())

    assert pieces[-1].finished
    assert await module_store(MODULE_NAME).get(CONTENT_VERSION_KEY) == CONTENT_VERSION_REPAIRED


async def test_an_interrupted_run_keeps_the_content_version(world, copies):
    """The page left after some kinds: the rest is not walked, and the version stays."""
    run = await runs.run_start()

    pieces = await walk(run, kinds=list(run.kinds)[:3])

    assert not any(piece.finished for piece in pieces)
    assert await runs.content_version() == CONTENT_VERSION_INITIAL


async def test_a_run_cut_inside_a_kind_keeps_the_content_version(world, copies):
    run = await runs.run_start()
    for key in list(run.kinds)[:-1]:
        await walk(run, kinds=[key])

    piece = await runs.run_piece(run.code, list(run.kinds)[-1], limit=1)

    assert not piece.done
    assert await runs.content_version() == CONTENT_VERSION_INITIAL


async def test_the_kinds_finish_the_run_in_any_order(world, copies):
    run = await runs.run_start()

    pieces = await walk(run, kinds=list(reversed(run.kinds)))

    assert [piece.finished for piece in pieces].count(True) == 1
    assert pieces[-1].finished
    assert await runs.content_version() == CONTENT_VERSION_REPAIRED


async def test_a_walked_kind_answers_done_and_changes_nothing(world, copies):
    run = await runs.run_start()
    await walk(run, kinds=["tasks.task"])

    piece = await runs.run_piece(run.code, "tasks.task", limit=10)

    assert (piece.processed, piece.fixed, piece.done) == (0, 0, True)


async def test_pieces_follow_the_cursor_and_meet_rows_added_meanwhile(world, copies):
    run = await runs.run_start()
    first = await runs.run_piece(run.code, "tasks.task", limit=1)
    await add(
        TasksTask(
            code="FFFFFFFFF0",
            workspace_code=world.workspace,
            title=f"later NOTE@{world.note}",
            type="standard",
        )
    )

    rest = await walk(run, kinds=["tasks.task"], limit=1)

    assert (first.processed, first.done) == (1, False)
    assert sum(piece.processed for piece in rest) == 1
    later = await texts_of("tasks.task", ("FFFFFFFFF0",))
    assert later["title"] == f"later TASK_NOTE@{world.note}"


async def test_the_plan_counts_the_rows_of_every_kind_deleted_ones_too(world, copies):
    await delete("tasks.task", (world.task,))

    run = await runs.run_start()

    assert list(run.kinds) == [kind.key for kind in KINDS]
    assert {key: progress.total for key, progress in run.kinds.items()} == {
        kind.key: 1 for kind in KINDS
    }


async def test_a_new_run_takes_the_place_of_the_last(world, copies):
    first = await runs.run_start()
    second = await runs.run_start()

    with pytest.raises(runs.RunNotFoundError):
        await runs.run_piece(first.code, "tasks.task", limit=10)
    assert (await runs.run_piece(second.code, "tasks.task", limit=10)).done


async def test_a_kind_the_run_does_not_walk_is_refused(world, copies):
    run = await runs.run_start()

    with pytest.raises(runs.UnknownKindError):
        await runs.run_piece(run.code, "tasks.unknown", limit=10)


async def test_a_page_s_text_keeps_its_hash_size_and_revision(world, copies):
    body = f"read PAGE@{world.web_page} and SOURCE@{world.source}"
    await set_texts("web_search.page", (world.web_page,), body=body)

    await walk(await runs.run_start(), kinds=["web_search.page"])

    expected = f"read WEB_PAGE@{world.web_page} and RESEARCH_SOURCE@{world.source}"
    async with session_scope() as s:
        page = await s.get(WebSearchPage, world.web_page)
    assert (await texts_of("web_search.page", (world.web_page,)))["body"] == expected
    assert (page.body_hash, page.body_size) == (text_hash(expected), len(expected))
    assert page.revision == 1


async def test_a_page_without_a_text_has_its_title_repaired(world, copies):
    async with write_scope() as s:
        await s.delete(await s.get(WebSearchPageBody, world.web_page))
    await set_texts("web_search.page", (world.web_page,), title=f"SEARCH@{world.search}")

    await walk(await runs.run_start(), kinds=["web_search.page"])

    assert await texts_of("web_search.page", (world.web_page,)) == {
        "title": f"WEB_SEARCH@{world.search}",
        "body": None,
    }


async def test_a_row_purged_between_the_read_and_the_write_is_not_counted(
    world, copies, monkeypatch
):
    """The read saw the row, the write found nothing: no reference was rewritten."""
    await set_texts("tasks.journal", (world.journal,), body=f"NOTE@{world.note}")
    run = await runs.run_start()
    real_piece = runs.text_piece

    async def piece_then_purge(kind, *, after, limit):
        rows = await real_piece(kind, after=after, limit=limit)
        async with write_scope() as s:
            await s.delete(await s.get(kind.model, world.journal))
        return rows

    monkeypatch.setattr(runs, "text_piece", piece_then_purge)

    piece = await runs.run_piece(run.code, "tasks.journal", limit=10)

    assert (piece.processed, piece.fixed, piece.written) == (1, 0, {Written.GONE: 1})


def _edited_after_the_read(monkeypatch, kind: str, key: tuple[str, ...], **texts: str) -> None:
    """The piece reads its rows, then someone writes to one before the run gets to it."""
    real_piece = runs.text_piece

    async def piece_then_edit(text_kind, *, after, limit):
        rows = await real_piece(text_kind, after=after, limit=limit)
        await set_texts(kind, key, **texts)
        return rows

    monkeypatch.setattr(runs, "text_piece", piece_then_edit)


async def test_an_edit_made_after_the_piece_was_read_is_kept(world, copies, monkeypatch):
    """The agent appends to the progress while the piece is being written: the row is read again
    right before its own write, so the new line is rewritten rather than lost."""
    await set_texts("tasks.task", (world.task,), progress=f"- NOTE@{world.note}")
    run = await runs.run_start()
    appended = f"- NOTE@{world.note}\n- STAGE@{world.stage} done"
    _edited_after_the_read(monkeypatch, "tasks.task", (world.task,), progress=appended)

    piece = await runs.run_piece(run.code, "tasks.task", limit=10)

    progress = (await texts_of("tasks.task", (world.task,)))["progress"]
    assert progress == f"- TASK_NOTE@{world.note}\n- TASK_STAGE@{world.stage} done"
    assert piece.fixed == 2


async def test_a_page_text_fetched_after_the_piece_was_read_is_kept(world, copies, monkeypatch):
    """The retry task stores a new text of the page meanwhile: the run rewrites that one."""
    await set_texts("web_search.page", (world.web_page,), body=f"old PAGE@{world.web_page}")
    run = await runs.run_start()
    refetched = f"new SOURCE@{world.source}"
    _edited_after_the_read(monkeypatch, "web_search.page", (world.web_page,), body=refetched)

    await runs.run_piece(run.code, "web_search.page", limit=10)

    body = (await texts_of("web_search.page", (world.web_page,)))["body"]
    assert body == f"new RESEARCH_SOURCE@{world.source}"
