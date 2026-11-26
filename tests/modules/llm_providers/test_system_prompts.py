"""System prompts on in-memory SQLite: groups, prompts, reordering, every refusal by its code, and
the chats that take a prompt by its code."""

from __future__ import annotations

from typing import Any

import pytest

from src.core.database import write_scope
from src.modules.llm_providers.constants import (
    SESSION_STATUS_ACTIVE,
    SESSION_TYPE_CHAT,
    SORT_DEFAULT,
    SORT_STEP,
)
from src.modules.llm_providers.crud import system_prompt as prompt_crud
from src.modules.llm_providers.crud import system_prompt_group as group_crud
from src.modules.llm_providers.crud.session import session_create, session_get
from src.modules.llm_providers.errors import (
    FIELD_NOT_NULLABLE,
    GROUP_ALREADY_FIRST,
    GROUP_ALREADY_LAST,
    GROUP_NOT_EMPTY,
    GROUP_NOT_FOUND,
    SYSTEM_PROMPT_AFTER_ITSELF,
    SYSTEM_PROMPT_CODE_TAKEN,
    SYSTEM_PROMPT_NEIGHBOUR_MISSING,
    SYSTEM_PROMPT_NOT_FOUND,
    SystemPromptRefusal,
)
from src.modules.llm_providers.models import LlmProvidersSession

pytestmark = pytest.mark.db

_BASE = "/llm-providers"


async def _group(title: str, sort: int = SORT_DEFAULT):
    return await group_crud.group_create(title=title, sort=sort)


async def _prompt(group_id: int, code: str, sort: int = SORT_DEFAULT):
    return await prompt_crud.prompt_create(group_id=group_id, code=code, title=code.title(), sort=sort)


async def _codes(group_id: int) -> list[str]:
    return [row.code for row in await prompt_crud.prompt_list(group_id=group_id)]


async def _foreign_session(meta: dict[str, Any]) -> LlmProvidersSession:
    """A session of a type this installation does not write — one brought over from another
    project's database. ``session_create`` refuses the type, so the row goes in directly."""
    async with write_scope() as s:
        row = LlmProvidersSession(type="prompt_pair", status=SESSION_STATUS_ACTIVE, meta=meta)
        s.add(row)
        await s.flush()
    return row


# ── groups ──────────────────────────────────────────────────────────────


async def test_group_defaults_and_display_order(db):
    low = await _group("Low", sort=100)
    b = await _group("B")
    a = await _group("A")

    rows = await group_crud.group_list()

    assert b.sort == SORT_DEFAULT
    assert (b.description, b.icon, b.color) == ("", "", "")
    # A bigger sort stands higher; equal ones go by title.
    assert [row.id for row in rows] == [a.id, b.id, low.id]


async def test_group_move_swaps_with_the_neighbour_and_renumbers(db):
    first = await _group("First", sort=900)
    second = await _group("Second", sort=900)
    third = await _group("Third", sort=10)

    await group_crud.group_move(third.id, -1)

    rows = await group_crud.group_list()
    assert [row.title for row in rows] == ["First", "Third", "Second"]
    assert [row.sort for row in rows] == [SORT_DEFAULT + 2 * SORT_STEP, SORT_DEFAULT + SORT_STEP, SORT_DEFAULT]
    assert first.id != second.id


@pytest.mark.parametrize(
    ("title", "direction", "code"),
    [("Top", -1, GROUP_ALREADY_FIRST), ("Bottom", 1, GROUP_ALREADY_LAST)],
)
async def test_group_move_past_the_edge_is_refused_by_its_code(db, title, direction, code):
    await _group("Top", sort=900)
    await _group("Bottom", sort=100)
    target = next(row for row in await group_crud.group_list() if row.title == title)

    with pytest.raises(SystemPromptRefusal) as refused:
        await group_crud.group_move(target.id, direction)

    assert (refused.value.code, refused.value.params) == (code, {"title": title})


async def test_equal_groups_stand_by_the_lower_cased_title_as_on_the_screen(db):
    """SQLite's ``ORDER BY title`` would put capitals before small letters and Cyrillic capitals
    before Cyrillic small ones; the screen compares lower-cased titles, and a step named there must
    meet the same neighbour here."""
    writers = await _group("Writers")
    agents = await _group("agents")
    analysts = await _group("Аналитики")
    cyrillic_agents = await _group("агенты")

    assert [row.id for row in await group_crud.group_list()] == [
        agents.id,
        writers.id,
        cyrillic_agents.id,
        analysts.id,
    ]

    await group_crud.group_move(agents.id, 1)

    assert [row.title for row in await group_crud.group_list()] == [
        "Writers",
        "agents",
        "агенты",
        "Аналитики",
    ]


