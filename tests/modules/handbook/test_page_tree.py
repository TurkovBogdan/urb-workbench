"""The handbook tree service: every rule refused next to the neighbouring case it allows, and the
data read back after each refusal.

The fixture tree, in the handbook ``python``::

    test            (2)
      fixtures      (3)
        factories   (4)
    lint            (2)
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from src.core.database import session_scope
from src.modules.handbook.crud.handbook import handbook_create, handbook_delete
from src.modules.handbook.crud.page import page_create, page_delete, page_get, page_restore, page_update
from src.modules.handbook.models import HandbookPage

pytestmark = pytest.mark.db


@pytest.fixture
async def tree(db):
    python = await handbook_create(segment="python", title="Python")
    test = await page_create(parent_code=python.code, segment="test", title="Тесты")
    fixtures = await page_create(parent_code=test.code, segment="fixtures", title="Фикстуры")
    factories = await page_create(parent_code=fixtures.code, segment="factories", title="Фабрики")
    lint = await page_create(parent_code=python.code, segment="lint", title="Линтер")
    return {
        "python": python,
        "test": test,
        "fixtures": fixtures,
        "factories": factories,
        "lint": lint,
    }


async def _row(code: str) -> HandbookPage:
    return await page_get(code, include_deleted=True)


async def _order(handbook_code: str, parent_code: str | None) -> list[str]:
    stmt = (
        select(HandbookPage.segment)
        .where(HandbookPage.handbook_code == handbook_code, HandbookPage.deleted_at.is_(None))
        .order_by(HandbookPage.sort.desc(), HandbookPage.code.asc())
    )
    stmt = stmt.where(
        HandbookPage.parent_code.is_(None) if parent_code is None else HandbookPage.parent_code == parent_code
    )
    async with session_scope() as s:
        return list((await s.scalars(stmt)).all())


# ── create ────────────────────────────────────────────────────────────────────


async def test_a_page_lands_under_its_parent_at_the_end_of_the_row(tree):
    assert tree["test"].parent_code is None
    assert tree["fixtures"].parent_code == tree["test"].code
    assert {n.handbook_code for n in (tree["test"], tree["factories"])} == {tree["python"].code}
    assert await _order(tree["python"].code, None) == ["test", "lint"]


async def test_the_fourth_level_is_allowed_the_fifth_refused(tree):
    with pytest.raises(ValueError, match="reach 5 levels, the limit is 4"):
        await page_create(parent_code=tree["factories"].code, segment="deep", title="Глубже")

    assert await _order(tree["python"].code, tree["factories"].code) == []
    await page_create(parent_code=tree["fixtures"].code, segment="pytest", title="Pytest")


async def test_a_segment_taken_among_siblings_is_refused_naming_the_sibling(tree):
    with pytest.raises(ValueError, match=f"taken under the handbook 'python' by the page 'Тесты' \\(HANDBOOK@{tree['test'].code}\\)"):
        await page_create(parent_code=tree["python"].code, segment="test", title="Ещё")

    assert await _order(tree["python"].code, None) == ["test", "lint"]
    await page_create(parent_code=tree["lint"].code, segment="test", title="Тест линтера")


async def test_a_bad_segment_is_refused(tree):
    with pytest.raises(ValueError, match="only a-z"):
        await page_create(parent_code=tree["python"].code, segment="Тесты", title="Тесты")


async def test_nothing_is_added_to_a_deleted_handbook_or_page(tree):
    await page_delete(tree["lint"].code)
    with pytest.raises(ValueError, match="neither a live handbook nor a live page"):
        await page_create(parent_code=tree["lint"].code, segment="ruff", title="Ruff")

    await handbook_delete(tree["python"].code)
    with pytest.raises(ValueError, match="deleted handbook"):
        await page_create(parent_code=tree["python"].code, segment="new", title="Новое")


# ── edit and move ─────────────────────────────────────────────────────────────


async def test_fields_change_and_others_stay(tree):
    row = await page_update(tree["test"].code, body="Кратко о тестах")

    assert (row.body, row.title, row.segment) == ("Кратко о тестах", "Тесты", "test")


async def test_a_rename_to_a_sibling_segment_is_refused_and_to_its_own_is_not(tree):
    with pytest.raises(ValueError, match="taken under the handbook 'python'"):
        await page_update(tree["lint"].code, segment="test")

    assert (await _row(tree["lint"].code)).segment == "lint"
    assert (await page_update(tree["lint"].code, segment="lint", title="Ruff")).title == "Ruff"


async def test_a_move_carries_the_branch_and_lands_at_the_end(tree):
    await page_update(tree["fixtures"].code, parent_code=tree["lint"].code)

    assert (await _row(tree["fixtures"].code)).parent_code == tree["lint"].code
    assert (await _row(tree["factories"].code)).parent_code == tree["fixtures"].code


async def test_a_move_under_its_own_branch_is_a_loop(tree):
    with pytest.raises(ValueError, match="inside its own branch"):
        await page_update(tree["test"].code, parent_code=tree["factories"].code)
    with pytest.raises(ValueError, match="inside its own branch"):
        await page_update(tree["test"].code, parent_code=tree["test"].code)

    assert (await _row(tree["test"].code)).parent_code is None


async def test_a_move_counts_the_height_of_the_moved_branch(tree):
    """``test`` is a branch of three levels; under ``lint`` (2) it would reach 5."""
    with pytest.raises(ValueError, match="reach 5 levels, the limit is 4"):
        await page_update(tree["test"].code, parent_code=tree["lint"].code)
    assert (await _row(tree["test"].code)).parent_code is None

    await page_update(tree["fixtures"].code, parent_code=tree["lint"].code)
    await page_update(tree["test"].code, parent_code=tree["lint"].code)


async def test_a_move_into_another_handbook_carries_the_whole_branch(tree):
    vue = await handbook_create(segment="vue", title="Vue")
    style = await page_create(parent_code=vue.code, segment="style", title="Стиль")

    await page_update(tree["fixtures"].code, parent_code=style.code)

    moved = [await _row(tree[name].code) for name in ("fixtures", "factories")]
    assert {row.handbook_code for row in moved} == {vue.code}
    assert moved[0].parent_code == style.code
    assert moved[1].parent_code == tree["fixtures"].code
    assert await _order(tree["python"].code, tree["test"].code) == []


async def test_a_move_from_one_top_level_to_another_handbooks_top_level(tree):
    """Both parents are ``None`` — the move is in the handbook, not in the parent."""
    vue = await handbook_create(segment="vue", title="Vue")
    await page_create(parent_code=vue.code, segment="style", title="Стиль")

    await page_update(tree["lint"].code, parent_code=vue.code, after_code=None)

    assert (await _row(tree["lint"].code)).handbook_code == vue.code
    assert await _order(vue.code, None) == ["lint", "style"]
    assert await _order(tree["python"].code, None) == ["test"]


async def test_a_move_into_another_handbook_keeps_its_segment_and_depth_rules(tree):
    vue = await handbook_create(segment="vue", title="Vue")
    await page_create(parent_code=vue.code, segment="lint", title="ESLint")
    deep = await page_create(parent_code=vue.code, segment="deep", title="Глубоко")

    with pytest.raises(ValueError, match="taken under the handbook 'vue'"):
        await page_update(tree["lint"].code, parent_code=vue.code)
    with pytest.raises(ValueError, match="reach 5 levels, the limit is 4"):
        await page_update(tree["test"].code, parent_code=deep.code)

    assert {(await _row(tree[n].code)).handbook_code for n in ("lint", "test", "factories")} == {
        tree["python"].code
    }


async def test_deleted_rows_of_a_moved_branch_follow_it_and_come_back_there(tree):
    vue = await handbook_create(segment="vue", title="Vue")
    await page_delete(tree["factories"].code)

    await page_update(tree["test"].code, parent_code=vue.code)

    assert (await _row(tree["factories"].code)).handbook_code == vue.code
    assert await page_restore(tree["factories"].code)
    assert await _order(vue.code, tree["fixtures"].code) == ["factories"]


async def test_a_move_into_a_row_holding_the_segment_is_refused(tree):
    await page_create(parent_code=tree["lint"].code, segment="fixtures", title="Фикстуры линтера")

    with pytest.raises(ValueError, match="taken under the page 'lint'"):
        await page_update(tree["fixtures"].code, parent_code=tree["lint"].code)
    assert (await _row(tree["fixtures"].code)).parent_code == tree["test"].code


async def test_a_move_to_the_top_level_goes_through_the_handbook(tree):
    await page_update(tree["factories"].code, parent_code=tree["python"].code)

    assert (await _row(tree["factories"].code)).parent_code is None
    assert await _order(tree["python"].code, None) == ["test", "lint", "factories"]


async def test_after_places_among_siblings(tree):
    await page_update(tree["lint"].code, after_code=None)
    assert await _order(tree["python"].code, None) == ["lint", "test"]

    await page_update(tree["lint"].code, after_code=tree["test"].code)
    assert await _order(tree["python"].code, None) == ["test", "lint"]


async def test_after_a_page_of_another_row_is_refused(tree):
    with pytest.raises(ValueError, match="not a sibling"):
        await page_update(tree["lint"].code, after_code=tree["fixtures"].code)


async def test_a_move_with_a_place_lands_there(tree):
    await page_update(tree["factories"].code, parent_code=tree["python"].code, after_code=None)

    assert await _order(tree["python"].code, None) == ["factories", "test", "lint"]


# ── delete and restore ────────────────────────────────────────────────────────


async def test_a_page_with_live_children_is_not_deleted_alone(tree):
    with pytest.raises(ValueError, match=f"1 live child page\\(s\\): HANDBOOK@{tree['fixtures'].code} \\(fixtures\\)"):
        await page_delete(tree["test"].code)

    assert (await _row(tree["test"].code)).deleted_at is None
    assert await page_delete(tree["lint"].code)


async def test_a_branch_goes_under_one_mark_and_comes_back_whole(tree):
    await page_delete(tree["test"].code, with_branch=True)

    marks = {(await _row(tree[k].code)).deleted_at for k in ("test", "fixtures", "factories")}
    assert len(marks) == 1 and None not in marks

    assert await page_restore(tree["test"].code)
    for key in ("test", "fixtures", "factories"):
        assert (await _row(tree[key].code)).deleted_at is None, key


async def test_a_restore_leaves_an_earlier_separate_deletion_deleted(tree):
    await page_delete(tree["factories"].code)
    await page_delete(tree["test"].code, with_branch=True)

    await page_restore(tree["test"].code)
    assert (await _row(tree["fixtures"].code)).deleted_at is None
    assert (await _row(tree["factories"].code)).deleted_at is not None


async def test_a_deleted_page_frees_its_segment_and_its_restore_is_refused_while_taken(tree):
    await page_delete(tree["lint"].code)
    await page_create(parent_code=tree["python"].code, segment="lint", title="Новый линтер")

    with pytest.raises(ValueError, match="taken under the handbook 'python'"):
        await page_restore(tree["lint"].code)
    assert (await _row(tree["lint"].code)).deleted_at is not None


async def test_a_page_under_a_deleted_parent_is_not_restored_alone(tree):
    await page_delete(tree["factories"].code)
    await page_delete(tree["test"].code, with_branch=True)

    with pytest.raises(ValueError, match="under a deleted page"):
        await page_restore(tree["factories"].code)
    assert (await _row(tree["factories"].code)).deleted_at is not None


async def test_a_restore_that_would_overflow_the_depth_is_refused(tree):
    """``factories`` left alone; then its branch's root moved deeper — bringing it back would make
    five levels."""
    await page_delete(tree["factories"].code)
    await page_update(tree["test"].code, parent_code=tree["lint"].code)

    with pytest.raises(ValueError, match="reach 5 levels"):
        await page_restore(tree["factories"].code)
    assert (await _row(tree["factories"].code)).deleted_at is not None


async def test_a_hard_delete_of_a_branch_removes_every_row(tree):
    await page_delete(tree["test"].code, with_branch=True, hard=True)

    for key in ("test", "fixtures", "factories"):
        assert await _row(tree[key].code) is None, key
    assert await _row(tree["lint"].code) is not None


async def test_edits_of_a_deleted_page_return_none(tree):
    await page_delete(tree["lint"].code)

    assert await page_update(tree["lint"].code, title="Правка") is None
    assert not await page_restore(tree["test"].code)
