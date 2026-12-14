"""What the change feed carries of research: every entity declared as in production, and the bulk
statements of a cascade naming their codes — a forgotten mark is a screen that refreshes all it
holds, or none of it."""

from __future__ import annotations

import asyncio
import json

import pytest

from src.modules.core_changes.bus import bus
from src.modules.core_changes.capture import install
from src.modules.core_changes.entities import clear_entities, register_entity
from src.modules.research.constants import DOC_ERROR, DOC_KEPT
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.crud.move import move_to_research
from src.modules.research.module import CHANGE_ENTITIES
from src.modules.research.services.refetch import refetch_sources
from src.modules.research.services.search_run import run_area_search
from src.modules.web_search.providers.base import FetchOutcome

from tests.modules.research.conftest import FetchStub, FinderStub, hits, page_done, page_failed, tree

pytestmark = pytest.mark.db

# A key of ``tree()`` → its entity in the feed and the type word of its codes.
_FEED_NAME = {
    "research": ("research.research", "RESEARCH"),
    "area": ("research.area", "RESEARCH_AREA"),
    "note": ("research.note", "RESEARCH_NOTE"),
    "query": ("research.query", "RESEARCH_QUERY"),
    "document": ("research.source", "RESEARCH_SOURCE"),
}
# What a deletion of each root takes with it, the root included.
_BRANCH = {
    "research": ("research", "area", "note", "query", "document"),
    "area": ("area", "query", "document"),
    "query": ("query", "document"),
    "note": ("note",),
}
_DELETE = {
    "research": research_crud.research_delete,
    "area": area_crud.area_delete,
    "query": source_query_crud.source_query_delete,
    "note": note_crud.note_delete,
}


@pytest.fixture
async def feed(db):
    """``await feed()`` — every change since the previous call."""
    clear_entities()
    for entity in CHANGE_ENTITIES:
        register_entity(entity)
    install()
    async with bus.subscribe() as queue:

        async def drain() -> list[dict]:
            await asyncio.sleep(0)
            out: list[dict] = []
            while not queue.empty():
                out.extend(json.loads(queue.get_nowait().data)["changes"])
            return out

        yield drain
    clear_entities()


def _ids(changes: list[dict], entity: str, event: str) -> set[str]:
    return {code for change in changes if (change["entity"], change["event"]) == (entity, event) for code in change["ids"]}


def _named(changes: list[dict]) -> dict[tuple[str, str], set[str]]:
    """``(entity, event) → codes`` of everything the feed carried. An entry without codes is a bulk
    statement nobody named — the screen would re-read all it holds — and fails the test by itself."""
    assert all(change["ids"] for change in changes), changes
    named: dict[tuple[str, str], set[str]] = {}
    for change in changes:
        named.setdefault((change["entity"], change["event"]), set()).update(change["ids"])
    return named


def _expected(branch: dict, keys: tuple[str, ...], event: str) -> dict[tuple[str, str], set[str]]:
    return {(_FEED_NAME[key][0], event): {f"{_FEED_NAME[key][1]}@{branch[key]}"} for key in keys}


async def test_a_created_area_carries_its_research(feed):
    research = await research_crud.research_create(title="R")
    await feed()

    area = await area_crud.area_create(research_code=research.code, title="A")

    [created] = [c for c in await feed() if c["entity"] == "research.area"]
    assert (created["event"], created["ids"], created["refs"]) == (
        "created",
        [f"RESEARCH_AREA@{area.code}"],
        [f"RESEARCH@{research.code}"],
    )


@pytest.mark.parametrize("root", list(_BRANCH))
async def test_a_soft_delete_reaches_the_feed_as_updated_naming_exactly_its_branch(feed, root):
    """A row in the trash is still there: the screens holding it hear ``updated``, never ``deleted``,
    and a neighbour research is not named."""
    branch = await tree()
    await tree("Соседнее", url="https://example.test/b")
    await feed()

    await _DELETE[root](branch[root])

    assert _named(await feed()) == _expected(branch, _BRANCH[root], "updated")


@pytest.mark.parametrize("root", list(_BRANCH))
async def test_a_purge_reaches_the_feed_as_deleted_naming_what_the_foreign_keys_took(feed, root):
    branch = await tree()
    await tree("Соседнее", url="https://example.test/b")
    await feed()

    await _DELETE[root](branch[root], hard=True)

    assert _named(await feed()) == _expected(branch, _BRANCH[root], "deleted")


async def test_a_purge_of_a_root_with_nothing_under_it_names_the_root_alone(feed):
    research = await research_crud.research_create(title="Пустое")
    await feed()

    await research_crud.research_delete(research.code, hard=True)

    assert _named(await feed()) == {("research.research", "deleted"): {f"RESEARCH@{research.code}"}}


async def test_a_restore_names_what_came_back_and_not_what_stayed_in_the_trash(feed):
    branch = await tree()
    earlier = await area_crud.area_create(research_code=branch["research"], title="Удалена раньше")
    earlier_search = await source_query_crud.source_query_create(
        area_code=earlier.code, search_code="S000000011", query="раньше"
    )
    page = await page_done("https://example.test/earlier")
    await source_document_crud.source_document_create(query_code=earlier_search.code, page_code=page.code)
    await area_crud.area_delete(earlier.code)
    await research_crud.research_delete(branch["research"])
    await feed()

    await research_crud.research_restore(branch["research"])

    assert _named(await feed()) == _expected(branch, _BRANCH["research"], "updated")


