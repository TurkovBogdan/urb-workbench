"""Reading the canvas: paths that follow moves and renames, a node by code or by path, children
with their counts, the tree, and search in any case — all of it only within mounted handbooks.

The fixture canvas of ``workspace`` — two mounted handbooks, one unmounted::

    python                      (mounted)
      test
        fixtures — «Фикстуры pytest»
      lint
    vue                         (mounted)
      test
    sql                         (not mounted)
      joins
"""

from __future__ import annotations

import pytest

from src.core.database import write_scope
from src.core.utils.date import utc_now
from src.modules.handbook.crud.handbook import handbook_create, handbook_update
from src.modules.handbook.crud.mount import mount_add
from src.modules.handbook.crud.page import page_create, page_delete, page_update
from src.modules.handbook.crud.read import children_of, resolve, search, subtree
from src.modules.handbook.models import HandbookPage
from src.modules.workspace.crud.workspace import workspace_create

pytestmark = pytest.mark.db


@pytest.fixture
async def canvas(workspace):
    python = await handbook_create(segment="python", title="Python", body="Правила Python")
    vue = await handbook_create(segment="vue", title="Vue")
    sql = await handbook_create(segment="sql", title="SQL")
    test = await page_create(
        parent_code=python.code, segment="test", title="Тесты", description="Стандарт тестирования"
    )
    fixtures = await page_create(
        parent_code=test.code, segment="fixtures", title="Фикстуры pytest", body="Фикстура — это…"
    )
    lint = await page_create(parent_code=python.code, segment="lint", title="Линтер")
    vue_test = await page_create(parent_code=vue.code, segment="test", title="Тесты Vue")
    joins = await page_create(parent_code=sql.code, segment="joins", title="Соединения")
    for handbook in (python, vue):
        await mount_add(handbook.code, workspace.code)
    return {
        "ws": workspace.code,
        "python": python,
        "vue": vue,
        "sql": sql,
        "test": test,
        "fixtures": fixtures,
        "lint": lint,
        "vue_test": vue_test,
        "joins": joins,
    }


# ── resolve ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("target", ["python/test/fixtures", "/python/test/fixtures/"])
async def test_a_path_leads_to_its_page(canvas, target):
    node = await resolve(canvas["ws"], target)

    assert node.code == canvas["fixtures"].code
    assert (node.path, node.depth) == ("python/test/fixtures", 3)


async def test_a_code_in_any_case_leads_to_the_same_node(canvas):
    node = await resolve(canvas["ws"], f"handbook@{canvas['fixtures'].code.lower()}")

    assert node.path == "python/test/fixtures"


async def test_a_handbook_resolves_as_the_root_of_its_paths(canvas):
    by_code = await resolve(canvas["ws"], f"HANDBOOK@{canvas['python'].code}")
    by_path = await resolve(canvas["ws"], "python")

    assert by_code.is_handbook and by_path.is_handbook
    assert (by_code.path, by_code.depth) == ("python", 1)


async def test_one_segment_in_two_handbooks_is_two_nodes(canvas):
    assert (await resolve(canvas["ws"], "vue/test")).code == canvas["vue_test"].code
    assert (await resolve(canvas["ws"], "python/test")).code == canvas["test"].code


async def test_an_unmounted_handbook_is_found_neither_by_path_nor_by_code(canvas):
    assert await resolve(canvas["ws"], "sql/joins") is None
    assert await resolve(canvas["ws"], f"HANDBOOK@{canvas['joins'].code}") is None
    assert await resolve(canvas["ws"], f"HANDBOOK@{canvas['sql'].code}") is None

    await mount_add(canvas["sql"].code, canvas["ws"])
    assert (await resolve(canvas["ws"], "sql/joins")).code == canvas["joins"].code


async def test_a_handbook_mounted_only_elsewhere_stays_unseen_here(canvas):
    elsewhere = await workspace_create(title="Личное")
    await mount_add(canvas["sql"].code, elsewhere.code)

    assert await resolve(canvas["ws"], "sql/joins") is None
    assert await search(canvas["ws"], ["соединения"]) == []
    assert (await resolve(elsewhere.code, "sql/joins")).code == canvas["joins"].code


