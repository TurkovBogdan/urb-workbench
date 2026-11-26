"""HTTP API ``/llm-providers``: the registry, the sync, the journal and a dialogue turn.

Every refusal answers its code ``llm_providers.<entity>.<reason>`` with ``params``; a refusal of the
access record keeps the code of ``core_connectors``. The tests check the code, the params and the
state after the refusal — never the English text.
"""

from __future__ import annotations

from datetime import datetime

import httpx
import pytest
from sqlalchemy import func, select, update

from src.core.database import session_scope, write_scope
from src.core.router.origin import ORIGIN_REFUSED
from src.modules.core_connectors.errors import ACCESS_DISABLED, ACCESS_UNCONFIGURED
from src.modules.core_connectors import service as connectors
from src.modules.llm_providers.client import llm_client
from src.modules.llm_providers.constants import SESSION_STATUS_ACTIVE
from src.modules.llm_providers.crud.llm_model import model_upsert_many
from src.modules.llm_providers.errors import (
    MODEL_ENABLED_REQUIRED,
    MODEL_NOT_FOUND,
    MODEL_UNAVAILABLE,
    PROVIDER_HTTP_ERROR,
    PROVIDER_UNKNOWN,
    PROVIDER_UNREACHABLE,
    SESSION_DIRECTION_UNKNOWN,
    SESSION_MODEL_REQUIRED,
    SESSION_NOT_A_CHAT,
    SESSION_NOT_FOUND,
    SESSION_SERVERS_REQUIRED,
    SESSION_SORT_UNKNOWN,
    SESSION_TYPE_UNKNOWN,
    TURN_EMPTY,
    TURN_MODEL_NOT_CHOSEN,
    TURN_UNSUPPORTED,
)
from src.modules.llm_providers.models import (
    LlmProvidersBlock,
    LlmProvidersCompletion,
    LlmProvidersSession,
)
from src.modules.llm_providers.providers.base import UnsupportedRequest
from src.modules.llm_providers.providers.xai import XaiProvider, model_infos
from tests.modules.llm_providers.conftest import xai_payload

pytestmark = pytest.mark.db

_BASE = "/llm-providers"


@pytest.fixture
def catalogue(monkeypatch):
    async def list_models(self):
        payload = xai_payload("models")
        return model_infos(payload["models"], payload["language_models"])

    monkeypatch.setattr(XaiProvider, "list_models", list_models)


def _refusal(response: httpx.Response) -> tuple[int, str | None, dict | None]:
    body = response.json()
    return response.status_code, body.get("code"), body.get("params")


async def _rows(model) -> int:
    async with session_scope() as s:
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()


async def _foreign_session() -> int:
    """A session of a type this installation does not write, as a database brought over from
    another project would hold it."""
    async with write_scope() as s:
        row = LlmProvidersSession(type="prompt_pair", status=SESSION_STATUS_ACTIVE, meta={"model": "m"})
        s.add(row)
        await s.flush()
        return row.id


# ── the registry ────────────────────────────────────────────────────────


async def test_sync_then_list_filter_and_get(client, catalogue):
    synced = await client.post(f"{_BASE}/models/sync")

    assert synced.status_code == 200
    assert synced.json() == {
        "providers_synced": 1,
        "models_total": 13,
        "models_added": 13,
        "models_updated": 0,
        "errors": [],
    }
    enabled = await client.get(f"{_BASE}/models", params={"enabled": "true"})
    assert len(enabled.json()) == 8
    found = await client.get(f"{_BASE}/models", params={"query": "build"})
    assert [m["code"] for m in found.json()] == ["xai@grok-build-0.1"]
    one = await client.get(f"{_BASE}/models/xai@grok-4.3")
    assert one.json()["price_input"] == pytest.approx(1.25)
    assert " " in one.json()["created_at"]


async def test_model_code_with_dots_and_slashes_resolves(client):
    await model_upsert_many([{"provider": "xai", "model": "vendor/model-1.5"}])

    response = await client.get(f"{_BASE}/models/xai@vendor/model-1.5")

    assert response.status_code == 200
    assert response.json()["model"] == "vendor/model-1.5"


