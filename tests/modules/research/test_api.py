"""HTTP API of ``research`` (``/internal/research``): the groups, the registry, the details with
their way up, renaming, the trash, the refetch, and the refusals by code."""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import update

from src.core.database import write_scope
from src.modules.research.constants import DOC_ERROR, DOC_FILTERED, DOC_KEPT
from src.modules.research.crud import area as area_crud
from src.modules.research.crud import group as group_crud
from src.modules.research.crud import note as note_crud
from src.modules.research.crud import research as research_crud
from src.modules.research.crud import source_document as source_document_crud
from src.modules.research.crud import source_query as source_query_crud
from src.modules.research.models import Research, ResearchSourceDocument
from src.modules.web_search.constants import EMPTY, REFETCH_CHUNK_MAX
from src.modules.web_search.crud import page as page_crud
from src.modules.web_search.crud import page_fetch as page_fetch_crud
from src.modules.web_search.providers.base import FetchOutcome

from tests.modules.research.conftest import BASE, MISSING, FetchStub, page_done, page_failed, tree

pytestmark = pytest.mark.db


async def _worked_on(title: str, at: datetime) -> str:
    group = await group_crud.group_create(title=title)
    research = await research_crud.research_create(title=f"R-{title}", group_code=group.code)
    async with write_scope() as s:
        await s.execute(update(Research).where(Research.code == research.code).values(updated_at=at))
    return group.code


async def _broken_tree(url: str) -> dict:
    """A research whose only source has no material: its page ended in ``error``."""
    research = await research_crud.research_create(title="Сломанное")
    area = await area_crud.area_create(research_code=research.code, title="Область")
    search = await source_query_crud.source_query_create(area_code=area.code, search_code="S000000007", query="q")
    page = await page_failed(url)
    source = await source_document_crud.source_document_create(
        query_code=search.code, page_code=page.code, status=DOC_ERROR
    )
    return {"research": research.code, "area": area.code, "query": search.code, "document": source.code, "page": page.code}


def _error(response) -> tuple[int, str | None]:
    return response.status_code, response.json().get("code")


# ── groups ────────────────────────────────────────────────────────────────────


async def test_create_group_answers_201_with_the_row(client):
    r = await client.post(
        f"{BASE}/groups", json={"title": "Экология", "description": "d", "icon": "flask", "color": "green", "sort": 900}
    )

    assert r.status_code == 201
    body = r.json()
    assert body["code"].startswith("RESEARCH_GROUP@")
    assert (body["title"], body["icon"], body["color"], body["sort"], body["deleted_at"]) == (
        "Экология",
        "flask",
        "green",
        900,
        None,
    )


async def test_create_group_fills_the_defaults_and_refuses_an_empty_title(client):
    body = (await client.post(f"{BASE}/groups", json={"title": "G"})).json()

    assert (body["sort"], body["description"], body["icon"], body["color"]) == (500, "", "", "")
    assert (await client.post(f"{BASE}/groups", json={"title": ""})).status_code == 422
    assert [row.title for row in await group_crud.group_list(include_deleted=True)] == ["G"]


async def test_update_group_replaces_the_card_and_keeps_an_omitted_sort(client):
    group = await group_crud.group_create(title="Старое", description="d", icon="folder", color="green", sort=900)

    body = (await client.put(f"{BASE}/groups/RESEARCH_GROUP@{group.code}", json={"title": "Новое", "icon": "flask"})).json()

    assert (body["title"], body["icon"], body["description"], body["color"], body["sort"]) == (
        "Новое",
        "flask",
        "",
        "",
        900,
    )
    zero = (await client.put(f"{BASE}/groups/{group.code}", json={"title": "G", "sort": 0})).json()
    assert zero["sort"] == 0


async def test_the_list_of_groups_sorts_and_carries_the_counts_and_the_look(client):
    small = await group_crud.group_create(title="Одна", icon="flask", color="green")
    big = await group_crud.group_create(title="Две")
    await research_crud.research_create(title="a", group_code=small.code)
    await research_crud.research_create(title="b", group_code=big.code)
    await research_crud.research_create(title="c", group_code=big.code)

    rows = (await client.get(f"{BASE}/groups", params={"sort_by": "research_count"})).json()

    assert [(row["title"], row["research_count"]) for row in rows] == [("Две", 2), ("Одна", 1)]
    assert (rows[1]["icon"], rows[1]["color"]) == ("flask", "green")


async def test_the_list_of_groups_defaults_to_where_work_happened_last(client):
    await _worked_on("Старая", datetime(2026, 1, 1, 10, 0, 0))
    await _worked_on("Свежая", datetime(2026, 8, 1, 10, 0, 0))
    await group_crud.group_create(title="Пустая")

    rows = (await client.get(f"{BASE}/groups")).json()
    unknown_key = (await client.get(f"{BASE}/groups", params={"sort_by": "; DROP TABLE"})).json()

    assert [row["title"] for row in rows] == ["Свежая", "Старая", "Пустая"]
    assert [row["title"] for row in unknown_key] == ["Свежая", "Старая", "Пустая"]
    assert rows[0]["research_updated_at"] == "2026-08-01 10:00:00"
    assert rows[2]["research_updated_at"] is None


async def test_a_missing_group_is_404_by_code_on_every_verb(client):
    for response in (
        await client.get(f"{BASE}/groups/{MISSING}"),
        await client.put(f"{BASE}/groups/{MISSING}", json={"title": "X"}),
        await client.delete(f"{BASE}/groups/{MISSING}"),
        await client.post(f"{BASE}/groups/{MISSING}/restore"),
        await client.delete(f"{BASE}/groups/{MISSING}/purge"),
    ):
        assert _error(response) == (404, "research.group.not_found")
    assert (await client.get(f"{BASE}/groups/{MISSING}")).json()["params"] == {"code": f"RESEARCH_GROUP@{MISSING}"}


async def test_a_code_of_another_type_is_400_without_a_code(client):
    for response in (
        await client.get(f"{BASE}/groups/TASK_GROUP@{MISSING}"),
        await client.get(f"{BASE}/researches/RESEARCH_AREA@{MISSING}"),
        await client.get(f"{BASE}/notes/TASK_NOTE@{MISSING}"),
        await client.get(f"{BASE}/source-documents/WEB_PAGE@{MISSING}"),
        await client.get(f"{BASE}/researches", params={"group_code": f"TASK_GROUP@{MISSING}"}),
    ):
        assert (response.status_code, response.json()["code"]) == (400, None)
        assert "while this argument takes" in response.json()["error"]


async def test_a_code_under_a_retired_word_is_400_even_when_its_hash_names_a_live_row(client):
    """The words before ``RESEARCH_`` are gone without a reading: the module knows only its own,
    so a code under a retired one is a mixed-up argument and never reaches the row it once named."""
    group = await group_crud.group_create(title="Группа")
    branch = await tree(group_code=group.code)

    for response in (
        await client.get(f"{BASE}/groups/RESEARCHGROUP@{group.code}"),
        await client.get(f"{BASE}/areas/AREA@{branch['area']}"),
        await client.get(f"{BASE}/notes/RESEARCHNOTE@{branch['note']}"),
        await client.get(f"{BASE}/source-queries/QUERY@{branch['query']}"),
        await client.get(f"{BASE}/source-documents/SOURCE@{branch['document']}"),
        await client.get(f"{BASE}/researches", params={"group_code": f"RESEARCHGROUP@{group.code}"}),
    ):
        assert (response.status_code, response.json()["code"]) == (400, None)
        assert "while this argument takes" in response.json()["error"]


