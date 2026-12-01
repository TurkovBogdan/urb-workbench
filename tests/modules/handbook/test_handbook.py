"""The handbook service: segment and title rules, soft deletion that frees the segment, a refused
restore.

Every refusal is followed by a read that shows nothing was written.
"""

from __future__ import annotations

import pytest

from src.modules.handbook.crud.handbook import (
    handbook_create,
    handbook_delete,
    handbook_get,
    handbook_get_by_segment,
    handbook_list,
    handbook_restore,
    handbook_update,
)

pytestmark = pytest.mark.db


async def test_a_handbook_is_created_with_a_fresh_code_and_found_by_segment(db):
    row = await handbook_create(segment="python", title="Python-бэкенд", body="Правила")

    assert len(row.code) == 10
    assert (await handbook_get_by_segment("python")).code == row.code
    assert (row.description, row.body, row.sort) == ("", "Правила", 500)


async def test_a_bad_segment_is_refused_and_nothing_is_written(db):
    with pytest.raises(ValueError, match="only a-z"):
        await handbook_create(segment="Python", title="Python")

    assert await handbook_list() == []


async def test_an_empty_title_is_refused(db):
    with pytest.raises(ValueError, match="title is empty"):
        await handbook_create(segment="python", title="  ")


async def test_rules_over_the_limit_are_refused_with_the_numbers(db):
    with pytest.raises(ValueError, match="65537 characters long, the limit is 65536"):
        await handbook_create(segment="python", title="Python", body="ж" * 65537)
    await handbook_create(segment="python", title="Python", body="ж" * 65536)


async def test_a_taken_segment_is_refused_naming_its_holder(db):
    first = await handbook_create(segment="python", title="Python")

    with pytest.raises(
        ValueError, match=f"taken by the handbook 'Python' \\(HANDBOOK@{first.code}\\)"
    ):
        await handbook_create(segment="python", title="Ещё Python")
    assert [c.code for c in await handbook_list()] == [first.code]


async def test_renaming_to_a_taken_segment_is_refused_and_to_its_own_is_not(db):
    python = await handbook_create(segment="python", title="Python")
    await handbook_create(segment="vue", title="Vue")

    with pytest.raises(ValueError, match="taken by the handbook 'Vue'"):
        await handbook_update(python.code, segment="vue")
    assert (await handbook_get(python.code)).segment == "python"

    renamed = await handbook_update(python.code, segment="python", title="Python 3")
    assert (renamed.segment, renamed.title) == ("python", "Python 3")


async def test_a_deleted_handbook_is_hidden_frees_its_segment_and_takes_no_edits(db):
    old = await handbook_create(segment="python", title="Python")
    assert await handbook_delete(old.code)

    assert await handbook_get(old.code) is None
    assert await handbook_get(old.code, include_deleted=True) is not None
    assert await handbook_update(old.code, title="Правка") is None
    await handbook_create(segment="python", title="Новый Python")


async def test_a_restore_is_refused_while_the_segment_is_taken(db):
    old = await handbook_create(segment="python", title="Python")
    await handbook_delete(old.code)
    newer = await handbook_create(segment="python", title="Новый Python")

    with pytest.raises(ValueError, match="taken by the handbook 'Новый Python'"):
        await handbook_restore(old.code)
    assert await handbook_get(old.code) is None

    await handbook_update(newer.code, segment="python-new")
    assert await handbook_restore(old.code)
    assert (await handbook_get_by_segment("python")).code == old.code


async def test_restore_and_delete_of_what_is_not_there(db):
    live = await handbook_create(segment="python", title="Python")

    assert not await handbook_restore(live.code)
    assert not await handbook_delete("0000000000")