async def test_non_empty_group_cannot_be_deleted(db):
    group = await _group("G")
    await _prompt(group.id, "p1")

    with pytest.raises(SystemPromptRefusal) as refused:
        await group_crud.group_delete_by_id(group.id)

    assert (refused.value.code, refused.value.params) == (GROUP_NOT_EMPTY, {"title": "G", "count": 1})
    assert await group_crud.group_get(group.id) is not None


async def test_empty_group_is_deleted(db):
    group = await _group("G")

    assert await group_crud.group_delete_by_id(group.id) is True
    assert await group_crud.group_delete_by_id(group.id) is False


# ── prompts ─────────────────────────────────────────────────────────────


async def test_prompt_code_is_unique_across_groups(db):
    one, two = await _group("One"), await _group("Two")
    await _prompt(one.id, "enhancer")

    with pytest.raises(SystemPromptRefusal) as refused:
        await _prompt(two.id, "enhancer")

    assert (refused.value.code, refused.value.params) == (SYSTEM_PROMPT_CODE_TAKEN, {"code": "enhancer"})


async def test_renaming_a_prompt_onto_a_taken_code_is_refused(db):
    group = await _group("G")
    await _prompt(group.id, "a")
    b = await _prompt(group.id, "b")

    with pytest.raises(SystemPromptRefusal) as refused:
        await prompt_crud.prompt_update(b.id, {"code": "a"})
    # Its own code is no conflict.
    assert (await prompt_crud.prompt_update(b.id, {"code": "b", "title": "B2"})).title == "B2"
    assert refused.value.code == SYSTEM_PROMPT_CODE_TAKEN


async def test_prompt_into_a_missing_group_is_refused(db):
    with pytest.raises(SystemPromptRefusal) as refused:
        await _prompt(999, "x")

    assert (refused.value.code, refused.value.params) == (GROUP_NOT_FOUND, {"group_id": 999})


async def test_prompt_is_found_by_code(db):
    group = await _group("G")
    made = await _prompt(group.id, "enhancer")

    assert (await prompt_crud.prompt_get_by_code("enhancer")).id == made.id
    assert await prompt_crud.prompt_get_by_code("missing") is None


async def test_search_looks_into_code_title_description_and_text(db):
    group = await _group("G")
    await prompt_crud.prompt_create(group_id=group.id, code="a", title="Alpha", text="write a haiku")
    await prompt_crud.prompt_create(group_id=group.id, code="b", title="Beta", description="HAIKU helper")
    await prompt_crud.prompt_create(group_id=group.id, code="c", title="Gamma")

    found = [row.code for row in await prompt_crud.prompt_list(query="haiku")]

    assert sorted(found) == ["a", "b"]


async def test_search_folds_the_case_of_cyrillic_in_every_field(db):
    """SQLite's ``lower()`` and ``ILIKE`` fold ASCII only: the prompts are matched in Python, so
    «ревью» finds «Ревью» in a title, a description and a text alike — as on PostgreSQL."""
    group = await _group("G")
    await prompt_crud.prompt_create(group_id=group.id, code="title", title="Промпт для Ревью")
    await prompt_crud.prompt_create(group_id=group.id, code="desc", title="t", description="РЕВЬЮ кода")
    await prompt_crud.prompt_create(group_id=group.id, code="text", title="t", text="Сделай Ревью.")
    await prompt_crud.prompt_create(group_id=group.id, code="other", title="Перевод")

    found = sorted(row.code for row in await prompt_crud.prompt_list(query="ревью"))

    assert found == ["desc", "text", "title"]


# ── reordering ──────────────────────────────────────────────────────────


async def test_reorder_within_a_group(db):
    group = await _group("G")
    a = await _prompt(group.id, "a", sort=900)
    await _prompt(group.id, "b", sort=800)
    c = await _prompt(group.id, "c", sort=700)

    await prompt_crud.prompt_reorder(c.id, after_id=a.id)

    assert await _codes(group.id) == ["a", "c", "b"]
    rows = await prompt_crud.prompt_list(group_id=group.id)
    assert [row.sort for row in rows] == [SORT_DEFAULT + 2 * SORT_STEP, SORT_DEFAULT + SORT_STEP, SORT_DEFAULT]