# ── deleting a group: the fate of its researches ──────────────────────────────


async def test_delete_group_detaches_by_default_and_the_research_lands_ungrouped(client):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)

    assert (await client.delete(f"{BASE}/groups/{group.code}")).status_code == 204

    detail = (await client.get(f"{BASE}/researches/{research.code}")).json()
    assert (detail["group_code"], detail["title"]) == (None, "R")
    ungrouped = (await client.get(f"{BASE}/researches", params={"group_code": ""})).json()
    assert [row["code"] for row in ungrouped["items"]] == [f"RESEARCH@{research.code}"]


async def test_delete_group_moves_the_researches(client):
    source = await group_crud.group_create(title="Откуда")
    target = await group_crud.group_create(title="Куда")
    research = await research_crud.research_create(title="R", group_code=source.code)

    r = await client.delete(
        f"{BASE}/groups/{source.code}", params={"researches": "move", "move_to": f"RESEARCH_GROUP@{target.code}"}
    )

    assert r.status_code == 204
    assert (await research_crud.research_get(research.code)).group_code == target.code


async def test_delete_group_takes_the_researches_to_the_trash(client):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    area = await area_crud.area_create(research_code=research.code, title="A")

    assert (await client.delete(f"{BASE}/groups/{group.code}", params={"researches": "delete"})).status_code == 204

    assert (await client.get(f"{BASE}/researches")).json()["total"] == 0
    assert (await client.get(f"{BASE}/areas/{area.code}")).json()["deleted_at"] is not None


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"researches": "move"}, (400, "research.group.move_target_required")),
        ({"researches": "move", "move_to": "self"}, (400, "research.group.move_target_self")),
        ({"researches": "move", "move_to": MISSING}, (404, "research.group.not_found")),
    ],
)
async def test_a_bad_move_target_is_refused_and_the_group_stays(client, params, expected):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    if params.get("move_to") == "self":
        params = {**params, "move_to": group.code}

    r = await client.delete(f"{BASE}/groups/{group.code}", params=params)

    assert _error(r) == expected
    assert (await group_crud.group_get(group.code)) is not None
    assert (await research_crud.research_get(research.code)).group_code == group.code


async def test_a_deleted_move_target_is_409(client):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    gone = await group_crud.group_create(title="Удалённая")
    await group_crud.group_delete(gone.code)

    r = await client.delete(f"{BASE}/groups/{group.code}", params={"researches": "move", "move_to": gone.code})

    assert _error(r) == (409, "research.group.deleted")
    assert r.json()["params"] == {"code": f"RESEARCH_GROUP@{gone.code}"}
    assert (await group_crud.group_get(group.code)) is not None
    assert (await research_crud.research_get(research.code)).group_code == group.code


async def test_an_unknown_fate_is_422(client):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)

    assert (await client.delete(f"{BASE}/groups/{group.code}", params={"researches": "burn"})).status_code == 422
    assert (await research_crud.research_get(research.code)).group_code == group.code


async def test_the_group_trash_lists_restores_and_purges(client):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="R", group_code=group.code)
    await client.delete(f"{BASE}/groups/{group.code}")

    assert (await client.get(f"{BASE}/groups")).json() == []
    trash = (await client.get(f"{BASE}/groups", params={"include_deleted": "true"})).json()
    assert [(row["code"], row["deleted_at"] is not None) for row in trash] == [(f"RESEARCH_GROUP@{group.code}", True)]
    assert (await client.get(f"{BASE}/groups/{group.code}")).json()["deleted_at"] is not None

    edited = await client.put(f"{BASE}/groups/{group.code}", json={"title": "X"})
    assert _error(edited) == (409, "research.group.deleted")
    assert (await group_crud.group_get(group.code, include_deleted=True)).title == "Полка"

    restored = await client.post(f"{BASE}/groups/{group.code}/restore")
    assert (restored.status_code, restored.json()["deleted_at"]) == (200, None)
    assert (await research_crud.research_get(research.code)).group_code is None
    assert _error(await client.post(f"{BASE}/groups/{group.code}/restore")) == (409, "research.group.not_deleted")

    assert (await client.delete(f"{BASE}/groups/{group.code}/purge")).status_code == 204
    assert _error(await client.get(f"{BASE}/groups/{group.code}")) == (404, "research.group.not_found")


# ── the registry ──────────────────────────────────────────────────────────────


async def test_the_registry_row_carries_its_group_the_look_and_the_counters(client):
    group = await group_crud.group_create(title="Экология", icon="flask", color="green")
    research = await research_crud.research_create(title="Парки", group_code=group.code)
    await research_crud.research_create(title="Без полки")

    body = (await client.get(f"{BASE}/researches", params={"sort_by": "title", "sort_dir": "asc"})).json()

    assert body["total"] == 2
    loose, filed = body["items"]
    assert (filed["code"], filed["group_code"], filed["group_name"], filed["group_icon"], filed["group_color"]) == (
        f"RESEARCH@{research.code}",
        f"RESEARCH_GROUP@{group.code}",
        "Экология",
        "flask",
        "green",
    )
    assert (loose["group_code"], loose["group_name"], loose["group_icon"], loose["group_color"]) == (None, "", "", "")
    assert [filed[key] for key in ("area_count", "query_count", "document_count", "document_error")] == [0, 0, 0, 0]
    assert filed["deleted_at"] is None and filed["created_at"]


async def test_the_registry_counts_every_state_of_the_sources(client):
    branch = await tree()
    dead = await page_failed("https://example.test/dead")
    await source_document_crud.source_document_create(query_code=branch["query"], page_code=dead.code, status=DOC_ERROR)
    await source_document_crud.source_document_review(branch["document"], status=DOC_KEPT, relevance=8)

    [row] = (await client.get(f"{BASE}/researches")).json()["items"]

    assert (row["area_count"], row["query_count"], row["document_count"]) == (1, 1, 2)
    assert (row["document_kept"], row["document_filtered"], row["document_error"]) == (1, 0, 1)


async def test_the_registry_filters_by_group_and_refuses_an_unknown_one(client):
    group = await group_crud.group_create(title="Полка")
    await research_crud.research_create(title="На полке", group_code=group.code)
    await research_crud.research_create(title="Без полки")

    by_group = (await client.get(f"{BASE}/researches", params={"group_code": f"RESEARCH_GROUP@{group.code}"})).json()
    ungrouped = (await client.get(f"{BASE}/researches", params={"group_code": ""})).json()
    truncated = await client.get(f"{BASE}/researches", params={"group_code": "RESEARCH_GROUP@"})

    assert [row["title"] for row in by_group["items"]] == ["На полке"]
    assert [row["title"] for row in ungrouped["items"]] == ["Без полки"]
    assert truncated.status_code == 400
    unknown = await client.get(f"{BASE}/researches", params={"group_code": MISSING})
    assert _error(unknown) == (404, "research.group.not_found")


