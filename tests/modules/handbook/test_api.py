"""The person's HTTP API over handbooks, pages and mounts: each route's success and its own
refusal, and the data read back after a refusal.

The rules themselves are the service's and are tested there; here is what the route adds — the
status, the code the interface translates, and that a refused call wrote nothing.
"""

from __future__ import annotations

import pytest

from src.modules.workspace.crud.workspace import workspace_delete

pytestmark = pytest.mark.db

API = "/internal/handbook"


async def _handbook(client, segment="python", **extra):
    response = await client.post(f"{API}/handbooks", json={"segment": segment, "title": segment, **extra})
    assert response.status_code == 201, response.text
    return response.json()


async def _page(client, parent, segment, **extra):
    response = await client.post(
        f"{API}/pages", json={"parent_code": parent, "segment": segment, "title": segment, **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_the_routes_are_mounted_in_the_assembled_internal_zone():
    from fastapi.routing import iter_route_contexts

    from src.apps.app.modules import build_modules
    from src.core.router.internal import build_internal_zone

    paths = {route.path for route in iter_route_contexts(build_internal_zone(build_modules()).routes)}

    assert {
        "/handbook/handbooks",
        "/handbook/handbooks/{code}/tree",
        "/handbook/pages/{code}/move",
        "/handbook/workspaces/{workspace}/mounts",
    } <= paths


# ── handbooks ─────────────────────────────────────────────────────────────────


async def test_a_handbook_is_created_read_and_listed_with_its_prefix(client):
    created = await _handbook(client, body="Правила")

    assert created["code"].startswith("HANDBOOK@")
    got = (await client.get(f"{API}/handbooks/{created['code'].lower()}")).json()
    assert (got["segment"], got["body"]) == ("python", "Правила")
    listed = (await client.get(f"{API}/handbooks")).json()
    assert [c["segment"] for c in listed] == ["python"]
    assert "body" not in listed[0]


async def test_a_taken_segment_is_409_and_writes_nothing(client):
    await _handbook(client)

    response = await client.post(f"{API}/handbooks", json={"segment": "python", "title": "Ещё"})
    assert response.status_code == 409
    assert "taken by the handbook" in response.json()["error"]
    assert len((await client.get(f"{API}/handbooks")).json()) == 1


async def test_an_unknown_field_is_refused(client):
    response = await client.post(f"{API}/handbooks", json={"segment": "a", "title": "A", "name": "x"})

    assert response.status_code == 422
    assert (await client.get(f"{API}/handbooks")).json() == []


async def test_a_foreign_code_is_400_and_a_missing_one_404(client):
    foreign = await client.get(f"{API}/handbooks/TASK@0000000000")
    missing = await client.get(f"{API}/handbooks/HANDBOOK@0000000000")

    assert foreign.status_code == 400
    assert (missing.status_code, missing.json()["code"]) == (404, "handbook.handbook.not_found")


async def test_a_handbook_is_updated_whole(client):
    code = (await _handbook(client))["code"]

    response = await client.put(
        f"{API}/handbooks/{code}", json={"segment": "py", "title": "Python", "body": "Новые"}
    )
    assert response.status_code == 200
    assert (response.json()["segment"], response.json()["description"]) == ("py", "")


async def test_the_look_is_kept_by_a_save_that_does_not_carry_it(client):
    created = await client.post(
        f"{API}/handbooks", json={"segment": "python", "title": "Python", "color": "teal", "icon": "brand-python"}
    )
    code = created.json()["code"]
    assert (created.json()["color"], created.json()["icon"]) == ("teal", "brand-python")

    text_only = await client.put(f"{API}/handbooks/{code}", json={"segment": "python", "title": "Python", "body": "Правила"})
    assert (text_only.json()["color"], text_only.json()["icon"]) == ("teal", "brand-python")

    cleared = await client.put(
        f"{API}/handbooks/{code}", json={"segment": "python", "title": "Python", "color": "", "icon": ""}
    )
    assert (cleared.json()["color"], cleared.json()["icon"]) == ("", "")


async def test_a_deleted_handbook_takes_no_edits_and_comes_back(client):
    code = (await _handbook(client))["code"]

    assert (await client.delete(f"{API}/handbooks/{code}")).status_code == 204
    put = await client.put(f"{API}/handbooks/{code}", json={"segment": "python", "title": "X"})
    assert (put.status_code, put.json()["code"]) == (409, "handbook.handbook.deleted")
    assert (await client.get(f"{API}/handbooks/{code}")).json()["title"] == "python"

    restored = await client.post(f"{API}/handbooks/{code}/restore")
    assert (restored.status_code, restored.json()["deleted_at"]) == (200, None)
    again = await client.post(f"{API}/handbooks/{code}/restore")
    assert (again.status_code, again.json()["code"]) == (409, "handbook.handbook.not_deleted")


async def test_a_restore_refused_by_a_taken_segment_is_409(client):
    old = (await _handbook(client))["code"]
    await client.delete(f"{API}/handbooks/{old}")
    await _handbook(client)

    response = await client.post(f"{API}/handbooks/{old}/restore")
    assert response.status_code == 409
    assert (await client.get(f"{API}/handbooks/{old}")).json()["deleted_at"] is not None


async def test_the_tree_of_a_handbook(client):
    handbook = (await _handbook(client))["code"]
    test = (await _page(client, handbook, "test"))["code"]
    await _page(client, test, "fixtures")

    tree = (await client.get(f"{API}/handbooks/{handbook}/tree")).json()
    assert tree["path"] == "python"
    assert [c["path"] for c in tree["children"]] == ["python/test"]
    assert [c["path"] for c in tree["children"][0]["children"]] == ["python/test/fixtures"]
    assert (await client.get(f"{API}/handbooks/HANDBOOK@0000000000/tree")).status_code == 404


# ── pages ─────────────────────────────────────────────────────────────────────


async def test_a_page_carries_its_place(client):
    handbook = (await _handbook(client))["code"]
    test = await _page(client, handbook, "test")
    fixtures = await _page(client, test["code"], "fixtures", body="Текст")

    assert (test["parent_code"], test["path"]) == (None, "python/test")
    got = (await client.get(f"{API}/pages/{fixtures['code']}")).json()
    assert (got["handbook_code"], got["parent_code"]) == (handbook, test["code"])
    assert (got["path"], got["body"]) == ("python/test/fixtures", "Текст")


async def test_a_rule_refusal_is_409_with_the_service_text(client):
    handbook = (await _handbook(client))["code"]
    await _page(client, handbook, "test")

    response = await client.post(
        f"{API}/pages", json={"parent_code": handbook, "segment": "test", "title": "Ещё"}
    )
    assert response.status_code == 409
    assert "taken under the handbook 'python'" in response.json()["error"]
    assert len((await client.get(f"{API}/handbooks/{handbook}/tree")).json()["children"]) == 1


async def test_a_page_is_updated_whole_and_a_deleted_one_refuses(client):
    handbook = (await _handbook(client))["code"]
    code = (await _page(client, handbook, "test"))["code"]

    put = await client.put(f"{API}/pages/{code}", json={"segment": "tests", "title": "Тесты"})
    assert (put.status_code, put.json()["path"]) == (200, "python/tests")

    await client.delete(f"{API}/pages/{code}")
    refused = await client.put(f"{API}/pages/{code}", json={"segment": "x", "title": "X"})
    assert (refused.status_code, refused.json()["code"]) == (409, "handbook.page.deleted")
    got = (await client.get(f"{API}/pages/{code}")).json()
    assert (got["segment"], got["path"]) == ("tests", "")


async def test_move_and_place(client):
    handbook = (await _handbook(client))["code"]
    test = (await _page(client, handbook, "test"))["code"]
    lint = (await _page(client, handbook, "lint"))["code"]
    fixtures = (await _page(client, test, "fixtures"))["code"]

    moved = await client.post(f"{API}/pages/{fixtures}/move", json={"parent_code": lint})
    assert (moved.status_code, moved.json()["path"]) == (200, "python/lint/fixtures")

    await client.post(f"{API}/pages/{lint}/move", json={"after_code": None})
    tree = (await client.get(f"{API}/handbooks/{handbook}/tree")).json()
    assert [c["segment"] for c in tree["children"]] == ["lint", "test"]

    loop = await client.post(f"{API}/pages/{lint}/move", json={"parent_code": fixtures})
    assert loop.status_code == 409
    assert (await client.get(f"{API}/pages/{lint}")).json()["parent_code"] is None


async def test_a_move_without_after_keeps_the_place(client):
    handbook = (await _handbook(client))["code"]
    await _page(client, handbook, "test")
    lint = (await _page(client, handbook, "lint"))["code"]
    await client.post(f"{API}/pages/{lint}/move", json={"after_code": None})

    await client.post(f"{API}/pages/{lint}/move", json={})
    tree = (await client.get(f"{API}/handbooks/{handbook}/tree")).json()
    assert [c["segment"] for c in tree["children"]] == ["lint", "test"]


async def test_a_page_with_children_is_409_naming_them_and_goes_with_its_branch(client):
    handbook = (await _handbook(client))["code"]
    test = (await _page(client, handbook, "test"))["code"]
    await _page(client, test, "fixtures")

    refused = await client.delete(f"{API}/pages/{test}")
    body = refused.json()
    assert (refused.status_code, body["code"]) == (409, "handbook.page.has_children")
    assert body["params"] == {"count": 1, "children": "fixtures"}
    assert (await client.get(f"{API}/pages/{test}")).json()["deleted_at"] is None

    assert (await client.delete(f"{API}/pages/{test}?branch=true")).status_code == 204
    assert (await client.get(f"{API}/handbooks/{handbook}/tree")).json()["children"] == []

    restored = await client.post(f"{API}/pages/{test}/restore")
    assert (restored.status_code, restored.json()["path"]) == (200, "python/test")
    again = await client.post(f"{API}/pages/{test}/restore")
    assert (again.status_code, again.json()["code"]) == (409, "handbook.page.not_deleted")


async def test_a_missing_page_is_404(client):
    for response in (
        await client.get(f"{API}/pages/HANDBOOK@0000000000"),
        await client.delete(f"{API}/pages/HANDBOOK@0000000000"),
    ):
        assert (response.status_code, response.json()["code"]) == (404, "handbook.page.not_found")


# ── mounts ────────────────────────────────────────────────────────────────────


async def test_mounting_and_the_canvas(client, workspace):
    python = (await _handbook(client))["code"]
    vue = (await _handbook(client, "vue"))["code"]
    ws = f"WORKSPACE@{workspace.code}"

    first = await client.post(f"{API}/workspaces/{ws}/mounts", json={"handbook_code": python})
    assert first.status_code == 201
    assert (first.json()["handbook"]["segment"], first.json()["agent_can_edit"]) == ("python", True)
    await client.post(
        f"{API}/workspaces/{ws}/mounts", json={"handbook_code": vue, "agent_can_edit": False}
    )

    canvas = (await client.get(f"{API}/workspaces/{ws}/mounts")).json()
    assert [(m["handbook"]["segment"], m["agent_can_edit"]) for m in canvas] == [
        ("python", True),
        ("vue", False),
    ]


async def test_mounting_twice_is_409(client, workspace):
    python = (await _handbook(client))["code"]
    ws = f"WORKSPACE@{workspace.code}"
    await client.post(f"{API}/workspaces/{ws}/mounts", json={"handbook_code": python})

    response = await client.post(f"{API}/workspaces/{ws}/mounts", json={"handbook_code": python})
    assert response.status_code == 409
    assert len((await client.get(f"{API}/workspaces/{ws}/mounts")).json()) == 1


async def test_a_missing_workspace_or_handbook_is_404(client, workspace):
    python = (await _handbook(client))["code"]
    await workspace_delete(workspace.code)
    ws = f"WORKSPACE@{workspace.code}"

    gone = await client.post(f"{API}/workspaces/{ws}/mounts", json={"handbook_code": python})
    assert (gone.status_code, gone.json()["code"]) == (404, "workspace.workspace.not_found")
    listing = await client.get(f"{API}/workspaces/{ws}/mounts")
    assert listing.status_code == 404


async def test_the_agent_right_reorder_and_unmount(client, workspace):
    python = (await _handbook(client))["code"]
    vue = (await _handbook(client, "vue"))["code"]
    ws = f"WORKSPACE@{workspace.code}"
    for code in (python, vue):
        await client.post(f"{API}/workspaces/{ws}/mounts", json={"handbook_code": code})

    patched = await client.patch(
        f"{API}/workspaces/{ws}/mounts/{python}", json={"agent_can_edit": False}
    )
    assert (patched.status_code, patched.json()["agent_can_edit"]) == (200, False)

    order = await client.post(f"{API}/workspaces/{ws}/handbooks/{vue}/reorder", json={"after_code": None})
    assert [m["handbook"]["segment"] for m in order.json()] == ["vue", "python"]

    assert (await client.delete(f"{API}/workspaces/{ws}/mounts/{vue}")).status_code == 204
    # Switched off, still in its place — and listed as off, its right reading false.
    listed = (await client.get(f"{API}/workspaces/{ws}/handbooks")).json()
    assert [(m["handbook"]["segment"], m["mounted"], m["agent_can_edit"]) for m in listed] == [
        ("vue", False, False),
        ("python", True, False),
    ]
    missing = await client.delete(f"{API}/workspaces/{ws}/mounts/{vue}")
    assert (missing.status_code, missing.json()["code"]) == (404, "handbook.mount.not_found")
    unmounted = await client.patch(
        f"{API}/workspaces/{ws}/mounts/{vue}", json={"agent_can_edit": True}
    )
    assert unmounted.status_code == 404