async def test_patch_writes_given_fields_including_explicit_null(client):
    await model_upsert_many([{"provider": "xai", "model": "a", "price_input": 1.0}])

    response = await client.patch(
        f"{_BASE}/models/xai@a", json={"price_input": None, "supports_function": True}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["price_input"] is None
    assert body["supports_function"] is True
    assert body["enabled"] is True


@pytest.mark.parametrize(
    "payload",
    [{"enabled": None}, {"price_input": -1}, {"provider": "other"}, {"context_window": 0}],
)
async def test_patch_refuses_bad_values(client, payload):
    await model_upsert_many([{"provider": "xai", "model": "a"}])

    response = await client.patch(f"{_BASE}/models/xai@a", json=payload)

    assert response.status_code == 422


async def test_enabled_null_is_refused_by_its_code_and_the_row_stays(client):
    await model_upsert_many([{"provider": "xai", "model": "a"}])

    response = await client.patch(f"{_BASE}/models/xai@a", json={"enabled": None})

    assert _refusal(response) == (422, MODEL_ENABLED_REQUIRED, None)
    assert (await client.get(f"{_BASE}/models/xai@a")).json()["enabled"] is True


async def test_missing_model_is_404_with_its_code(client):
    for response in (
        await client.get(f"{_BASE}/models/xai@nope"),
        await client.patch(f"{_BASE}/models/xai@nope", json={}),
        await client.delete(f"{_BASE}/models/xai@nope"),
    ):
        assert _refusal(response) == (404, MODEL_NOT_FOUND, {"code": "xai@nope"})


async def test_delete_removes_the_row(client):
    await model_upsert_many([{"provider": "xai", "model": "a"}])

    assert (await client.delete(f"{_BASE}/models/xai@a")).status_code == 204
    assert (await client.get(f"{_BASE}/models/xai@a")).status_code == 404


async def test_providers_report_access_readiness(client, xai_access):
    response = await client.get(f"{_BASE}/providers")

    assert response.json() == [{"name": "xai", "access_ready": True}]


async def test_providers_without_access_are_not_ready(client):
    response = await client.get(f"{_BASE}/providers")

    assert response.json() == [{"name": "xai", "access_ready": False}]


# ── a dialogue turn ─────────────────────────────────────────────────────


async def test_turn_writes_the_journal_and_the_session_shows_it(client, xai_access, xai_answers):
    xai_answers(xai_payload("text"))
    session = (await client.post(f"{_BASE}/sessions", json={"title": "hello"})).json()

    turn = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "grok-4.3"}
    )
    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()

    assert turn.status_code == 200
    assert turn.json()["text"] == "Hello, Bogdan."
    assert turn.json()["turn_index"] == 1
    assert [b["kind"] for b in detail["blocks"]] == ["text", "reasoning", "text"]
    assert detail["completions"][0]["id"] == turn.json()["completion_id"]
    assert detail["cost"]["total_cost"] == pytest.approx(0.0005581)
    listed = (await client.get(f"{_BASE}/sessions")).json()
    assert [s["id"] for s in listed["items"]] == [session["id"]]


async def test_turn_without_access_keeps_the_connectors_code_and_is_still_journaled(client, xai_answers):
    xai_answers()
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "grok-4.3"}
    )
    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()

    assert _refusal(response) == (409, ACCESS_UNCONFIGURED, None)
    assert detail["completions"][0]["error_type"] == "not_configured"


async def test_turn_on_a_switched_off_access_keeps_the_connectors_code(client, xai_access, xai_answers):
    sent = xai_answers()
    await connectors.update_access(xai_access.id, enabled=False)
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "grok-4.3"}
    )

    assert _refusal(response) == (409, ACCESS_DISABLED, None)
    assert sent == []


async def test_provider_refusal_is_502_with_its_status_and_body(client, xai_access, xai_answers):
    request = httpx.Request("POST", "https://api.x.ai/v1/responses")
    xai_answers(
        httpx.HTTPStatusError(
            "404",
            request=request,
            response=httpx.Response(404, text='{"code":"not-found"}', request=request),
        )
    )
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "nope"}
    )

    assert _refusal(response) == (502, PROVIDER_HTTP_ERROR, {"status": 404, "body": '{"code":"not-found"}'})


async def test_an_unreachable_provider_is_502_naming_the_transport_failure(client, xai_access, xai_answers):
    xai_answers(httpx.ConnectError("down"))
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "grok-4.3"}
    )

    assert _refusal(response) == (502, PROVIDER_UNREACHABLE, {"error": "ConnectError"})