async def test_the_registry_search_goes_by_layers_inside_the_group(client):
    shelf = await group_crud.group_create(title="Полка")
    mine = await research_crud.research_create(title="Оренбург свой", group_code=shelf.code)
    await research_crud.research_create(title="Оренбург чужой")
    by_body = await research_crud.research_create(title="R", group_code=shelf.code)
    await research_crud.research_update(by_body.code, body="Синтез про ОРЕНБУРГ")

    inside = await client.get(
        f"{BASE}/researches", params={"query": "оренбург", "group_code": shelf.code, "sort_by": "title", "sort_dir": "asc"}
    )
    labels_only = await client.get(
        f"{BASE}/researches", params={"query": "оренбург", "group_code": shelf.code, "in_body": "false"}
    )
    blank = await client.get(f"{BASE}/researches", params={"query": "   "})
    nothing = await client.get(f"{BASE}/researches", params={"query": "чегонетнигде"})

    assert [row["title"] for row in inside.json()["items"]] == ["R", "Оренбург свой"]
    assert [row["code"] for row in labels_only.json()["items"]] == [f"RESEARCH@{mine.code}"]
    assert blank.json()["total"] == 3
    assert (nothing.json()["items"], nothing.json()["total"]) == ([], 0)


async def test_the_registry_search_reads_the_material_only_when_asked(client):
    branch = await tree()
    rich = await page_done("https://example.test/rich", "Материал про Оренбург")
    await source_document_crud.source_document_create(query_code=branch["query"], page_code=rich.code)

    without = (await client.get(f"{BASE}/researches", params={"query": "оренбург"})).json()
    with_sources = (await client.get(f"{BASE}/researches", params={"query": "оренбург", "in_sources": "true"})).json()

    assert without["total"] == 0
    assert [row["code"] for row in with_sources["items"]] == [f"RESEARCH@{branch['research']}"]


async def test_sorting_by_a_count_keeps_the_group_filter_and_its_total(client):
    """The counter is a subquery in ORDER BY: it must widen neither the filter nor its total."""
    group = await group_crud.group_create(title="Полка")
    filed = await research_crud.research_create(title="На полке", group_code=group.code)
    await area_crud.area_create(research_code=filed.code, title="Область")
    loose = await research_crud.research_create(title="Без полки")
    for index in range(3):
        await area_crud.area_create(research_code=loose.code, title=f"A{index}")

    body = (await client.get(f"{BASE}/researches", params={"group_code": group.code, "sort_by": "area_count"})).json()

    assert (body["total"], [row["title"] for row in body["items"]]) == (1, ["На полке"])


async def test_the_registry_sorts_and_pages(client):
    for title in ("Бета", "Альфа", "Гамма"):
        await research_crud.research_create(title=title)

    first = (await client.get(f"{BASE}/researches", params={"sort_by": "title", "sort_dir": "asc", "page_size": 2})).json()
    second = (
        await client.get(f"{BASE}/researches", params={"sort_by": "title", "sort_dir": "asc", "page_size": 2, "page": 2})
    ).json()

    assert [row["title"] for row in first["items"]] == ["Альфа", "Бета"]
    assert [row["title"] for row in second["items"]] == ["Гамма"]
    assert (first["total"], first["page"], first["page_size"]) == (3, 1, 2)
    assert (await client.get(f"{BASE}/researches", params={"page_size": 1001})).status_code == 422


async def test_the_registry_trash_is_listed_with_its_counters_whole(client):
    branch = await tree()
    await research_crud.research_create(title="Живое")
    await client.delete(f"{BASE}/researches/{branch['research']}")

    live = (await client.get(f"{BASE}/researches")).json()
    everything = (await client.get(f"{BASE}/researches", params={"include_deleted": "true", "sort_by": "title"})).json()

    assert [row["title"] for row in live["items"]] == ["Живое"]
    trashed = next(row for row in everything["items"] if row["code"] == f"RESEARCH@{branch['research']}")
    assert trashed["deleted_at"] is not None
    assert (trashed["area_count"], trashed["query_count"], trashed["document_count"]) == (1, 1, 1)


# ── a research ────────────────────────────────────────────────────────────────


async def test_the_detail_carries_the_group_the_body_and_the_children(client):
    group = await group_crud.group_create(title="Экология", icon="flask", color="green")
    branch = await tree(group_code=group.code)
    await research_crud.research_update(branch["research"], body="# Итог")

    body = (await client.get(f"{BASE}/researches/{branch['research']}")).json()

    assert (body["group_code"], body["group_name"], body["group_icon"], body["group_color"], body["body"]) == (
        f"RESEARCH_GROUP@{group.code}",
        "Экология",
        "flask",
        "green",
        "# Итог",
    )
    assert [area["code"] for area in body["areas"]] == [f"RESEARCH_AREA@{branch['area']}"]
    assert [note["code"] for note in body["notes"]] == [f"RESEARCH_NOTE@{branch['note']}"]
    [search] = body["queries"]
    assert (search["code"], search["area_code"], search["search_code"], search["query"]) == (
        f"RESEARCH_QUERY@{branch['query']}",
        f"RESEARCH_AREA@{branch['area']}",
        "WEB_SEARCH@SEARCH0001",
        "как оно работает",
    )


async def test_a_missing_research_is_404_by_code(client):
    for response in (
        await client.get(f"{BASE}/researches/{MISSING}"),
        await client.get(f"{BASE}/researches/{MISSING}/search", params={"q": "оренбург"}),
        await client.put(f"{BASE}/researches/{MISSING}/title", json={"title": "Имя"}),
        await client.put(f"{BASE}/researches/{MISSING}/description", json={"description": "Текст"}),
        await client.put(f"{BASE}/researches/{MISSING}/group", json={"group_code": None}),
        await client.delete(f"{BASE}/researches/{MISSING}"),
        await client.post(f"{BASE}/researches/{MISSING}/restore"),
        await client.delete(f"{BASE}/researches/{MISSING}/purge"),
    ):
        assert _error(response) == (404, "research.research.not_found")


async def test_rename_trims_returns_the_fresh_detail_and_keeps_the_rest(client):
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="Было", description="Описание", body="Тело", group_code=group.code)

    body = (await client.put(f"{BASE}/researches/RESEARCH@{research.code}/title", json={"title": "  Стало  "})).json()

    assert (body["title"], body["description"], body["body"], body["group_code"]) == (
        "Стало",
        "Описание",
        "Тело",
        f"RESEARCH_GROUP@{group.code}",
    )


@pytest.mark.parametrize("title", ["", "   ", "я" * 97])
async def test_an_unusable_title_is_422_and_nothing_changes(client, title):
    research = await research_crud.research_create(title="Было")

    r = await client.put(f"{BASE}/researches/{research.code}/title", json={"title": title})

    assert r.status_code == 422
    assert (await research_crud.research_get(research.code)).title == "Было"


