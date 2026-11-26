"""The system prompt of a chat: chosen at creation, changed and cleared mid-conversation, deleted.

A chat keeps the prompt's code in ``meta.system_prompt``, while a turn reads the text from the
library anew every time and sends it to xAI as ``instructions``. A deleted prompt is a refusal by
its code before the turn: the message does not go into the journal, and the chat does not answer
silently without its role. Every call records which prompt it ran under: the code, ``''`` — no
prompt, ``None`` — a turn with its own ``system``.
"""

from __future__ import annotations

import httpx
import pytest

from src.modules.llm_providers.crud.llm_model import model_upsert_many
from src.modules.llm_providers.errors import SYSTEM_PROMPT_MISSING
from tests.modules.llm_providers.conftest import xai_payload

pytestmark = pytest.mark.db

_BASE = "/llm-providers"


@pytest.fixture
async def library(client) -> dict[str, dict]:
    await model_upsert_many([{"provider": "xai", "model": "grok-4.3"}])
    group = (await client.post(f"{_BASE}/system-prompt-groups", json={"title": "Roles"})).json()
    for code, text in (("pirate", "Answer like a pirate."), ("poet", "Answer in verse.")):
        created = await client.post(
            f"{_BASE}/system-prompts",
            json={"group_id": group["id"], "code": code, "title": code.title(), "text": text},
        )
        assert created.status_code == 201, created.text
    return {p["code"]: p for p in (await client.get(f"{_BASE}/system-prompts")).json()}


async def _chat(client, **body) -> dict:
    response = await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3", **body})
    assert response.status_code == 201, response.text
    return response.json()


async def _turn(client, chat_id: int, text: str, **extra):
    return await client.post(f"{_BASE}/sessions/{chat_id}/turns", data={"text": text, **extra})


async def test_a_prompt_chosen_at_creation_is_kept_and_sent_as_instructions(
    client, library, xai_access, xai_answers
):
    sent = xai_answers(xai_payload("text"))
    chat = await _chat(client, system_prompt="pirate")

    turn = await _turn(client, chat["id"], "hi")

    assert turn.status_code == 200, turn.text
    assert chat["meta"]["system_prompt"] == "pirate"
    assert sent[0]["instructions"] == "Answer like a pirate."


async def test_a_chat_without_a_prompt_keeps_no_key_and_sends_no_instructions(
    client, library, xai_access, xai_answers
):
    sent = xai_answers(xai_payload("text"))
    chat = await _chat(client)

    await _turn(client, chat["id"], "hi")

    assert "system_prompt" not in chat["meta"]
    assert sent[0].get("instructions") is None


async def test_an_unknown_prompt_is_refused_at_creation_and_at_a_change(client, library):
    created = await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3", "system_prompt": "nope"})
    chat = await _chat(client, system_prompt="pirate")
    changed = await client.patch(f"{_BASE}/sessions/{chat['id']}", json={"system_prompt": "nope"})
    kept = (await client.get(f"{_BASE}/sessions/{chat['id']}")).json()["session"]["meta"]

    for response in (created, changed):
        assert (response.status_code, response.json()["code"], response.json()["params"]) == (
            409,
            SYSTEM_PROMPT_MISSING,
            {"code": "nope"},
        )
    assert kept["system_prompt"] == "pirate"
    assert [s["id"] for s in (await client.get(f"{_BASE}/sessions")).json()["items"]] == [chat["id"]]


async def test_a_prompt_code_longer_than_a_code_is_422(client, library):
    response = await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3", "system_prompt": "x" * 65})

    assert response.status_code == 422


async def test_changing_and_clearing_the_prompt_mid_chat_applies_to_the_next_turn(
    client, library, xai_access, xai_answers
):
    sent = xai_answers(xai_payload("text"), xai_payload("text"), xai_payload("text"))
    chat = await _chat(client, system_prompt="pirate")
    await _turn(client, chat["id"], "one")

    changed = await client.patch(f"{_BASE}/sessions/{chat['id']}", json={"system_prompt": "poet"})
    await _turn(client, chat["id"], "two")
    cleared = await client.patch(f"{_BASE}/sessions/{chat['id']}", json={"system_prompt": None})
    await _turn(client, chat["id"], "three")

    assert changed.json()["meta"]["system_prompt"] == "poet"
    assert cleared.json()["meta"]["system_prompt"] is None
    assert [body.get("instructions") for body in sent] == ["Answer like a pirate.", "Answer in verse.", None]
    # The whole history goes with every call: the new prompt sees the earlier exchange.
    assert len(sent[1]["input"]) == 3