async def test_a_request_the_provider_cannot_take_is_409_with_its_detail(
    client, xai_access, xai_answers, monkeypatch
):
    xai_answers()

    async def refuse(self, request):
        raise UnsupportedRequest("xAI: unknown extra fields: ['x']")

    monkeypatch.setattr(XaiProvider, "complete", refuse)
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "grok-4.3"}
    )

    assert _refusal(response) == (409, TURN_UNSUPPORTED, {"detail": "xAI: unknown extra fields: ['x']"})


async def test_turn_to_an_unknown_provider_or_session_is_refused_by_its_code(client):
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    unknown_provider = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns",
        data={"text": "hi", "model": "m", "provider": "anthropic"},
    )
    unknown_session = await client.post(
        f"{_BASE}/sessions/999/turns", data={"text": "hi", "model": "m"}
    )

    assert _refusal(unknown_provider) == (422, PROVIDER_UNKNOWN, {"provider": "anthropic"})
    assert _refusal(unknown_session) == (404, SESSION_NOT_FOUND, {"session_id": 999})
    assert await _rows(LlmProvidersBlock) == 0


async def test_an_empty_turn_is_refused_by_its_code_and_writes_nothing(client, xai_access):
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "  ", "model": "grok-4.3"}
    )

    assert _refusal(response) == (422, TURN_EMPTY, None)
    assert (await _rows(LlmProvidersBlock), await _rows(LlmProvidersCompletion)) == (0, 0)


async def test_deleting_a_session_takes_its_journal_along(client, xai_access, xai_answers):
    xai_answers(xai_payload("text"))
    session = (await client.post(f"{_BASE}/sessions", json={})).json()
    await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "grok-4.3"}
    )

    assert (await client.delete(f"{_BASE}/sessions/{session['id']}")).status_code == 204
    assert _refusal(await client.get(f"{_BASE}/sessions/{session['id']}")) == (
        404,
        SESSION_NOT_FOUND,
        {"session_id": session["id"]},
    )
    assert (await _rows(LlmProvidersBlock), await _rows(LlmProvidersCompletion)) == (0, 0)


async def test_deleting_an_unknown_session_is_404_with_its_code(client):
    assert _refusal(await client.delete(f"{_BASE}/sessions/77")) == (
        404,
        SESSION_NOT_FOUND,
        {"session_id": 77},
    )


async def test_chat_remembers_its_model_and_answers_turns_with_it(client, xai_access, xai_answers):
    await model_upsert_many([{"provider": "xai", "model": "grok-4.3"}])
    sent = xai_answers(xai_payload("text"))

    created = await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3"})
    turn = await client.post(
        f"{_BASE}/sessions/{created.json()['id']}/turns", data={"text": "hi"}
    )

    assert created.status_code == 201
    assert created.json()["meta"] == {
        "provider": "xai",
        "model": "grok-4.3",
        "temperature": None,
        "max_tokens": None,
    }
    assert turn.status_code == 200
    assert sent[0]["model"] == "grok-4.3"


@pytest.mark.parametrize("enabled", [None, False])
async def test_chat_with_a_model_missing_or_disabled_in_the_registry_is_refused(client, enabled):
    if enabled is not None:
        await model_upsert_many([{"provider": "xai", "model": "grok-4.3", "enabled": enabled}])

    response = await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3"})

    assert _refusal(response) == (409, MODEL_UNAVAILABLE, {"code": "xai@grok-4.3"})
    assert (await client.get(f"{_BASE}/sessions")).json() == {"items": [], "total": 0}


async def test_a_chat_with_an_unknown_provider_is_refused_by_its_code(client):
    response = await client.post(f"{_BASE}/sessions", json={"provider": "anthropic", "model": "claude"})

    assert _refusal(response) == (422, PROVIDER_UNKNOWN, {"provider": "anthropic"})
    assert (await client.get(f"{_BASE}/sessions")).json()["total"] == 0


async def test_turn_naming_no_model_on_a_chat_without_one_is_409(client):
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi"})

    assert _refusal(response) == (409, TURN_MODEL_NOT_CHOSEN, None)
    assert await _rows(LlmProvidersBlock) == 0


async def test_untitled_chat_is_named_by_its_first_message_even_if_the_turn_fails(client):
    session = (await client.post(f"{_BASE}/sessions", json={})).json()
    long_text = "Как  поднять\nконтраст " + "очень " * 30

    await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": long_text, "model": "grok-4.3"}
    )
    await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "второй", "model": "grok-4.3"}
    )
    title = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()["session"]["title"]

    assert title.startswith("Как поднять контраст очень")
    assert len(title) == 80
    assert title.endswith("…")