async def test_the_description_is_trimmed_may_be_erased_and_has_its_ceiling(client):
    research = await research_crud.research_create(title="R", description="Было")
    url = f"{BASE}/researches/{research.code}/description"

    assert (await client.put(url, json={"description": "  Стало  "})).json()["description"] == "Стало"
    assert (await client.put(url, json={"description": "   "})).json()["description"] == ""
    assert (await client.put(url, json={"description": "я" * 513})).status_code == 422
    assert (await research_crud.research_get(research.code)).description == ""


async def test_a_control_character_is_400_naming_it_and_nothing_changes(client):
    """The CRUD's rule reaches the page as a refusal with a code, not as a server error."""
    group = await group_crud.group_create(title="Полка")
    research = await research_crud.research_create(title="Было", description="Описание")
    area = await area_crud.area_create(research_code=research.code, title="Зона")
    note = await note_crud.note_create(research_code=research.code, kind="idea", title="Заметка")

    for method, url, payload in (
        ("put", f"{BASE}/researches/{research.code}/title", {"title": "a\tb"}),
        ("put", f"{BASE}/researches/{research.code}/description", {"description": "a\x00b"}),
        ("put", f"{BASE}/areas/{area.code}/title", {"title": "a\x07b"}),
        ("put", f"{BASE}/areas/{area.code}/description", {"description": "a\x1bb"}),
        ("put", f"{BASE}/notes/{note.code}/title", {"title": "a\x7fb"}),
        ("put", f"{BASE}/notes/{note.code}/description", {"description": "a\x0cb"}),
        ("post", f"{BASE}/groups", {"title": "a\x00b"}),
        ("put", f"{BASE}/groups/{group.code}", {"title": "Полка", "icon": "a\nb"}),
    ):
        response = await getattr(client, method)(url, json=payload)
        assert _error(response) == (400, "research.field.control_character"), url
        assert response.json()["params"]["control"].startswith("U+")

    assert ((await research_crud.research_get(research.code)).title, len(await group_crud.group_list())) == ("Было", 1)
    assert (await research_crud.research_get(research.code)).description == "Описание"
    assert (await area_crud.area_get(area.code)).title == "Зона"
    assert (await note_crud.note_get(note.code)).title == "Заметка"
    assert (await group_crud.group_get(group.code)).icon == ""


async def test_the_group_of_a_research_is_set_moved_and_taken_off(client):
    old = await group_crud.group_create(title="Старая")
    new = await group_crud.group_create(title="Новая")
    research = await research_crud.research_create(title="R", group_code=old.code)
    url = f"{BASE}/researches/{research.code}/group"

    moved = (await client.put(url, json={"group_code": f"RESEARCH_GROUP@{new.code}"})).json()
    assert (moved["group_code"], moved["group_name"]) == (f"RESEARCH_GROUP@{new.code}", "Новая")
    counts = {row["code"]: row["research_count"] for row in (await client.get(f"{BASE}/groups")).json()}
    assert counts == {f"RESEARCH_GROUP@{old.code}": 0, f"RESEARCH_GROUP@{new.code}": 1}

    bare = (await client.put(url, json={"group_code": new.code})).json()
    assert bare["group_code"] == f"RESEARCH_GROUP@{new.code}"

    off = (await client.put(url, json={"group_code": None})).json()
    assert (off["group_code"], off["group_name"]) == (None, "")
    again = await client.put(url, json={"group_code": None})
    assert (again.status_code, again.json()["group_code"]) == (200, None)


async def test_a_research_is_not_filed_into_a_missing_or_deleted_group(client):
    group = await group_crud.group_create(title="Полка")
    gone = await group_crud.group_create(title="Удалённая")
    await group_crud.group_delete(gone.code)
    research = await research_crud.research_create(title="R", group_code=group.code)
    url = f"{BASE}/researches/{research.code}/group"

    assert _error(await client.put(url, json={"group_code": MISSING})) == (404, "research.group.not_found")
    assert _error(await client.put(url, json={"group_code": gone.code})) == (409, "research.group.deleted")
    assert (await research_crud.research_get(research.code)).group_code == group.code


async def test_the_deep_search_answers_with_the_codes_of_the_bodies(client):
    branch = await tree()
    await area_crud.area_update(branch["area"], body="Синтез про Оренбург")
    note = await note_crud.note_create(research_code=branch["research"], kind="result", title="Вывод")
    await note_crud.note_update(note.code, body="Заметка упоминает ОРЕНБУРГ")

    body = (await client.get(f"{BASE}/researches/{branch['research']}/search", params={"q": "оренбург"})).json()
    short = (await client.get(f"{BASE}/researches/{branch['research']}/search", params={"q": "о"})).json()

    assert body == {"areas": [f"RESEARCH_AREA@{branch['area']}"], "notes": [f"RESEARCH_NOTE@{note.code}"], "sources": []}
    assert short == {"areas": [], "notes": [], "sources": []}


async def test_the_group_search_answers_with_the_groups_and_the_ungrouped_flag(client):
    group = await group_crud.group_create(title="Экология", description="Про природу")
    await group_crud.group_create(title="Финансы")
    loose = await research_crud.research_create(title="Неразложенное")
    await research_crud.research_update(loose.code, body="Синтез про природу")

    body = (await client.get(f"{BASE}/groups/search", params={"q": "природ"})).json()
    shelves_only = (await client.get(f"{BASE}/groups/search", params={"q": "природ", "in_researches": "false"})).json()

    assert body == {"codes": [f"RESEARCH_GROUP@{group.code}"], "ungrouped": True}
    assert shelves_only == {"codes": [f"RESEARCH_GROUP@{group.code}"], "ungrouped": False}


# ── the trash of a research and of its children ───────────────────────────────


async def test_a_deleted_research_is_read_whole_with_its_children(client):
    branch = await tree()
    await client.delete(f"{BASE}/areas/{branch['area']}")

    assert (await client.delete(f"{BASE}/researches/{branch['research']}")).status_code == 204

    detail = (await client.get(f"{BASE}/researches/{branch['research']}")).json()
    assert detail["deleted_at"] is not None
    assert [area["code"] for area in detail["areas"]] == [f"RESEARCH_AREA@{branch['area']}"]
    assert all(row["deleted_at"] for row in (*detail["areas"], *detail["queries"], *detail["notes"]))
    documents = (await client.get(f"{BASE}/researches/{branch['research']}/documents")).json()
    assert [row["code"] for row in documents] == [f"RESEARCH_SOURCE@{branch['document']}"]
    assert (await client.get(f"{BASE}/source-documents/{branch['document']}")).json()["deleted_at"] is not None


