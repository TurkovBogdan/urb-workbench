"""Groups: create, read, list, update, and a deletion that settles the fate of the researches."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import update

from src.core.database import write_scope
from src.modules.research.constants import (
    CODE_LEN,
    GROUP_COLOR_MAX,
    GROUP_DESCRIPTION_MAX,
    GROUP_ICON_MAX,
    GROUP_SORT_DEFAULT,
    GROUP_TITLE_MAX,
)
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.errors import (
    FIELD_CONTROL_CHARACTER,
    FIELD_TOO_LONG,
    GROUP_DELETED,
    GROUP_MOVE_TARGET_REQUIRED,
    GROUP_MOVE_TARGET_SELF,
    GROUP_NOT_FOUND,
    ResearchRuleError,
)
from src.modules.research.models import Research

from tests.modules.research.conftest import MISSING

pytestmark = pytest.mark.db


async def _worked_on(group_code: str, at: datetime) -> None:
    research = await research_crud.research_create(title=f"R-{group_code}", group_code=group_code)
    async with write_scope() as s:
        await s.execute(update(Research).where(Research.code == research.code).values(updated_at=at))


async def test_create_fills_the_defaults(db):
    row = await group_crud.group_create(title="Фронтенд")

    assert len(row.code) == CODE_LEN and row.code == row.code.upper()
    assert (row.description, row.icon, row.color, row.sort) == ("", "", "", GROUP_SORT_DEFAULT)
    assert row.deleted_at is None


async def test_create_keeps_the_look_and_the_position(db):
    row = await group_crud.group_create(title="Инфра", description="d", icon="server", color="blue", sort=900)

    stored = await group_crud.group_get(row.code)
    assert (stored.description, stored.icon, stored.color, stored.sort) == ("d", "server", "blue", 900)


async def test_codes_are_unique(db):
    assert (await group_crud.group_create(title="A")).code != (await group_crud.group_create(title="A")).code


@pytest.mark.parametrize(
    ("field", "limit"),
    [
        ("title", GROUP_TITLE_MAX),
        ("description", GROUP_DESCRIPTION_MAX),
        ("icon", GROUP_ICON_MAX),
        ("color", GROUP_COLOR_MAX),
    ],
)
async def test_a_field_over_its_column_is_refused_by_code_points(db, field, limit):
    fields = {"title": "Г", field: "я" * (limit + 1)}

    with pytest.raises(ResearchRuleError) as refused:
        await group_crud.group_create(**fields)

    assert refused.value.code == FIELD_TOO_LONG
    assert refused.value.params == {"field": f"Group {field}", "limit": limit, "length": limit + 1}
    assert await group_crud.group_list() == []


async def test_the_look_is_one_line(db):
    row = await group_crud.group_create(title="Г")

    for field in ("title", "icon", "color"):
        with pytest.raises(ResearchRuleError) as refused:
            await group_crud.group_update(row.code, **{field: "a\nb"})
        assert (refused.value.code, refused.value.params["control"]) == (FIELD_CONTROL_CHARACTER, "U+000A")

    stored = await group_crud.group_get(row.code)
    assert (stored.title, stored.icon, stored.color) == ("Г", "", "")


async def test_update_changes_only_the_fields_passed(db):
    row = await group_crud.group_create(title="Старое", description="описание", icon="folder", color="teal")

    updated = await group_crud.group_update(row.code, title="Новое")

    assert (updated.title, updated.description, updated.icon, updated.color) == (
        "Новое",
        "описание",
        "folder",
        "teal",
    )


async def test_an_empty_colour_clears_it_and_a_zero_sort_is_a_position(db):
    row = await group_crud.group_create(title="G", color="teal", sort=900)

    updated = await group_crud.group_update(row.code, color="", sort=0)

    assert (updated.color, updated.sort) == ("", 0)


async def test_list_by_position_then_title(db):
    await group_crud.group_create(title="Бета", sort=100)
    await group_crud.group_create(title="Альфа", sort=900)
    await group_crud.group_create(title="Аврора", sort=900)

    rows = await group_crud.group_list(sort_by="sort", sort_dir="desc")

    assert [row.title for row in rows] == ["Аврора", "Альфа", "Бета"]


async def test_the_default_order_is_where_work_happened_last_and_an_empty_group_sinks(db):
    old = await group_crud.group_create(title="Старая")
    fresh = await group_crud.group_create(title="Свежая")
    await group_crud.group_create(title="Пустая")
    await _worked_on(old.code, datetime(2026, 1, 1))
    await _worked_on(fresh.code, datetime(2026, 8, 1))

    for direction, expected in (("desc", ["Свежая", "Старая", "Пустая"]), ("asc", ["Старая", "Свежая", "Пустая"])):
        rows = await group_crud.group_list(sort_dir=direction)
        assert [row.title for row in rows] == expected, direction


async def test_a_deleted_research_does_not_count_as_work_in_its_group(db):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    await research_crud.research_delete(research.code)

    assert await research_crud.research_count_by_group_codes([group.code]) == {}
    assert await research_crud.research_updated_at_by_group_codes([group.code]) == {}


async def test_detach_ungroups_the_researches_and_the_trashed_ones_too(db):
    group = await group_crud.group_create(title="Полка")
    live = await research_crud.research_create(title="Живое", group_code=group.code)
    trashed = await research_crud.research_create(title="В корзине", group_code=group.code)
    await research_crud.research_delete(trashed.code)

    assert await group_crud.group_delete(group.code) is True

    assert (await group_crud.group_get(group.code)) is None
    assert (await group_crud.group_get(group.code, include_deleted=True)).deleted_at is not None
    assert (await research_crud.research_get(live.code)).group_code is None
    assert (await research_crud.research_get(trashed.code, include_deleted=True)).group_code is None


async def test_move_refiles_the_researches_into_the_target(db):
    source = await group_crud.group_create(title="Откуда")
    target = await group_crud.group_create(title="Куда")
    research = await research_crud.research_create(title="R", group_code=source.code)

    await group_crud.group_delete(source.code, researches="move", move_to=target.code)

    assert (await research_crud.research_get(research.code)).group_code == target.code


async def test_move_refiles_the_trashed_researches_too(db):
    """No research is left pointing at a deleted group: one in the trash moves with the live ones and
    comes back into the group it was moved to."""
    source = await group_crud.group_create(title="Откуда")
    target = await group_crud.group_create(title="Куда")
    trashed = await research_crud.research_create(title="В корзине", group_code=source.code)
    await research_crud.research_delete(trashed.code)

    await group_crud.group_delete(source.code, researches="move", move_to=target.code)

    assert (await research_crud.research_get(trashed.code, include_deleted=True)).group_code == target.code
    assert await research_crud.research_restore(trashed.code) is True
    assert (await research_crud.research_get(trashed.code)).group_code == target.code


async def test_an_unknown_fate_is_refused_and_nothing_is_written(db):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)

    with pytest.raises(ValueError, match="researches must be one of: detach, move, delete"):
        await group_crud.group_delete(group.code, researches="burn")

    assert (await group_crud.group_get(group.code)).deleted_at is None
    assert (await research_crud.research_get(research.code)).group_code == group.code


async def test_delete_takes_the_live_researches_to_the_trash_with_their_content(db):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    area = await area_crud.area_create(research_code=research.code, title="A")
    elsewhere = await research_crud.research_create(title="Чужое")

    await group_crud.group_delete(group.code, researches="delete")

    gone = await research_crud.research_get(research.code, include_deleted=True)
    assert gone.deleted_at is not None and gone.group_code is None
    assert (await area_crud.area_get(area.code, include_deleted=True)).deleted_at == gone.deleted_at
    assert (await research_crud.research_get(elsewhere.code)).deleted_at is None


async def test_a_research_trashed_before_its_group_keeps_its_own_mark(db):
    """A research keeps its group in the trash; when the group later takes the live ones with it, the
    earlier one is let go of the group but not marked again — its restore is its own."""
    group = await group_crud.group_create(title="Полка")
    earlier = await research_crud.research_create(title="Раньше", group_code=group.code)
    await research_crud.research_delete(earlier.code)
    mark = (await research_crud.research_get(earlier.code, include_deleted=True)).deleted_at
    await research_crud.research_create(title="Живое", group_code=group.code)

    await group_crud.group_delete(group.code, researches="delete")

    trashed = await research_crud.research_get(earlier.code, include_deleted=True)
    assert (trashed.deleted_at, trashed.group_code) == (mark, None)


async def test_a_research_deleted_with_its_group_comes_back_ungrouped(db):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    await group_crud.group_delete(group.code, researches="delete")

    assert await research_crud.research_restore(research.code) is True

    back = await research_crud.research_get(research.code)
    assert back is not None and back.group_code is None


async def test_a_restore_brings_back_the_group_alone(db):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    await group_crud.group_delete(group.code, researches="delete")

    assert await group_crud.group_restore(group.code) is True

    assert (await group_crud.group_get(group.code)) is not None
    assert (await research_crud.research_get(research.code)) is None


async def test_restore_answers_false_for_a_live_or_a_missing_group(db):
    group = await group_crud.group_create(title="Полка")

    assert await group_crud.group_restore(group.code) is False
    assert await group_crud.group_restore(MISSING) is False


@pytest.mark.parametrize(
    ("move_to", "code"),
    [(None, GROUP_MOVE_TARGET_REQUIRED), ("self", GROUP_MOVE_TARGET_SELF), (MISSING, GROUP_NOT_FOUND)],
)
async def test_a_bad_move_target_is_refused_and_nothing_is_written(db, move_to, code):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    target = group.code if move_to == "self" else move_to

    with pytest.raises(ResearchRuleError) as caught:
        await group_crud.group_delete(group.code, researches="move", move_to=target)

    assert caught.value.code == code
    assert (await group_crud.group_get(group.code)).deleted_at is None
    assert (await research_crud.research_get(research.code)).group_code == group.code


async def test_a_deleted_group_is_no_move_target(db):
    group = await group_crud.group_create(title="Полка")
    gone = await group_crud.group_create(title="Удалённая")
    await group_crud.group_delete(gone.code)

    with pytest.raises(ResearchRuleError) as caught:
        await group_crud.group_delete(group.code, researches="move", move_to=gone.code)

    assert caught.value.code == GROUP_DELETED
    assert caught.value.params == {"code": f"RESEARCH_GROUP@{gone.code}"}


async def test_deleting_a_deleted_group_again_keeps_its_mark(db):
    group = await group_crud.group_create(title="Полка")
    await group_crud.group_delete(group.code)
    mark = (await group_crud.group_get(group.code, include_deleted=True)).deleted_at

    assert await group_crud.group_delete(group.code) is True

    assert (await group_crud.group_get(group.code, include_deleted=True)).deleted_at == mark


async def test_a_purge_removes_the_row_and_the_foreign_key_ungroups(db):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)

    assert await group_crud.group_delete(group.code, hard=True) is True

    assert await group_crud.group_get(group.code, include_deleted=True) is None
    assert (await research_crud.research_get(research.code)).group_code is None


async def test_a_missing_group_is_none_or_false_everywhere(db):
    assert await group_crud.group_get(MISSING) is None
    assert await group_crud.group_update(MISSING, title="X") is None
    assert await group_crud.group_delete(MISSING) is False
    assert await group_crud.group_delete(MISSING, hard=True) is False


async def test_a_deleted_group_is_not_edited_and_not_listed(db):
    group = await group_crud.group_create(title="Полка")
    await group_crud.group_delete(group.code)

    assert await group_crud.group_update(group.code, title="X") is None
    assert await group_crud.group_list() == []
    assert [row.code for row in await group_crud.group_list(include_deleted=True)] == [group.code]
    assert await group_crud.group_search_texts() == []