async def test_reorder_among_equal_sorts_finds_the_neighbour_the_screen_named(db):
    """New prompts all take the default sort, so the tie decides the row: the screen shows
    alpha, Beta, gamma, and «under alpha» must mean the same place here."""
    group = await _group("G")
    alpha = await prompt_crud.prompt_create(group_id=group.id, code="alpha", title="alpha")
    await prompt_crud.prompt_create(group_id=group.id, code="beta", title="Beta")
    gamma = await prompt_crud.prompt_create(group_id=group.id, code="gamma", title="gamma")

    assert await _codes(group.id) == ["alpha", "beta", "gamma"]

    await prompt_crud.prompt_reorder(gamma.id, after_id=alpha.id)

    assert await _codes(group.id) == ["alpha", "gamma", "beta"]


async def test_reorder_to_the_top(db):
    group = await _group("G")
    await _prompt(group.id, "a", sort=900)
    b = await _prompt(group.id, "b", sort=800)

    await prompt_crud.prompt_reorder(b.id, after_id=None)

    assert await _codes(group.id) == ["b", "a"]


async def test_reorder_moves_into_another_group_in_one_step(db):
    source, target = await _group("Source"), await _group("Target")
    moved = await _prompt(source.id, "moved")
    x = await _prompt(target.id, "x", sort=900)
    await _prompt(target.id, "y", sort=800)

    await prompt_crud.prompt_reorder(moved.id, after_id=x.id, group_id=target.id)

    assert await _codes(source.id) == []
    assert await _codes(target.id) == ["x", "moved", "y"]


async def test_moving_into_an_empty_group(db):
    source, target = await _group("Source"), await _group("Target")
    moved = await _prompt(source.id, "moved")

    await prompt_crud.prompt_reorder(moved.id, after_id=None, group_id=target.id)

    assert await _codes(target.id) == ["moved"]


async def test_anchor_from_another_group_is_refused_and_nothing_moves(db):
    """A neighbour from a stale list: the refusal rolls the move back too."""
    source, target, other = await _group("S"), await _group("T"), await _group("O")
    moved = await _prompt(source.id, "moved")
    stranger = await _prompt(other.id, "stranger")

    with pytest.raises(SystemPromptRefusal) as refused:
        await prompt_crud.prompt_reorder(moved.id, after_id=stranger.id, group_id=target.id)

    assert (refused.value.code, refused.value.params) == (
        SYSTEM_PROMPT_NEIGHBOUR_MISSING,
        {"after_id": stranger.id, "group_id": target.id},
    )
    assert (await prompt_crud.prompt_get(moved.id)).group_id == source.id


async def test_prompt_cannot_anchor_to_itself(db):
    group = await _group("G")
    a = await _prompt(group.id, "a")

    with pytest.raises(SystemPromptRefusal) as refused:
        await prompt_crud.prompt_reorder(a.id, after_id=a.id)

    assert (refused.value.code, refused.value.params) == (SYSTEM_PROMPT_AFTER_ITSELF, None)


async def test_update_group_change_keeps_sort(db):
    one, two = await _group("One"), await _group("Two")
    p = await _prompt(one.id, "p", sort=777)

    row = await prompt_crud.prompt_update(p.id, {"group_id": two.id})

    assert (row.group_id, row.sort) == (two.id, 777)


# ── the chats that take a prompt by its code ────────────────────────────


async def test_a_code_rename_carries_the_chats_over_a_foreign_session_too(db):
    group = await _group("G")
    prompt = await _prompt(group.id, "photo")
    agent = await session_create(type_=SESSION_TYPE_CHAT, meta={"model": "m", "system_prompt": "photo"})
    foreign = await _foreign_session({"system_prompt": "photo"})
    other = await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": "photos"})
    cleared = await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": None})
    bare = await session_create(type_=SESSION_TYPE_CHAT)

    await prompt_crud.prompt_update(prompt.id, {"code": "photo.v2", "title": "Photo 2"})

    assert (await session_get(agent.id)).meta == {"model": "m", "system_prompt": "photo.v2"}
    assert (await session_get(foreign.id)).meta == {"system_prompt": "photo.v2"}
    assert (await session_get(other.id)).meta == {"system_prompt": "photos"}
    assert (await session_get(cleared.id)).meta == {"system_prompt": None}
    assert (await session_get(bare.id)).meta == {}