async def test_a_live_research_hides_its_trashed_children(client):
    branch = await tree()

    await client.delete(f"{BASE}/areas/{branch['area']}")

    detail = (await client.get(f"{BASE}/researches/{branch['research']}")).json()
    assert (detail["areas"], detail["queries"]) == ([], [])
    assert [note["code"] for note in detail["notes"]] == [f"RESEARCH_NOTE@{branch['note']}"]
    assert (await client.get(f"{BASE}/researches/{branch['research']}/documents")).json() == []
    area = (await client.get(f"{BASE}/areas/{branch['area']}")).json()
    assert area["deleted_at"] is not None
    assert [row["code"] for row in (await client.get(f"{BASE}/areas/{branch['area']}/queries")).json()] == [
        f"RESEARCH_QUERY@{branch['query']}"
    ]


async def _labels(branch: dict) -> dict[str, tuple]:
    """What the narrow edits write, read past the trash."""
    research = await research_crud.research_get(branch["research"], include_deleted=True)
    area = await area_crud.area_get(branch["area"], include_deleted=True)
    note = await note_crud.note_get(branch["note"], include_deleted=True)
    return {
        "research": (research.title, research.description, research.group_code, research.deleted_at),
        "area": (area.title, area.description, area.deleted_at),
        "note": (note.title, note.description, note.deleted_at),
    }


@pytest.mark.parametrize(
    ("path", "payload", "code"),
    [
        ("researches/{research}/title", {"title": "X"}, "research.research.deleted"),
        ("researches/{research}/description", {"description": "X"}, "research.research.deleted"),
        ("researches/{research}/group", {"group_code": None}, "research.research.deleted"),
        ("areas/{area}/title", {"title": "X"}, "research.area.deleted"),
        ("areas/{area}/description", {"description": "X"}, "research.area.deleted"),
        ("notes/{note}/title", {"title": "X"}, "research.note.deleted"),
        ("notes/{note}/description", {"description": "X"}, "research.note.deleted"),
    ],
)
async def test_an_edit_in_the_trash_is_409_by_its_own_code_and_writes_nothing(client, path, payload, code):
    group = await group_crud.group_create(title="Полка")
    branch = await tree(group_code=group.code)
    await client.delete(f"{BASE}/researches/{branch['research']}")
    before = await _labels(branch)

    r = await client.put(f"{BASE}/{path.format(**branch)}", json=payload)

    assert _error(r) == (409, code)
    assert await _labels(branch) == before


async def test_a_restored_research_comes_back_with_what_left_with_it(client):
    branch = await tree()
    await client.delete(f"{BASE}/researches/{branch['research']}")

    restored = await client.post(f"{BASE}/researches/RESEARCH@{branch['research']}/restore")

    assert (restored.status_code, restored.json()["deleted_at"]) == (200, None)
    assert [area["deleted_at"] for area in restored.json()["areas"]] == [None]
    assert _error(await client.post(f"{BASE}/researches/{branch['research']}/restore")) == (
        409,
        "research.research.not_deleted",
    )


@pytest.mark.parametrize(
    ("path", "key", "code"),
    [
        ("areas", "area", "research.research.deleted"),
        ("notes", "note", "research.research.deleted"),
        ("source-queries", "query", "research.research.deleted"),
    ],
)
async def test_a_child_is_not_restored_under_a_deleted_research(client, path, key, code):
    branch = await tree()
    await client.delete(f"{BASE}/{path}/{branch[key]}")
    await client.delete(f"{BASE}/researches/{branch['research']}")

    r = await client.post(f"{BASE}/{path}/{branch[key]}/restore")

    assert _error(r) == (409, code)
    assert r.json()["params"] == {"code": f"RESEARCH@{branch['research']}"}
    for url in (f"{path}/{branch[key]}", f"researches/{branch['research']}", f"source-documents/{branch['document']}"):
        assert (await client.get(f"{BASE}/{url}")).json()["deleted_at"] is not None, url


async def test_a_search_is_not_restored_under_a_deleted_area(client):
    branch = await tree()
    await client.delete(f"{BASE}/source-queries/{branch['query']}")
    await client.delete(f"{BASE}/areas/{branch['area']}")

    r = await client.post(f"{BASE}/source-queries/{branch['query']}/restore")

    assert _error(r) == (409, "research.area.deleted")
    for url in (f"source-queries/{branch['query']}", f"areas/{branch['area']}", f"source-documents/{branch['document']}"):
        assert (await client.get(f"{BASE}/{url}")).json()["deleted_at"] is not None, url


@pytest.mark.parametrize(("path", "key", "noun"), [("areas", "area", "area"), ("notes", "note", "note"), ("source-queries", "query", "query")])
async def test_the_trash_of_a_child_restores_and_purges(client, path, key, noun):
    branch = await tree()
    url = f"{BASE}/{path}/{branch[key]}"

    assert (await client.delete(url)).status_code == 204
    assert (await client.delete(url)).status_code == 204
    assert (await client.get(url)).json()["deleted_at"] is not None
    restored = await client.post(f"{url}/restore")
    assert (restored.status_code, restored.json()["deleted_at"]) == (200, None)
    assert _error(await client.post(f"{url}/restore")) == (409, f"research.{noun}.not_deleted")
    assert (await client.delete(f"{url}/purge")).status_code == 204
    assert _error(await client.get(url)) == (404, f"research.{noun}.not_found")


async def test_a_purged_research_leaves_nothing_but_the_page(client):
    branch = await tree()

    assert (await client.delete(f"{BASE}/researches/{branch['research']}/purge")).status_code == 204

    for path, key, noun in (
        ("researches", "research", "research"),
        ("areas", "area", "area"),
        ("source-queries", "query", "query"),
        ("notes", "note", "note"),
    ):
        assert _error(await client.get(f"{BASE}/{path}/{branch[key]}")) == (404, f"research.{noun}.not_found")
    assert _error(await client.get(f"{BASE}/source-documents/{branch['document']}")) == (404, "research.source.not_found")
    assert await page_crud.page_get(branch["page"]) is not None


async def test_deleting_one_child_leaves_its_neighbours(client):
    branch = await tree()
    sibling_area = await area_crud.area_create(research_code=branch["research"], title="Вторая")
    sibling_note = await note_crud.note_create(research_code=branch["research"], kind="idea", title="Вторая")

    await client.delete(f"{BASE}/areas/{branch['area']}")
    await client.delete(f"{BASE}/notes/{branch['note']}")

    detail = (await client.get(f"{BASE}/researches/{branch['research']}")).json()
    assert [area["code"] for area in detail["areas"]] == [f"RESEARCH_AREA@{sibling_area.code}"]
    assert [note["code"] for note in detail["notes"]] == [f"RESEARCH_NOTE@{sibling_note.code}"]


# ── areas, notes, searches and sources ────────────────────────────────────────


async def test_an_area_names_its_research_and_keeps_its_brief_on_a_narrow_edit(client):
    branch = await tree()
    await area_crud.area_update(branch["area"], objective="Цель", scope="Границы", expectations="Ожидания", body="Синтез")

    renamed = (await client.put(f"{BASE}/areas/RESEARCH_AREA@{branch['area']}/title", json={"title": "Стало"})).json()
    described = (await client.put(f"{BASE}/areas/{branch['area']}/description", json={"description": "  d  "})).json()

    assert (renamed["title"], renamed["research_code"], renamed["research_title"]) == (
        "Стало",
        f"RESEARCH@{branch['research']}",
        "Исследование",
    )
    assert (described["description"], described["objective"], described["scope"], described["expectations"], described["body"]) == (
        "d",
        "Цель",
        "Границы",
        "Ожидания",
        "Синтез",
    )
    assert (await client.put(f"{BASE}/areas/{branch['area']}/description", json={"description": "я" * 513})).status_code == 422