async def test_an_empty_code_in_a_change_clears_the_prompt(client, library):
    chat = await _chat(client, system_prompt="pirate")

    changed = await client.patch(f"{_BASE}/sessions/{chat['id']}", json={"system_prompt": ""})

    assert changed.status_code == 200
    assert changed.json()["meta"]["system_prompt"] is None


async def test_an_edited_prompt_text_reaches_the_next_turn(client, library, xai_access, xai_answers):
    sent = xai_answers(xai_payload("text"), xai_payload("text"))
    chat = await _chat(client, system_prompt="pirate")
    await _turn(client, chat["id"], "one")

    await client.patch(f"{_BASE}/system-prompts/{library['pirate']['id']}", json={"text": "Arr, briefly."})
    await _turn(client, chat["id"], "two")

    assert [body["instructions"] for body in sent] == ["Answer like a pirate.", "Arr, briefly."]


async def test_a_renamed_prompt_keeps_the_chat_on_it(client, library, xai_access, xai_answers):
    sent = xai_answers(xai_payload("text"))
    chat = await _chat(client, system_prompt="pirate")

    await client.patch(f"{_BASE}/system-prompts/{library['pirate']['id']}", json={"code": "pirate.v2"})
    turn = await _turn(client, chat["id"], "hi")

    assert turn.status_code == 200, turn.text
    assert sent[0]["instructions"] == "Answer like a pirate."


async def test_a_deleted_prompt_refuses_the_turn_before_the_journal(client, library, xai_access, xai_answers):
    sent = xai_answers()
    chat = await _chat(client, system_prompt="pirate")
    await client.delete(f"{_BASE}/system-prompts/{library['pirate']['id']}")

    turn = await _turn(client, chat["id"], "hi")
    detail = (await client.get(f"{_BASE}/sessions/{chat['id']}")).json()

    assert (turn.status_code, turn.json()["code"], turn.json()["params"]) == (
        409,
        SYSTEM_PROMPT_MISSING,
        {"code": "pirate"},
    )
    assert (detail["blocks"], detail["completions"], sent) == ([], [], [])


async def test_a_turn_naming_its_own_system_replaces_the_chat_prompt(client, library, xai_access, xai_answers):
    sent = xai_answers(xai_payload("text"), xai_payload("text"))
    chat = await _chat(client, system_prompt="pirate")
    await client.delete(f"{_BASE}/system-prompts/{library['pirate']['id']}")

    turn = await _turn(client, chat["id"], "hi", system="Be terse.")

    assert turn.status_code == 200, turn.text
    assert sent[0]["instructions"] == "Be terse."


# ── the journal: which prompt every call ran under ──────────────────────


def _provider_refusal() -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://api.x.ai/v1/responses")
    return httpx.HTTPStatusError(
        "500", request=request, response=httpx.Response(500, text="boom", request=request)
    )


async def _recorded(client, chat_id: int) -> list[tuple[str, str | None]]:
    detail = (await client.get(f"{_BASE}/sessions/{chat_id}")).json()
    return [(row["status"], row["system_prompt"]) for row in detail["completions"]]


async def test_every_call_records_the_prompt_it_ran_under(client, library, xai_access, xai_answers):
    xai_answers(xai_payload("text"), xai_payload("text"), xai_payload("text"), _provider_refusal())
    chat = await _chat(client, system_prompt="pirate")

    await _turn(client, chat["id"], "with a prompt")
    await client.patch(f"{_BASE}/sessions/{chat['id']}", json={"system_prompt": None})
    await _turn(client, chat["id"], "without one")
    await _turn(client, chat["id"], "own system", system="Be terse.")
    await client.patch(f"{_BASE}/sessions/{chat['id']}", json={"system_prompt": "poet"})
    failed = await _turn(client, chat["id"], "refused")

    assert failed.status_code == 502
    assert await _recorded(client, chat["id"]) == [
        ("ok", "pirate"),
        ("ok", ""),
        ("ok", None),
        ("error", "poet"),
    ]


async def test_a_code_rename_carries_the_journal_records_over(client, library, xai_access, xai_answers):
    xai_answers(xai_payload("text"))
    chat = await _chat(client, system_prompt="pirate")
    await _turn(client, chat["id"], "hi")

    await client.patch(f"{_BASE}/system-prompts/{library['pirate']['id']}", json={"code": "pirate.v2"})

    assert await _recorded(client, chat["id"]) == [("ok", "pirate.v2")]