async def test_titled_chat_keeps_its_title(client):
    session = (await client.post(f"{_BASE}/sessions", json={"title": "мой"})).json()

    await client.post(
        f"{_BASE}/sessions/{session['id']}/turns", data={"text": "hi", "model": "grok-4.3"}
    )

    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()
    assert detail["session"]["title"] == "мой"


# ── a turn from a page of another site ──────────────────────────────────


async def test_a_turn_from_another_site_is_403_and_writes_nothing(client, xai_access, xai_answers):
    """A multipart body is a simple cross-site request: a page of another site open in the
    person's browser could send it with no preflight. The route refuses it before reading the body."""
    sent = xai_answers(xai_payload("text"))
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns",
        data={"text": "hi", "model": "grok-4.3"},
        headers={"Origin": "http://evil.example"},
    )

    assert _refusal(response) == (403, ORIGIN_REFUSED, None)
    assert sent == []
    assert (await _rows(LlmProvidersBlock), await _rows(LlmProvidersCompletion)) == (0, 0)
    # An untitled chat is named by its first message; the refused one named nothing.
    assert (await client.get(f"{_BASE}/sessions/{session['id']}")).json()["session"]["title"] is None


async def test_a_turn_from_the_apps_own_page_passes(client, xai_access, xai_answers):
    xai_answers(xai_payload("text"))
    session = (await client.post(f"{_BASE}/sessions", json={})).json()

    response = await client.post(
        f"{_BASE}/sessions/{session['id']}/turns",
        data={"text": "hi", "model": "grok-4.3"},
        headers={"Origin": "http://test"},
    )

    assert response.status_code == 200, response.text
    assert await _rows(LlmProvidersCompletion) == 1


# ── a session of a type this installation does not write ────────────────


async def test_a_foreign_session_takes_no_turn_and_writes_nothing(client, xai_access, xai_answers):
    sent = xai_answers(xai_payload("text"))
    foreign = await _foreign_session()

    response = await client.post(
        f"{_BASE}/sessions/{foreign}/turns", data={"text": "hi", "model": "grok-4.3"}
    )

    assert _refusal(response) == (409, SESSION_NOT_A_CHAT, {"session_id": foreign, "type": "prompt_pair"})
    assert sent == []
    assert (await _rows(LlmProvidersBlock), await _rows(LlmProvidersCompletion)) == (0, 0)


async def test_a_foreign_session_takes_no_settings(client):
    foreign = await _foreign_session()

    response = await client.patch(f"{_BASE}/sessions/{foreign}", json={"temperature": 1.0})
    kept = (await client.get(f"{_BASE}/sessions/{foreign}")).json()["session"]["meta"]

    assert _refusal(response) == (409, SESSION_NOT_A_CHAT, {"session_id": foreign, "type": "prompt_pair"})
    assert kept == {"model": "m"}


async def test_a_foreign_session_is_still_read_and_deleted(client):
    foreign = await _foreign_session()

    assert (await client.get(f"{_BASE}/sessions/{foreign}")).json()["session"]["type"] == "prompt_pair"
    assert (await client.delete(f"{_BASE}/sessions/{foreign}")).status_code == 204


# ── the table of chats ──────────────────────────────────────────────────


async def _set_activity(session_id: int, at: datetime) -> None:
    """The journal's stamps are to the second, and the whole test fits into one second: the test
    sets the order by last activity itself."""
    async with write_scope() as s:
        await s.execute(
            update(LlmProvidersBlock)
            .where(LlmProvidersBlock.session_id == session_id)
            .values(created_at=at)
        )