async def test_a_note_names_its_research_and_keeps_its_kind_and_body(client):
    branch = await tree()
    await note_crud.note_update(branch["note"], body="Тело")

    renamed = (await client.put(f"{BASE}/notes/RESEARCH_NOTE@{branch['note']}/title", json={"title": "Стало"})).json()
    described = (await client.put(f"{BASE}/notes/{branch['note']}/description", json={"description": ""})).json()

    assert (renamed["code"], renamed["kind"], renamed["title"], renamed["research_title"]) == (
        f"RESEARCH_NOTE@{branch['note']}",
        "result",
        "Стало",
        "Исследование",
    )
    assert (described["description"], described["body"]) == ("", "Тело")


async def test_a_missing_area_note_search_or_source_is_404_by_code(client):
    for response, code in (
        (await client.get(f"{BASE}/areas/{MISSING}"), "research.area.not_found"),
        (await client.put(f"{BASE}/areas/{MISSING}/title", json={"title": "Имя"}), "research.area.not_found"),
        (await client.get(f"{BASE}/notes/{MISSING}"), "research.note.not_found"),
        (await client.put(f"{BASE}/notes/{MISSING}/description", json={"description": "x"}), "research.note.not_found"),
        (await client.get(f"{BASE}/source-queries/{MISSING}"), "research.query.not_found"),
        (await client.delete(f"{BASE}/source-queries/{MISSING}"), "research.query.not_found"),
        (await client.get(f"{BASE}/source-documents/{MISSING}"), "research.source.not_found"),
        (await client.post(f"{BASE}/source-documents/{MISSING}/refetch"), "research.source.not_found"),
    ):
        assert _error(response) == (404, code)


@pytest.mark.parametrize(
    ("method", "path", "payload", "code"),
    [
        ("PUT", "areas/{}/description", {"description": "x"}, "research.area.not_found"),
        ("DELETE", "areas/{}", None, "research.area.not_found"),
        ("POST", "areas/{}/restore", None, "research.area.not_found"),
        ("DELETE", "areas/{}/purge", None, "research.area.not_found"),
        ("PUT", "notes/{}/title", {"title": "Имя"}, "research.note.not_found"),
        ("DELETE", "notes/{}", None, "research.note.not_found"),
        ("POST", "notes/{}/restore", None, "research.note.not_found"),
        ("DELETE", "notes/{}/purge", None, "research.note.not_found"),
        ("POST", "source-queries/{}/restore", None, "research.query.not_found"),
        ("DELETE", "source-queries/{}/purge", None, "research.query.not_found"),
    ],
)
async def test_every_verb_on_a_missing_child_is_404_naming_it(client, method, path, payload, code):
    r = await client.request(method, f"{BASE}/{path.format(MISSING)}", json=payload)

    assert _error(r) == (404, code)
    word = {"area": "RESEARCH_AREA", "note": "RESEARCH_NOTE", "query": "RESEARCH_QUERY"}[code.split(".")[1]]
    assert r.json()["params"] == {"code": f"{word}@{MISSING}"}


async def test_a_search_detail_names_its_area_and_research_and_lists_its_sources(client):
    branch = await tree()

    body = (await client.get(f"{BASE}/source-queries/RESEARCH_QUERY@{branch['query']}")).json()

    assert (body["area_code"], body["area_title"], body["research_code"], body["research_title"]) == (
        f"RESEARCH_AREA@{branch['area']}",
        "Область",
        f"RESEARCH@{branch['research']}",
        "Исследование",
    )
    assert body["search_code"] == "WEB_SEARCH@SEARCH0001"
    assert [row["code"] for row in body["documents"]] == [f"RESEARCH_SOURCE@{branch['document']}"]


async def test_a_source_detail_carries_the_page_its_material_and_the_whole_way_up(client):
    branch = await tree()

    body = (await client.get(f"{BASE}/source-documents/RESEARCH_SOURCE@{branch['document']}")).json()

    assert (body["page_code"], body["url"], body["title"], body["body"], body["summary"], body["status"]) == (
        f"WEB_PAGE@{branch['page']}",
        "https://example.test/a",
        "Страница",
        "# material",
        "snip",
        "pending",
    )
    assert (body["area_code"], body["area_title"], body["research_code"], body["research_title"]) == (
        f"RESEARCH_AREA@{branch['area']}",
        "Область",
        f"RESEARCH@{branch['research']}",
        "Исследование",
    )


async def test_the_lists_of_sources_go_by_level_and_refuse_an_unknown_state(client):
    branch = await tree()
    await source_document_crud.source_document_review(branch["document"], status=DOC_FILTERED, relevance=2)

    by_area = (await client.get(f"{BASE}/areas/{branch['area']}/documents", params={"status": "filtered"})).json()
    by_research = (await client.get(f"{BASE}/researches/{branch['research']}/documents", params={"status": "kept"})).json()

    assert [(row["code"], row["page_code"], row["status"]) for row in by_area] == [
        (f"RESEARCH_SOURCE@{branch['document']}", f"WEB_PAGE@{branch['page']}", "filtered")
    ]
    assert by_research == []
    for status in ("pendng", ""):
        refused = await client.get(f"{BASE}/areas/{branch['area']}/documents", params={"status": status})
        assert _error(refused) == (400, "research.source.status_unknown")
    assert (await client.get(f"{BASE}/areas/{MISSING}/queries")).json() == []


async def test_a_source_names_why_its_page_did_not_come_in_every_form(client):
    """``error`` is the code web_search gave the page's last fetch attempt — the same one a line
    of the refetch plan carries; a page whose last attempt did not fail has none."""
    broken = await _broken_tree("https://example.test/blocked")
    whole = await tree("Целое", url="https://example.test/whole")
    rows_of = {
        "area": (await client.get(f"{BASE}/areas/{broken['area']}/documents")).json(),
        "research": (await client.get(f"{BASE}/researches/{broken['research']}/documents")).json(),
        "search": (await client.get(f"{BASE}/source-queries/{broken['query']}")).json()["documents"],
    }

    for level, rows in rows_of.items():
        assert [(row["status"], row["error"]) for row in rows] == [("error", EMPTY)], level
    assert (await client.get(f"{BASE}/source-documents/{broken['document']}")).json()["error"] == EMPTY
    assert (await client.get(f"{BASE}/source-documents/{whole['document']}")).json()["error"] is None
    assert [row["error"] for row in (await client.get(f"{BASE}/areas/{whole['area']}/documents")).json()] == [None]


# ── fetching the material again ───────────────────────────────────────────────