async def test_a_page_whose_ancestor_was_deleted_past_the_service_is_cut_off(canvas):
    """The service never leaves a live page under a deleted one; a row that got there some other
    way must not surface with a path through a page that is gone."""
    async with write_scope() as s:
        (await s.get(HandbookPage, canvas["test"].code)).deleted_at = utc_now()

    assert await resolve(canvas["ws"], f"HANDBOOK@{canvas['fixtures'].code}") is None
    assert [h.node.path for h in await search(canvas["ws"], ["pytest"])] == []
    assert (await resolve(canvas["ws"], "python/lint")) is not None


async def test_a_path_that_does_not_exist_is_none(canvas):
    assert await resolve(canvas["ws"], "python/test/nothing") is None
    assert await resolve(canvas["ws"], "nothing") is None


@pytest.mark.parametrize("root", ["", "/", "  "])
async def test_the_root_is_not_a_node(canvas, root):
    with pytest.raises(ValueError, match="canvas root"):
        await resolve(canvas["ws"], root)


async def test_a_foreign_code_is_a_wrong_argument(canvas):
    with pytest.raises(ValueError, match="TASK@ reference, but a HANDBOOK@ code"):
        await resolve(canvas["ws"], "TASK@0000000000")


async def test_a_path_follows_a_move_and_a_rename(canvas):
    await page_update(canvas["fixtures"].code, parent_code=canvas["lint"].code)
    await handbook_update(canvas["python"].code, segment="py")

    node = await resolve(canvas["ws"], f"HANDBOOK@{canvas['fixtures'].code}")
    assert node.path == "py/lint/fixtures"
    assert await resolve(canvas["ws"], "python/test/fixtures") is None


async def test_a_deleted_page_and_its_branch_are_gone_from_the_canvas(canvas):
    await page_delete(canvas["test"].code, with_branch=True)

    assert await resolve(canvas["ws"], "python/test") is None
    assert await resolve(canvas["ws"], f"HANDBOOK@{canvas['fixtures'].code}") is None


# ── children and tree ─────────────────────────────────────────────────────────


async def test_children_come_in_order_with_their_own_counts(canvas):
    children = await children_of(canvas["ws"], "python")

    assert [(c.node.path, c.child_count) for c in children] == [("python/test", 1), ("python/lint", 0)]


async def test_children_of_what_is_not_in_the_canvas_is_none(canvas):
    assert await children_of(canvas["ws"], "sql") is None


async def test_the_tree_from_the_root_holds_every_mounted_handbook(canvas):
    forest = await subtree(canvas["ws"])

    def flat(branch, out):
        out.append(branch.node.path)
        for child in branch.children:
            flat(child, out)
        return out

    assert [flat(b, []) for b in forest] == [
        ["python", "python/test", "python/test/fixtures", "python/lint"],
        ["vue", "vue/test"],
    ]


async def test_the_tree_from_a_page_is_its_branch(canvas):
    (branch,) = await subtree(canvas["ws"], "python/test")

    assert branch.node.path == "python/test"
    assert [c.node.path for c in branch.children] == ["python/test/fixtures"]
    assert await subtree(canvas["ws"], "sql") is None


# ── search ────────────────────────────────────────────────────────────────────


async def test_search_matches_cyrillic_in_any_case(canvas):
    hits = await search(canvas["ws"], ["ТЕСТИРОВАНИЯ"])

    assert [h.node.path for h in hits] == ["python/test"]
    assert "Стандарт тестирования" in hits[0].fragment


async def test_search_reaches_titles_texts_and_handbooks(canvas):
    hits = await search(canvas["ws"], ["pytest"])
    assert [h.node.path for h in hits] == ["python/test/fixtures"]

    rules = await search(canvas["ws"], ["правила python"])
    assert [h.node.path for h in rules] == ["python"]


async def test_search_stays_within_the_canvas_and_the_branch(canvas):
    assert await search(canvas["ws"], ["соединения"]) == []
    assert [h.node.path for h in await search(canvas["ws"], ["тесты"])] == [
        "python/test",
        "vue/test",
    ]
    assert [h.node.path for h in await search(canvas["ws"], ["тесты"], under="vue")] == ["vue/test"]
    assert await search(canvas["ws"], ["тесты"], under="sql") is None


async def test_any_variant_matches_and_each_record_comes_once(canvas):
    hits = await search(canvas["ws"], ["pytest", "фикстур", "нет-такого"])

    assert [h.node.path for h in hits] == ["python/test/fixtures"]


@pytest.mark.parametrize("queries", [[], ["  "], ["", " \t"]])
async def test_an_empty_query_is_refused(canvas, queries):
    with pytest.raises(ValueError, match="query is empty"):
        await search(canvas["ws"], queries)