async def test_the_list_is_a_page_of_chats_with_activity_turns_and_failures(
    client, xai_access, xai_answers
):
    request = httpx.Request("POST", "https://api.x.ai/v1/responses")
    refusal = httpx.HTTPStatusError(
        "500", request=request, response=httpx.Response(500, text="boom", request=request)
    )
    xai_answers(xai_payload("text"), xai_payload("text"), refusal)
    quiet = (await client.post(f"{_BASE}/sessions", json={"title": "quiet"})).json()
    talked = (await client.post(f"{_BASE}/sessions", json={"title": "talked"})).json()
    failing = (await client.post(f"{_BASE}/sessions", json={"title": "failing"})).json()
    for text in ("one", "two"):
        await client.post(
            f"{_BASE}/sessions/{talked['id']}/turns", data={"text": text, "model": "grok-4.3"}
        )
    await client.post(
        f"{_BASE}/sessions/{failing['id']}/turns", data={"text": "x", "model": "grok-4.3"}
    )
    await _set_activity(talked["id"], datetime(2030, 1, 2))
    await _set_activity(failing["id"], datetime(2030, 1, 1))

    page = (await client.get(f"{_BASE}/sessions")).json()

    rows = {row["title"]: row for row in page["items"]}
    assert page["total"] == 3
    assert [row["title"] for row in page["items"]] == ["talked", "failing", "quiet"]
    assert (rows["talked"]["turns"], rows["talked"]["failed"]) == (2, 0)
    assert (rows["failing"]["turns"], rows["failing"]["failed"]) == (1, 1)
    assert (rows["quiet"]["turns"], rows["quiet"]["failed"]) == (0, 0)
    assert rows["talked"]["last_activity_at"] == "2030-01-02 00:00:00"
    assert rows["quiet"]["last_activity_at"] == rows["quiet"]["created_at"]
    assert quiet["id"] in {row["id"] for row in page["items"]}


async def test_the_list_pages_and_sorts_by_title_and_creation(client):
    for title in ("b", "a", "c"):
        await client.post(f"{_BASE}/sessions", json={"title": title})

    by_title = await client.get(f"{_BASE}/sessions", params={"sort_by": "title", "sort_dir": "asc"})
    second_page = await client.get(
        f"{_BASE}/sessions",
        params={"sort_by": "title", "sort_dir": "asc", "page": 2, "page_size": 2},
    )
    by_creation = await client.get(
        f"{_BASE}/sessions", params={"sort_by": "created_at", "sort_dir": "asc"}
    )

    assert [row["title"] for row in by_title.json()["items"]] == ["a", "b", "c"]
    assert [row["title"] for row in second_page.json()["items"]] == ["c"]
    assert second_page.json()["total"] == 3
    assert [row["title"] for row in by_creation.json()["items"]] == ["b", "a", "c"]


async def test_the_title_order_folds_the_case_and_does_not_depend_on_the_database(client):
    """``ORDER BY title`` puts capitals before small letters on SQLite and follows the collation on
    PostgreSQL; the titles are ordered in Python, lower-cased, and the page and its total agree."""
    for title in ("Яблоко", "beta", "абв", "Alpha"):
        await client.post(f"{_BASE}/sessions", json={"title": title})

    ascending = await client.get(f"{_BASE}/sessions", params={"sort_by": "title", "sort_dir": "asc"})
    descending = await client.get(f"{_BASE}/sessions", params={"sort_by": "title", "sort_dir": "desc"})
    last_page = await client.get(
        f"{_BASE}/sessions",
        params={"sort_by": "title", "sort_dir": "asc", "page": 2, "page_size": 3},
    )

    assert [row["title"] for row in ascending.json()["items"]] == ["Alpha", "beta", "абв", "Яблоко"]
    assert [row["title"] for row in descending.json()["items"]] == ["Яблоко", "абв", "beta", "Alpha"]
    assert ([row["title"] for row in last_page.json()["items"]], last_page.json()["total"]) == (
        ["Яблоко"],
        4,
    )


async def test_the_list_filters_by_type_and_finds_by_title_regardless_of_case(client):
    await client.post(f"{_BASE}/sessions", json={"title": "Light setup"})
    await client.post(f"{_BASE}/sessions", json={"title": "Other"})

    chats = (await client.get(f"{_BASE}/sessions", params={"type": "chat"})).json()
    found = (await client.get(f"{_BASE}/sessions", params={"q": "LIGHT"})).json()
    chats_found = (await client.get(f"{_BASE}/sessions", params={"q": "light", "type": "chat"})).json()

    assert sorted(row["title"] for row in chats["items"]) == ["Light setup", "Other"]
    assert [row["title"] for row in found["items"]] == ["Light setup"]
    assert [row["title"] for row in chats_found["items"]] == ["Light setup"]