async def test_an_edit_without_a_new_code_leaves_the_chats_alone(db):
    group = await _group("G")
    prompt = await _prompt(group.id, "photo")
    chat = await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": "photo"})
    before = (await session_get(chat.id)).updated_at

    await prompt_crud.prompt_update(prompt.id, {"code": "photo", "text": "New text."})

    after = await session_get(chat.id)
    assert (after.meta, after.updated_at) == ({"system_prompt": "photo"}, before)


async def test_a_refused_rename_moves_no_chat(db):
    group = await _group("G")
    prompt = await _prompt(group.id, "photo")
    await _prompt(group.id, "taken")
    chat = await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": "photo"})

    with pytest.raises(SystemPromptRefusal):
        await prompt_crud.prompt_update(prompt.id, {"code": "taken"})

    assert (await session_get(chat.id)).meta == {"system_prompt": "photo"}


async def test_chats_are_counted_per_code_a_foreign_session_included(db):
    await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": "photo"})
    await _foreign_session({"system_prompt": "photo"})
    await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": "anime"})
    await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": None})
    await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": ""})
    await session_create(type_=SESSION_TYPE_CHAT)

    assert await prompt_crud.prompt_chat_counts() == {"photo": 2, "anime": 1}


# ── API ─────────────────────────────────────────────────────────────────


async def _api_group(client, title="G", **extra):
    response = await client.post(f"{_BASE}/system-prompt-groups", json={"title": title, **extra})
    assert response.status_code == 201, response.text
    return response.json()


