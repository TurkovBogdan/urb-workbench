"""The HTTP side: the overview starts nothing, a run answers its copy and plan, pieces walk it, the
refusals come with their codes, a page of another site is refused."""

from __future__ import annotations

import pytest

from src.modules.content_repair.constants import PIECE_ROWS_MAX
from src.modules.content_repair.kinds import KINDS

from tests.modules.content_repair.conftest import BASE
from tests.modules.content_repair.rows import set_texts, texts_of

pytestmark = pytest.mark.db

FOREIGN = {"Origin": "https://elsewhere.example"}


async def _walk(client, run: dict) -> list[dict]:
    pieces = []
    for kind in run["kinds"]:
        while True:
            answer = await client.post(
                f"{BASE}/runs/{run['code']}/pieces",
                json={"kind": kind["kind"], "limit": kind["piece_rows"]},
            )
            assert answer.status_code == 200, answer.text
            pieces.append(answer.json())
            if answer.json()["done"]:
                break
    return pieces


async def test_the_overview_counts_every_kind_and_starts_nothing(client, world, copies):
    await set_texts("tasks.task", (world.task,), context=f"NOTE@{world.note}")

    answer = await client.get(f"{BASE}/overview")

    assert answer.status_code == 200
    assert answer.json() == {
        "content_version": 1,
        "kinds": [{"kind": kind.key, "total": 1} for kind in KINDS],
    }
    assert copies.taken == []
    assert (await texts_of("tasks.task", (world.task,)))["context"] == f"NOTE@{world.note}"


async def test_a_run_answers_its_copy_and_its_plan(client, world, copies):
    answer = await client.post(f"{BASE}/runs")

    assert answer.status_code == 200
    body = answer.json()
    assert body["backup"] == str(copies.taken[0])
    assert [kind["kind"] for kind in body["kinds"]] == [kind.key for kind in KINDS]
    assert {kind["kind"]: (kind["total"], kind["piece_rows"]) for kind in body["kinds"]} == {
        kind.key: (1, kind.piece_rows) for kind in KINDS
    }


async def test_a_refused_copy_is_a_conflict_with_its_reason(client, world, copies):
    copies.refusal = "the disk is full"

    answer = await client.post(f"{BASE}/runs")

    assert answer.status_code == 409
    assert answer.json()["code"] == "content_repair.backup.refused"
    assert answer.json()["params"] == {"reason": "the disk is full"}


async def test_the_pieces_walk_the_run_to_its_end(client, world, copies):
    await set_texts("tasks.task", (world.task,), context=f"NOTE@{world.note}")
    run = (await client.post(f"{BASE}/runs")).json()

    pieces = await _walk(client, run)

    task_pieces = [piece for piece in pieces if piece["kind"] == "tasks.task"]
    assert task_pieces[0] == {
        "kind": "tasks.task",
        "processed": 1,
        "fixed": 1,
        "skipped": [],
        "done": True,
        "finished": False,
    }
    assert pieces[-1]["finished"] is True
    assert (await client.get(f"{BASE}/overview")).json()["content_version"] == 2


async def test_a_skipped_text_is_named_in_the_piece(client, world, copies):
    title = ("x" * 110) + f" NOTE@{world.note}"
    await set_texts("tasks.task", (world.task,), title=title)
    run = (await client.post(f"{BASE}/runs")).json()

    answer = await client.post(
        f"{BASE}/runs/{run['code']}/pieces", json={"kind": "tasks.task", "limit": 10}
    )

    assert answer.json()["skipped"] == [
        {
            "kind": "tasks.task",
            "codes": [f"TASK@{world.task}"],
            "field": "title",
            "references": 1,
            "length": len(title) + 5,
            "limit": 128,
        }
    ]


async def test_a_gone_run_is_not_found(client, world, copies):
    first = (await client.post(f"{BASE}/runs")).json()
    await client.post(f"{BASE}/runs")

    answer = await client.post(
        f"{BASE}/runs/{first['code']}/pieces", json={"kind": "tasks.task", "limit": 10}
    )

    assert answer.status_code == 404
    assert answer.json()["code"] == "content_repair.run.not_found"


async def test_an_unknown_kind_is_refused(client, world, copies):
    run = (await client.post(f"{BASE}/runs")).json()

    answer = await client.post(
        f"{BASE}/runs/{run['code']}/pieces", json={"kind": "tasks.unknown", "limit": 10}
    )

    assert answer.status_code == 400
    assert answer.json()["code"] == "content_repair.kind.not_found"


@pytest.mark.parametrize("limit", [0, PIECE_ROWS_MAX + 1])
async def test_a_piece_out_of_bounds_is_refused(client, world, copies, limit):
    run = (await client.post(f"{BASE}/runs")).json()

    answer = await client.post(
        f"{BASE}/runs/{run['code']}/pieces", json={"kind": "tasks.task", "limit": limit}
    )

    assert answer.status_code == 422


async def test_a_page_of_another_site_starts_no_run(client, world, copies):
    answer = await client.post(f"{BASE}/runs", headers=FOREIGN)

    assert answer.status_code == 403
    assert answer.json()["code"] == "origin_refused"
    assert copies.taken == []


async def test_a_page_of_another_site_sends_no_piece(client, world, copies):
    await set_texts("tasks.task", (world.task,), context=f"NOTE@{world.note}")
    run = (await client.post(f"{BASE}/runs")).json()

    answer = await client.post(
        f"{BASE}/runs/{run['code']}/pieces",
        json={"kind": "tasks.task", "limit": 10},
        headers=FOREIGN,
    )

    assert answer.status_code == 403
    assert (await texts_of("tasks.task", (world.task,)))["context"] == f"NOTE@{world.note}"