async def test_the_list_finds_cyrillic_titles_regardless_of_case(client):
    """SQLite's ``lower()`` folds ASCII only; the titles are matched in Python, so the page and its
    total answer the same as on PostgreSQL."""
    await client.post(f"{_BASE}/sessions", json={"title": "Промпт для Ревью"})
    await client.post(f"{_BASE}/sessions", json={"title": "РЕВЬЮ кода"})
    await client.post(f"{_BASE}/sessions", json={"title": "Перевод"})

    page = (
        await client.get(
            f"{_BASE}/sessions", params={"q": "ревью", "sort_by": "title", "sort_dir": "asc"}
        )
    ).json()
    first = (
        await client.get(
            f"{_BASE}/sessions",
            params={"q": "Ревью", "sort_by": "title", "sort_dir": "asc", "page_size": 1},
        )
    ).json()

    assert [row["title"] for row in page["items"]] == ["Промпт для Ревью", "РЕВЬЮ кода"]
    assert page["total"] == 2
    assert ([row["title"] for row in first["items"]], first["total"]) == (["Промпт для Ревью"], 2)


async def test_the_list_search_takes_wildcards_literally(client):
    await client.post(f"{_BASE}/sessions", json={"title": "100% sure"})
    await client.post(f"{_BASE}/sessions", json={"title": "plain_name"})
    await client.post(f"{_BASE}/sessions", json={"title": "plainXname"})

    percent = (await client.get(f"{_BASE}/sessions", params={"q": "%"})).json()
    underscore = (await client.get(f"{_BASE}/sessions", params={"q": "plain_"})).json()

    assert [row["title"] for row in percent["items"]] == ["100% sure"]
    assert [row["title"] for row in underscore["items"]] == ["plain_name"]


@pytest.mark.parametrize(
    ("params", "code", "named"),
    [
        ({"type": "agent"}, SESSION_TYPE_UNKNOWN, {"type": "agent"}),
        ({"type": "prompt_pair"}, SESSION_TYPE_UNKNOWN, {"type": "prompt_pair"}),
        ({"sort_by": "cost"}, SESSION_SORT_UNKNOWN, {"sort": "cost"}),
        ({"sort_dir": "up"}, SESSION_DIRECTION_UNKNOWN, {"direction": "up"}),
    ],
)
async def test_the_list_refuses_unknown_values_by_their_code(client, params, code, named):
    assert _refusal(await client.get(f"{_BASE}/sessions", params=params)) == (422, code, named)


@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 201}])
async def test_the_list_refuses_out_of_range_pages(client, params):
    assert (await client.get(f"{_BASE}/sessions", params=params)).status_code == 422


# ── the model of a chat and its settings ───────────────────────────────


async def test_settings_given_at_creation_reach_the_turn(client, xai_access, xai_answers):
    await model_upsert_many([{"provider": "xai", "model": "grok-4.3"}])
    sent = xai_answers(xai_payload("text"))

    created = (
        await client.post(
            f"{_BASE}/sessions", json={"model": "grok-4.3", "temperature": 0.7, "max_tokens": 1000}
        )
    ).json()
    await client.post(f"{_BASE}/sessions/{created['id']}/turns", data={"text": "hi"})

    assert created["meta"] == {
        "provider": "xai",
        "model": "grok-4.3",
        "temperature": 0.7,
        "max_tokens": 1000,
    }
    assert (sent[0]["temperature"], sent[0]["max_output_tokens"]) == (0.7, 1000)


async def test_changing_the_model_and_settings_mid_chat_applies_to_the_next_turn(
    client, xai_access, xai_answers, monkeypatch
):
    monkeypatch.setattr(llm_client, "default_temperature", 0.2)
    await model_upsert_many(
        [{"provider": "xai", "model": "grok-4.3"}, {"provider": "xai", "model": "grok-build-0.1"}]
    )
    sent = xai_answers(xai_payload("text"), xai_payload("text"), xai_payload("text"))
    chat = (
        await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3", "temperature": 0.7})
    ).json()["id"]
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "one"})

    changed = await client.patch(
        f"{_BASE}/sessions/{chat}", json={"model": "grok-build-0.1", "max_tokens": 64}
    )
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "two"})
    reset = await client.patch(f"{_BASE}/sessions/{chat}", json={"temperature": None})
    await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "three"})

    assert changed.status_code == 200
    assert changed.json()["meta"] == {
        "provider": "xai",
        "model": "grok-build-0.1",
        "temperature": 0.7,
        "max_tokens": 64,
    }
    assert [body["model"] for body in sent] == ["grok-4.3", "grok-build-0.1", "grok-build-0.1"]
    assert (sent[1]["temperature"], sent[1]["max_output_tokens"]) == (0.7, 64)
    assert reset.json()["meta"]["temperature"] is None
    assert sent[2]["temperature"] == 0.2