async def test_a_refetch_answers_with_the_error_of_the_new_attempt(client, engines):
    came = await _broken_tree("https://example.test/came")
    failed = await _broken_tree("https://example.test/failed-again")
    engines(fetcher=FetchStub(pages={"https://example.test/came": FetchOutcome(content="# материал")}))

    revived = await client.post(f"{BASE}/source-documents/{came['document']}/refetch")
    again = await client.post(f"{BASE}/researches/{failed['research']}/documents/refetch")

    assert (revived.json()["status"], revived.json()["error"]) == ("pending", None)
    assert [(row["status"], row["error"]) for row in again.json()] == [("error", EMPTY)]


async def test_a_level_refetch_revives_a_broken_source(client, engines):
    branch = await _broken_tree("https://example.test/broken")
    engines(fetcher=FetchStub(pages={"https://example.test/broken": FetchOutcome(content="# материал")}))

    r = await client.post(f"{BASE}/researches/{branch['research']}/documents/refetch")

    assert [row["status"] for row in r.json()] == ["pending"]
    assert (await client.get(f"{BASE}/source-documents/{branch['document']}")).json()["body"] == "# материал"


async def test_a_level_refetch_reports_a_source_that_failed_again_and_leaves_the_reviewed(client, engines):
    broken = await _broken_tree("https://example.test/dead")
    reviewed = await tree("Разобранное", url="https://example.test/reviewed")
    await source_document_crud.source_document_review(reviewed["document"], status=DOC_KEPT, relevance=7)
    engines(fetcher=FetchStub())

    again = await client.post(f"{BASE}/areas/{broken['area']}/documents/refetch")
    untouched = await client.post(f"{BASE}/researches/{reviewed['research']}/documents/refetch")

    assert [row["status"] for row in again.json()] == ["error"]
    assert untouched.json() == []
    assert (await source_document_crud.source_document_get(reviewed["document"]))[0].status == DOC_KEPT


async def test_a_single_refetch_drops_the_verdict_and_keeps_the_review(client, engines):
    branch = await tree("Разобранное", url="https://example.test/again")
    await source_document_crud.source_document_review(branch["document"], status=DOC_FILTERED, relevance=3, note="слабо")
    engines(fetcher=FetchStub(pages={"https://example.test/again": FetchOutcome(content="# новое")}))

    r = await client.post(f"{BASE}/source-documents/{branch['document']}/refetch")

    assert (r.status_code, r.json()["status"], r.json()["relevance"], r.json()["note"]) == (200, "pending", 3, "слабо")
    assert (await client.get(f"{BASE}/source-documents/{branch['document']}")).json()["body"] == "# новое"


async def test_a_single_refetch_of_a_broken_source_takes_the_text_web_search_has(client, engines):
    """The source is a snapshot of its search; web_search fetched the page by itself since.
    The text is taken as it is — no download, and no route needs to be ready."""
    branch = await _broken_tree("https://example.test/came-later")
    await page_done("https://example.test/came-later", "# пришло само")
    _, fetcher = engines(fetcher=FetchStub(ready=False))

    r = await client.post(f"{BASE}/source-documents/{branch['document']}/refetch")

    assert (r.status_code, r.json()["status"]) == (200, "pending")
    assert (await client.get(f"{BASE}/source-documents/{branch['document']}")).json()["body"] == "# пришло само"
    assert fetcher.batches == []


async def test_the_plan_and_a_level_refetch_take_a_pending_source_without_a_text_from_before(client, engines):
    """A ``pending`` over a page without a text comes from before a search checked for the text: it
    lacks its material all the same."""
    branch = await _broken_tree("https://example.test/old-pending")
    async with write_scope() as s:
        await s.execute(
            update(ResearchSourceDocument)
            .where(ResearchSourceDocument.code == branch["document"])
            .values(status="pending")
        )
    engines(fetcher=FetchStub(pages={"https://example.test/old-pending": FetchOutcome(content="# наконец")}))

    plan = (await client.get(f"{BASE}/researches/{branch['research']}/documents/unfetched")).json()
    r = await client.post(f"{BASE}/researches/{branch['research']}/documents/refetch")

    assert plan["sources_total"] == 1
    assert [row["status"] for row in r.json()] == ["pending"]
    assert (await client.get(f"{BASE}/source-documents/{branch['document']}")).json()["body"] == "# наконец"


async def _fetch_state(branch: dict) -> tuple:
    """What a refetch changes: the source's state and review, its page's state and attempts."""
    doc, page = await source_document_crud.source_document_get(branch["document"], include_deleted=True)
    return (
        doc.status,
        doc.relevance,
        doc.note,
        page.status,
        len(await page_fetch_crud.page_fetch_list_by_page(page.code)),
    )


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("source-documents/{document}/refetch", None),
        ("areas/{area}/documents/refetch", None),
        ("researches/{research}/documents/refetch", None),
        ("documents/refetch", {"codes": ["RESEARCH_SOURCE@{document}"]}),
    ],
    ids=["source", "area", "research", "piece"],
)
async def test_a_refetch_without_a_ready_route_is_400_before_the_network_and_changes_nothing(
    client, engines, path, payload
):
    branch = await _broken_tree("https://example.test/off")
    _, fetcher = engines(fetcher=FetchStub(ready=False))
    before = await _fetch_state(branch)
    if payload is not None:
        payload = {"codes": [code.format(**branch) for code in payload["codes"]]}

    r = await client.post(f"{BASE}/{path.format(**branch)}", json=payload)

    assert _error(r) == (400, "research.route.not_ready")
    assert fetcher.batches == []
    assert await _fetch_state(branch) == before


async def test_a_level_that_is_gone_has_nothing_to_fetch_and_asks_no_route(client, engines):
    """An empty answer, not a 404 — and no route is asked, so not even a switched-off one refuses."""
    _, fetcher = engines(fetcher=FetchStub(ready=False))

    for level in ("areas", "researches"):
        r = await client.post(f"{BASE}/{level}/{MISSING}/documents/refetch")
        assert (r.status_code, r.json()) == (200, []), level
    assert fetcher.batches == []


class _TrashingFetcher(FetchStub):
    """A fetch engine during whose wait the research goes to the trash — a refetch blocks, and the
    person or another agent keeps working meanwhile."""

    def __init__(self, research_code: str, **kwargs) -> None:
        super().__init__(**kwargs)
        self.research_code = research_code

    async def fetch_pages(self, urls, *, access=None, retry=0):
        await research_crud.research_delete(self.research_code)
        return await super().fetch_pages(urls, access=access, retry=retry)


async def test_a_source_trashed_while_it_is_fetched_is_404_and_keeps_its_verdict(client, engines):
    """The answer says the source is gone, so nothing of its review may have been dropped on the
    way: a refetch does not reach into the trash, whenever the trash took the row."""
    branch = await tree("Разобранное", url="https://example.test/slow")
    await source_document_crud.source_document_review(branch["document"], status=DOC_KEPT, relevance=9, note="ключевой")
    engines(fetcher=_TrashingFetcher(branch["research"], pages={"https://example.test/slow": FetchOutcome(content="# new")}))

    r = await client.post(f"{BASE}/source-documents/{branch['document']}/refetch")

    assert _error(r) == (404, "research.source.not_found")
    doc, _ = await source_document_crud.source_document_get(branch["document"], include_deleted=True)
    assert doc.deleted_at is not None
    assert (doc.status, doc.relevance, doc.note) == (DOC_KEPT, 9, "ключевой")