async def test_a_research_moved_between_groups_concerns_both_registries(feed):
    """The registry recognises «about me» by the group: a move names the group the research left and
    the one it joined."""
    old = await group_crud.group_create(title="Старая")
    new = await group_crud.group_create(title="Новая")
    research = await research_crud.research_create(title="R", group_code=old.code)
    await feed()

    await research_crud.research_update(research.code, group_code=new.code)

    [change] = await feed()
    assert (change["entity"], change["event"], change["ids"], set(change["refs"])) == (
        "research.research",
        "updated",
        [f"RESEARCH@{research.code}"],
        {f"RESEARCH_GROUP@{old.code}", f"RESEARCH_GROUP@{new.code}"},
    )


async def test_a_deleted_group_names_the_researches_it_let_go(feed):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    await feed()

    await group_crud.group_delete(group.code)
    changes = await feed()

    assert _ids(changes, "research.group", "updated") == {f"RESEARCH_GROUP@{group.code}"}
    assert _ids(changes, "research.research", "updated") == {f"RESEARCH@{research.code}"}


async def test_a_group_that_takes_its_researches_to_the_trash_names_their_branches(feed):
    group = await group_crud.group_create(title="Полка")
    branch = await tree(group_code=group.code)
    await feed()

    await group_crud.group_delete(group.code, researches="delete")

    assert _named(await feed()) == {
        ("research.group", "updated"): {f"RESEARCH_GROUP@{group.code}"},
        **_expected(branch, _BRANCH["research"], "updated"),
    }


async def test_a_purged_group_names_every_research_the_foreign_key_let_go(feed):
    """``ON DELETE SET NULL`` happens in the database, out of the ORM's sight: the live and the
    trashed researches of the group are named by hand."""
    group = await group_crud.group_create(title="Полка")
    live = await research_crud.research_create(title="Живое", group_code=group.code)
    trashed = await research_crud.research_create(title="В корзине", group_code=group.code)
    await research_crud.research_delete(trashed.code)
    await feed()

    await group_crud.group_delete(group.code, hard=True)

    assert _named(await feed()) == {
        ("research.group", "deleted"): {f"RESEARCH_GROUP@{group.code}"},
        ("research.research", "updated"): {f"RESEARCH@{live.code}", f"RESEARCH@{trashed.code}"},
    }


async def test_a_refetch_names_the_sources_it_set_and_the_neighbours_it_lifted(feed, engines):
    """Both state rules of a refetch are bulk updates: the source asked for and its neighbour on the
    same page in another research are named, the reviewed one on that page is not touched."""
    url = "https://example.test/shared"
    engines(fetcher=FetchStub(pages={url: FetchOutcome(content="# came")}))
    page = await page_failed(url)
    sources = {}
    for key, status in (("asked", DOC_ERROR), ("neighbour", DOC_ERROR), ("reviewed", DOC_KEPT)):
        branch = await tree(f"R-{key}", url=f"https://example.test/{key}")
        sources[key] = (
            await source_document_crud.source_document_create(
                query_code=branch["query"], page_code=page.code, status=status
            )
        ).code
    asked = await source_document_crud.source_document_get(sources["asked"])
    await feed()

    await refetch_sources([asked])

    assert _named(await feed()) == {
        ("research.source", "updated"): {f"RESEARCH_SOURCE@{sources['asked']}", f"RESEARCH_SOURCE@{sources['neighbour']}"}
    }


async def test_a_search_run_reaches_the_feed_as_a_search_and_its_sources_under_their_area(feed, engines):
    engines(
        FinderStub(hits("https://a.example/", "https://b.example/")),
        FetchStub(pages={"https://a.example/": FetchOutcome(content="# A")}),
    )
    research = await research_crud.research_create(title="R")
    area = await area_crud.area_create(research_code=research.code, title="A")
    await feed()

    found = (await run_area_search(area.code, "парки")).sources
    changes = await feed()

    [search] = await source_query_crud.source_query_list_by_area(area.code)
    by_key = {(change["entity"], change["event"]): change for change in changes}
    assert set(by_key) == {("research.query", "created"), ("research.source", "created")}
    up = {f"RESEARCH@{research.code}", f"RESEARCH_AREA@{area.code}"}
    assert (by_key[("research.query", "created")]["ids"], set(by_key[("research.query", "created")]["refs"])) == (
        [f"RESEARCH_QUERY@{search.code}"],
        up,
    )
    assert set(by_key[("research.source", "created")]["ids"]) == {f"RESEARCH_SOURCE@{doc.code}" for doc, _ in found}
    assert set(by_key[("research.source", "created")]["refs"]) == up | {f"RESEARCH_QUERY@{search.code}"}


async def test_a_move_concerns_both_researches_and_names_the_branch_it_carried(feed):
    """A research's page recognises «about me» by its research: the area and the note name the one
    they left and the one they joined, and the bulk statements of the branch name their codes."""
    branch = await tree()
    part = await research_crud.research_create(title="Часть")
    await feed()

    await move_to_research(part.code, area_codes=[branch["area"]], note_codes=[branch["note"]])
    changes = await feed()

    assert _named(changes) == _expected(branch, ("area", "note", "query", "document"), "updated")
    both = {f"RESEARCH@{branch['research']}", f"RESEARCH@{part.code}"}
    refs = {change["entity"]: set(change["refs"]) for change in changes}
    assert (refs["research.area"], refs["research.note"]) == (both, both)


async def test_a_repeated_move_reaches_the_feed_with_nothing(feed):
    branch = await tree()
    part = await research_crud.research_create(title="Часть")
    await move_to_research(part.code, area_codes=[branch["area"]], note_codes=[branch["note"]])
    await feed()

    await move_to_research(part.code, area_codes=[branch["area"]], note_codes=[branch["note"]])

    assert await feed() == []