async def test_a_model_change_is_checked_against_the_registry(client):
    await model_upsert_many(
        [
            {"provider": "xai", "model": "grok-4.3"},
            {"provider": "xai", "model": "grok-off", "enabled": False},
        ]
    )
    chat = (await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3"})).json()["id"]

    missing = await client.patch(f"{_BASE}/sessions/{chat}", json={"model": "nope"})
    disabled = await client.patch(f"{_BASE}/sessions/{chat}", json={"model": "grok-off"})
    unknown_provider = await client.patch(f"{_BASE}/sessions/{chat}", json={"provider": "anthropic"})
    kept = (await client.get(f"{_BASE}/sessions/{chat}")).json()["session"]["meta"]

    assert _refusal(missing) == (409, MODEL_UNAVAILABLE, {"code": "xai@nope"})
    assert _refusal(disabled) == (409, MODEL_UNAVAILABLE, {"code": "xai@grok-off"})
    assert _refusal(unknown_provider) == (422, PROVIDER_UNKNOWN, {"provider": "anthropic"})
    assert kept["model"] == "grok-4.3"


@pytest.mark.parametrize(
    "payload",
    [
        {"temperature": 2.5},
        {"temperature": -0.1},
        {"max_tokens": 0},
        {"max_tokens": 200_001},
        {"title": "rename"},
    ],
)
async def test_chat_settings_refuse_bad_values(client, payload):
    await model_upsert_many([{"provider": "xai", "model": "grok-4.3"}])
    chat = (await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3"})).json()["id"]

    response = await client.patch(f"{_BASE}/sessions/{chat}", json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"model": None}, SESSION_MODEL_REQUIRED),
        ({"provider": None}, SESSION_MODEL_REQUIRED),
        ({"mcp_servers": None}, SESSION_SERVERS_REQUIRED),
    ],
)
async def test_chat_settings_that_cannot_be_empty_are_refused_by_their_code(client, payload, code):
    await model_upsert_many([{"provider": "xai", "model": "grok-4.3"}])
    chat = (await client.post(f"{_BASE}/sessions", json={"model": "grok-4.3"})).json()["id"]

    response = await client.patch(f"{_BASE}/sessions/{chat}", json=payload)
    kept = (await client.get(f"{_BASE}/sessions/{chat}")).json()["session"]["meta"]

    assert _refusal(response) == (422, code, None)
    assert kept["model"] == "grok-4.3"


async def test_a_provider_change_on_a_chat_without_a_model_needs_one(client):
    chat = (await client.post(f"{_BASE}/sessions", json={})).json()["id"]

    response = await client.patch(f"{_BASE}/sessions/{chat}", json={"provider": "xai"})

    assert _refusal(response) == (422, SESSION_MODEL_REQUIRED, None)


async def test_a_missing_chat_takes_no_settings(client):
    response = await client.patch(f"{_BASE}/sessions/999", json={"temperature": 1.0})

    assert _refusal(response) == (404, SESSION_NOT_FOUND, {"session_id": 999})


async def test_a_chat_created_without_a_model_gets_one_by_a_change(client, xai_access, xai_answers):
    await model_upsert_many([{"provider": "xai", "model": "grok-4.3"}])
    sent = xai_answers(xai_payload("text"))
    chat = (await client.post(f"{_BASE}/sessions", json={})).json()["id"]

    changed = await client.patch(f"{_BASE}/sessions/{chat}", json={"model": "grok-4.3"})
    turn = await client.post(f"{_BASE}/sessions/{chat}/turns", data={"text": "hi"})

    assert changed.json()["meta"] == {"provider": "xai", "model": "grok-4.3"}
    assert turn.status_code == 200
    assert sent[0]["model"] == "grok-4.3"


async def test_the_chat_limits_come_from_the_module_settings(client, monkeypatch):
    from src.modules.llm_providers.services.images import ImageLimits

    monkeypatch.setattr(llm_client, "image_limits", ImageLimits(max_per_message=3, upload_max_mb=7))

    response = await client.get(f"{_BASE}/chats/limits")

    assert response.json() == {"image_max_per_message": 3, "image_upload_max_mb": 7}