async def test_the_plan_folds_the_sources_of_a_page_and_names_the_reason(client, engines):
    engines()
    branch = await _broken_tree("https://example.test/shared")
    second = await source_query_crud.source_query_create(area_code=branch["area"], search_code="S000000008", query="тот же url")
    await source_document_crud.source_document_create(query_code=second.code, page_code=branch["page"], status=DOC_ERROR)

    plan = (await client.get(f"{BASE}/researches/{branch['research']}/documents/unfetched")).json()
    by_area = (await client.get(f"{BASE}/areas/{branch['area']}/documents/unfetched")).json()

    assert plan["sources_total"] == 2
    assert [(page["url"], page["sources"], page["error"]) for page in plan["pages"]] == [
        ("https://example.test/shared", 2, EMPTY)
    ]
    assert 1 <= plan["chunk_size"] <= REFETCH_CHUNK_MAX
    assert by_area["pages"][0]["code"].startswith("RESEARCH_SOURCE@")


async def test_the_plan_leaves_out_the_sources_with_material(client, engines):
    engines()
    branch = await tree()

    plan = (await client.get(f"{BASE}/researches/{branch['research']}/documents/unfetched")).json()

    assert (plan["pages"], plan["sources_total"]) == ([], 0)


async def test_a_piece_revives_its_sources_their_twins_and_skips_a_code_that_is_gone(client, engines):
    branch = await _broken_tree("https://example.test/twins")
    second = await source_query_crud.source_query_create(area_code=branch["area"], search_code="S000000009", query="q2")
    twin = await source_document_crud.source_document_create(query_code=second.code, page_code=branch["page"], status=DOC_ERROR)
    engines(fetcher=FetchStub(pages={"https://example.test/twins": FetchOutcome(content="# материал")}))

    r = await client.post(
        f"{BASE}/documents/refetch", json={"codes": [f"RESEARCH_SOURCE@{branch['document']}", f"RESEARCH_SOURCE@{MISSING}"]}
    )

    assert [(row["code"], row["status"]) for row in r.json()] == [(f"RESEARCH_SOURCE@{branch['document']}", "pending")]
    assert (await source_document_crud.source_document_get(twin.code))[0].status == "pending"


async def test_a_refetch_under_the_trash_is_409_and_keeps_the_verdict(client, engines):
    """A refetch drops the verdict of the source asked for — under the trash it would drop it with
    nobody to see, so it is refused like any edit, naming the highest deleted row."""
    branch = await tree("Разобранное", url="https://example.test/trash")
    await source_document_crud.source_document_review(branch["document"], status=DOC_KEPT, relevance=9)
    _, fetcher = engines(fetcher=FetchStub(pages={"https://example.test/trash": FetchOutcome(content="# new")}))
    await client.delete(f"{BASE}/researches/{branch['research']}")

    single = await client.post(f"{BASE}/source-documents/{branch['document']}/refetch")
    by_research = await client.post(f"{BASE}/researches/{branch['research']}/documents/refetch")
    by_area = await client.post(f"{BASE}/areas/{branch['area']}/documents/refetch")
    piece = await client.post(f"{BASE}/documents/refetch", json={"codes": [f"RESEARCH_SOURCE@{branch['document']}"]})

    for refused in (single, by_research, by_area):
        assert _error(refused) == (409, "research.research.deleted")
        assert refused.json()["params"] == {"code": f"RESEARCH@{branch['research']}"}
    assert (piece.status_code, piece.json()) == (200, [])
    assert fetcher.batches == []
    doc, _ = await source_document_crud.source_document_get(branch["document"], include_deleted=True)
    assert (doc.status, doc.relevance) == (DOC_KEPT, 9)


async def test_a_refetch_names_the_trashed_area_or_search_under_a_live_research(client, engines):
    engines()
    by_area = await tree("По области", url="https://example.test/area-trash")
    by_query = await tree("По поиску", url="https://example.test/query-trash")
    await client.delete(f"{BASE}/areas/{by_area['area']}")
    await client.delete(f"{BASE}/source-queries/{by_query['query']}")

    area_refetch = await client.post(f"{BASE}/areas/{by_area['area']}/documents/refetch")
    area_source = await client.post(f"{BASE}/source-documents/{by_area['document']}/refetch")
    query_source = await client.post(f"{BASE}/source-documents/{by_query['document']}/refetch")

    assert _error(area_refetch) == _error(area_source) == (409, "research.area.deleted")
    assert _error(query_source) == (409, "research.query.deleted")


async def test_a_trashed_neighbour_on_a_page_that_came_is_lifted_out_of_error(client, engines):
    """The state of the material is not a review: a restore must not bring back a stale ``error``."""
    live = await _broken_tree("https://example.test/shared-page")
    trashed = await _broken_tree("https://example.test/other-page")
    await source_document_crud.source_document_create(
        query_code=trashed["query"], page_code=live["page"], status=DOC_ERROR
    )
    await client.delete(f"{BASE}/researches/{trashed['research']}")
    engines(fetcher=FetchStub(pages={"https://example.test/shared-page": FetchOutcome(content="# came")}))

    await client.post(f"{BASE}/researches/{live['research']}/documents/refetch")
    await client.post(f"{BASE}/researches/{trashed['research']}/restore")

    rows = (await client.get(f"{BASE}/researches/{trashed['research']}/documents")).json()
    by_page = {row["page_code"]: row["status"] for row in rows}
    assert by_page == {f"WEB_PAGE@{live['page']}": "pending", f"WEB_PAGE@{trashed['page']}": "error"}


async def test_a_group_position_stays_inside_the_integer_column(client):
    """PostgreSQL's ``INTEGER`` is 32 bits: a wider position is 422 on both providers, not a 500 on one."""
    edge = await client.post(f"{BASE}/groups", json={"title": "G", "sort": 2**31 - 1})
    over = await client.post(f"{BASE}/groups", json={"title": "G", "sort": 2**31})
    under = await client.put(f"{BASE}/groups/{edge.json()['code']}", json={"title": "G", "sort": -(2**31) - 1})

    assert (edge.status_code, edge.json()["sort"]) == (201, 2**31 - 1)
    assert (over.status_code, under.status_code) == (422, 422)


async def test_a_piece_has_its_bounds(client):
    assert (await client.post(f"{BASE}/documents/refetch", json={"codes": []})).status_code == 422
    over = await client.post(f"{BASE}/documents/refetch", json={"codes": [f"RESEARCH_SOURCE@{MISSING}"] * (REFETCH_CHUNK_MAX + 1)})
    assert over.status_code == 422
    foreign = await client.post(f"{BASE}/documents/refetch", json={"codes": [f"WEB_PAGE@{MISSING}"]})
    assert foreign.status_code == 400