async def _api_prompt(client, group_id, code, **extra):
    response = await client.post(
        f"{_BASE}/system-prompts",
        json={"group_id": group_id, "code": code, "title": code, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_api_group_lifecycle_with_counts(client):
    group = await _api_group(client, "Tagging", icon="tags", color="violet", description="d")
    await _api_prompt(client, group["id"], "tagger", text="You tag.")

    listed = (await client.get(f"{_BASE}/system-prompt-groups")).json()
    patched = await client.patch(f"{_BASE}/system-prompt-groups/{group['id']}", json={"color": "teal"})

    assert listed[0]["prompt_count"] == 1
    assert listed[0]["sort"] == SORT_DEFAULT
    assert (listed[0]["icon"], listed[0]["color"]) == ("tags", "violet")
    assert patched.json()["color"] == "teal"
    assert patched.json()["prompt_count"] == 1


async def test_api_rows_count_the_chats_that_use_the_prompt(client):
    group = await _api_group(client)
    used = await _api_prompt(client, group["id"], "used")
    await _api_prompt(client, group["id"], "idle")
    await session_create(type_=SESSION_TYPE_CHAT, meta={"system_prompt": "used"})
    await _foreign_session({"system_prompt": "used"})

    listed = (await client.get(f"{_BASE}/system-prompts")).json()
    one = (await client.get(f"{_BASE}/system-prompts/{used['id']}")).json()
    renamed = await client.patch(f"{_BASE}/system-prompts/{used['id']}", json={"code": "used.v2"})

    assert {p["code"]: p["chat_count"] for p in listed} == {"used": 2, "idle": 0}
    assert one["chat_count"] == 2
    assert (renamed.json()["code"], renamed.json()["chat_count"]) == ("used.v2", 2)


async def test_api_non_empty_group_delete_is_409_with_its_code(client):
    group = await _api_group(client)
    await _api_prompt(client, group["id"], "p")

    response = await client.delete(f"{_BASE}/system-prompt-groups/{group['id']}")

    assert response.status_code == 409
    assert response.json()["code"] == GROUP_NOT_EMPTY
    assert response.json()["params"] == {"title": "G", "count": 1}


async def test_api_duplicate_code_is_409_with_its_code(client):
    group = await _api_group(client)
    await _api_prompt(client, group["id"], "p")

    response = await client.post(
        f"{_BASE}/system-prompts", json={"group_id": group["id"], "code": "p", "title": "again"}
    )

    assert response.status_code == 409
    assert (response.json()["code"], response.json()["params"]) == (SYSTEM_PROMPT_CODE_TAKEN, {"code": "p"})


async def test_api_prompt_into_a_missing_group_is_409_with_its_code(client):
    response = await client.post(
        f"{_BASE}/system-prompts", json={"group_id": 999, "code": "p", "title": "t"}
    )

    assert response.status_code == 409
    assert (response.json()["code"], response.json()["params"]) == (GROUP_NOT_FOUND, {"group_id": 999})


@pytest.mark.parametrize("code", ["Upper", "with space", "", "-lead", "кириллица"])
async def test_api_bad_code_is_422(client, code):
    group = await _api_group(client)

    response = await client.post(
        f"{_BASE}/system-prompts", json={"group_id": group["id"], "code": code, "title": "t"}
    )

    assert response.status_code == 422


@pytest.mark.parametrize("payload", [{"title": "  "}, {"title": None}, {"unknown": 1}, {"sort": -1}])
async def test_api_group_patch_refuses_bad_values(client, payload):
    group = await _api_group(client)

    response = await client.patch(f"{_BASE}/system-prompt-groups/{group['id']}", json=payload)

    assert response.status_code == 422


async def test_api_explicit_nulls_are_refused_by_their_code_and_nothing_is_written(client):
    group = await _api_group(client, "Kept")
    prompt = await _api_prompt(client, group["id"], "p", text="kept")

    group_null = await client.patch(
        f"{_BASE}/system-prompt-groups/{group['id']}", json={"title": None, "description": None}
    )
    prompt_null = await client.patch(f"{_BASE}/system-prompts/{prompt['id']}", json={"text": None})

    assert group_null.status_code == 422
    assert (group_null.json()["code"], group_null.json()["params"]) == (
        FIELD_NOT_NULLABLE,
        {"fields": "description, title"},
    )
    assert (prompt_null.json()["code"], prompt_null.json()["params"]) == (FIELD_NOT_NULLABLE, {"fields": "text"})
    assert (await client.get(f"{_BASE}/system-prompts/{prompt['id']}")).json()["text"] == "kept"
    assert [g["title"] for g in (await client.get(f"{_BASE}/system-prompt-groups")).json()] == ["Kept"]


async def test_api_reorder_across_groups_and_search(client):
    one = await _api_group(client, "One")
    two = await _api_group(client, "Two")
    moved = await _api_prompt(client, one["id"], "moved", text="needle")
    anchor = await _api_prompt(client, two["id"], "anchor")

    response = await client.post(
        f"{_BASE}/system-prompts/{moved['id']}/reorder",
        json={"after_id": anchor["id"], "group_id": two["id"]},
    )
    found = (await client.get(f"{_BASE}/system-prompts", params={"query": "needle"})).json()

    assert response.status_code == 200
    assert response.json()["group_id"] == two["id"]
    assert [p["code"] for p in found] == ["moved"]


async def test_api_search_finds_cyrillic_regardless_of_case(client):
    group = await _api_group(client)
    await _api_prompt(client, group["id"], "review", text="Промпт для Ревью")
    await _api_prompt(client, group["id"], "other", text="Перевод")

    found = (await client.get(f"{_BASE}/system-prompts", params={"query": "РЕВЬЮ"})).json()

    assert [p["code"] for p in found] == ["review"]


async def test_api_group_move_edge_is_409_with_its_code(client):
    group = await _api_group(client)

    response = await client.post(
        f"{_BASE}/system-prompt-groups/{group['id']}/move", json={"direction": -1}
    )

    assert response.status_code == 409
    assert (response.json()["code"], response.json()["params"]) == (GROUP_ALREADY_FIRST, {"title": "G"})


async def test_api_missing_things_are_404_with_their_codes(client):
    group_patch = await client.patch(f"{_BASE}/system-prompt-groups/9", json={"title": "x"})
    group_delete = await client.delete(f"{_BASE}/system-prompt-groups/9")
    group_move = await client.post(f"{_BASE}/system-prompt-groups/9/move", json={"direction": 1})
    prompt_get = await client.get(f"{_BASE}/system-prompts/9")
    prompt_patch = await client.patch(f"{_BASE}/system-prompts/9", json={"title": "x"})
    prompt_delete = await client.delete(f"{_BASE}/system-prompts/9")
    prompt_reorder = await client.post(f"{_BASE}/system-prompts/9/reorder", json={"after_id": None})

    for response in (group_patch, group_delete, group_move):
        assert (response.status_code, response.json()["code"], response.json()["params"]) == (
            404,
            GROUP_NOT_FOUND,
            {"group_id": 9},
        )
    for response in (prompt_get, prompt_patch, prompt_delete, prompt_reorder):
        assert (response.status_code, response.json()["code"], response.json()["params"]) == (
            404,
            SYSTEM_PROMPT_NOT_FOUND,
            {"prompt_id": 9},
        )
