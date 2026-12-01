"""core_connectors: the HTTP surface — passports, records, check and the state of a record.

What is checked here besides the response codes: no route lets a secret out, the live calls return
the diagnosis as a value rather than a 500, and a refusal carries the code the interface words it
by.
"""

from __future__ import annotations

import re

import pytest

from src.modules.core_connectors import service

pytestmark = pytest.mark.db

BASE = "/internal"


async def test_connectors_list_returns_passports(client):
    r = await client.get(f"{BASE}/connectors")

    assert r.status_code == 200
    by_service = {p["service"]: p for p in r.json()}
    assert {"tavily", "xai", "simple_web_scraper"} <= by_service.keys()
    assert by_service["xai"]["owner"] == "core_connectors"
    assert by_service["xai"]["group"] == "models"
    assert [f["key"] for f in by_service["xai"]["fields"]] == ["api_key", "management_api_key"]
    assert by_service["simple_web_scraper"]["has_balance"] is True  # «no limits» is its balance


async def test_connector_groups_return_the_reference_in_show_order(client):
    r = await client.get(f"{BASE}/connectors/groups")

    assert r.status_code == 200
    assert [g["code"] for g in r.json()] == ["search", "scraping", "models"]
    assert r.json()[0]["icon"] == "search"  # a tabler name for the frontend's mirror registry


async def test_create_read_update_delete_a_record(client):
    created = await client.post(
        f"{BASE}/accesses", json={"connector": "tavily", "values": {"api_key": "sk-1"}}
    )
    assert created.status_code == 201
    access_id = created.json()["id"]
    assert created.json()["status"]["status"] == "ok"

    detail = await client.get(f"{BASE}/accesses/{access_id}")
    assert detail.json()["values"]["api_key"] == "NOT_CHANGED"  # the token does not go out

    updated = await client.put(f"{BASE}/accesses/{access_id}", json={"enabled": False})
    assert updated.json()["enabled"] is False

    assert (await client.delete(f"{BASE}/accesses/{access_id}")).status_code == 204
    missing = await client.get(f"{BASE}/accesses/{access_id}")
    assert missing.status_code == 404
    assert missing.json()["code"] == "core_connectors.access.not_found"
    assert missing.json()["params"] == {"id": access_id}


async def test_updating_a_missing_record_is_not_found_with_its_code(client):
    r = await client.put(f"{BASE}/accesses/404", json={"enabled": False})

    assert r.status_code == 404
    assert r.json()["code"] == "core_connectors.access.not_found"
    assert r.json()["params"] == {"id": 404}


async def test_unknown_connector_is_rejected_on_create(client):
    r = await client.post(f"{BASE}/accesses", json={"connector": "nope", "values": {}})

    assert r.status_code == 400
    assert r.json()["code"] == "core_connectors.connector.unknown"
    assert r.json()["params"] == {"connector": "nope"}


async def test_list_carries_status_and_balance_capability(client):
    await service.create_access(connector="tavily", values={"api_key": "sk-1"})
    await service.create_access(connector="simple_web_scraper", values={})

    r = await client.get(f"{BASE}/accesses")

    by_connector = {row["connector"]: row for row in r.json()}
    assert by_connector["tavily"]["status"]["status"] == "ok"
    assert by_connector["tavily"]["has_balance"] is True
    assert by_connector["simple_web_scraper"]["has_balance"] is True  # it answers «no limits»
    assert by_connector["tavily"]["balance"] is None  # the list makes no network call


async def test_the_state_of_the_scraper_is_no_limits_and_ok(client):
    row = await service.create_access(connector="simple_web_scraper", values={})

    body = (await client.get(f"{BASE}/accesses/{row.id}/state")).json()

    assert body["status"]["status"] == "ok"
    assert body["balance"]["unlimited"] is True
    assert body["balance"]["metrics"] == [] and body["balance"]["error"] is None


async def test_list_filters_by_connector(client):
    await service.create_access(connector="tavily", values={"api_key": "sk-1"})
    await service.create_access(connector="firecrawl", values={"api_key": "sk-2"})

    r = await client.get(f"{BASE}/accesses", params={"connector": "firecrawl"})

    assert [row["connector"] for row in r.json()] == ["firecrawl"]


async def test_check_of_an_unconfigured_record_is_a_diagnosis(client):
    row = await service.create_access(connector="tavily", values={})

    r = await client.post(f"{BASE}/accesses/{row.id}/check")

    assert r.status_code == 200  # a record not ready is a status, not a failed request
    assert r.json()["ok"] is False
    assert "api_key" in r.json()["error"]


async def test_check_of_a_record_not_ready_names_the_reason_by_code(client):
    disabled = await service.create_access(
        connector="tavily", values={"api_key": "sk-1"}, enabled=False
    )
    empty = await service.create_access(connector="firecrawl", values={})

    off = (await client.post(f"{BASE}/accesses/{disabled.id}/check")).json()
    unfilled = (await client.post(f"{BASE}/accesses/{empty.id}/check")).json()

    # The interface words the reason by the code; the English text stays for the log and the agent
    assert (off["ok"], off["error_code"]) == (False, "core_connectors.access.disabled")
    assert (unfilled["ok"], unfilled["error_code"]) == (False, "core_connectors.access.unconfigured")
    assert "api_key" in unfilled["error"]


async def test_check_of_a_malformed_address_is_a_diagnosis_not_a_failure(client):
    # A pasted address glued to the default one; the URL breaks before any network call
    row = await service.create_access(
        connector="simple_web_scraper",
        values={"base_url": "http://127.0.0.1:19020http://127.0.0.1:9"},
    )

    r = await client.post(f"{BASE}/accesses/{row.id}/check")

    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "port" in r.json()["error"].lower()


async def test_the_state_of_an_unconfigured_record_is_its_status_without_a_poll(client):
    row = await service.create_access(connector="tavily", values={})

    r = await client.get(f"{BASE}/accesses/{row.id}/state")

    assert r.status_code == 200
    assert r.json()["status"]["status"] == "unconfigured"
    assert r.json()["balance"] is None


async def test_disabling_a_record_shows_up_in_the_list(client):
    row = await service.create_access(connector="tavily", values={"api_key": "sk-1"})

    await client.put(f"{BASE}/accesses/{row.id}", json={"enabled": False})

    listed = (await client.get(f"{BASE}/accesses")).json()[0]
    assert listed["status"]["status"] == "disabled"
    assert listed["status"]["detail"]


async def test_clearing_a_secret_is_explicit_over_http(client):
    row = await service.create_access(connector="tavily", values={"api_key": "sk-1"})

    kept = await client.put(f"{BASE}/accesses/{row.id}", json={"values": {"api_key": ""}})
    assert kept.json()["status"]["status"] == "ok"  # an empty string = «didn't change»

    cleared = await client.put(f"{BASE}/accesses/{row.id}", json={"clear": ["api_key"]})
    assert cleared.json()["status"]["status"] == "unconfigured"


async def test_a_broken_master_key_answers_with_a_conflict_not_a_crash(client, monkeypatch):
    from src.modules.core_connectors.access import crypto

    monkeypatch.setattr(crypto, "configured_master_key", lambda: "not-a-key")

    r = await client.post(
        f"{BASE}/accesses", json={"connector": "tavily", "values": {"api_key": "sk-1"}}
    )

    assert r.status_code == 409
    assert r.json()["code"] == "core_connectors.access.undecryptable"
    assert "SECRETS_KEY" in r.json()["error"]
    # Refused before the insert: nothing is left behind
    assert (await client.get(f"{BASE}/accesses")).json() == []


async def test_the_old_balance_routes_are_gone(client):
    row = await service.create_access(connector="tavily", values={"api_key": "sk-1"})

    assert (await client.get(f"{BASE}/accesses/{row.id}/balance")).status_code == 404
    listed = await client.get(f"{BASE}/accesses", params={"with_balance": "true"})
    assert listed.json()[0]["balance"] is None  # the flag is no longer read: no network call


async def test_the_state_of_a_record_is_its_view_after_the_poll(client):
    # xAI with only its inference key: the poll answers before the network, with a diagnosis
    row = await service.create_access(connector="xai", values={"api_key": "xai-key"})

    r = await client.get(f"{BASE}/accesses/{row.id}/state")

    assert r.status_code == 200
    body = r.json()
    assert (body["id"], body["connector"], body["has_balance"]) == (row.id, "xai", True)
    assert body["status"]["status"] == "ok"
    assert body["balance"]["error_code"] == "core_connectors.balance.management_key_missing"
    assert "xai-key" not in r.text


async def test_the_state_of_a_missing_record_is_not_found_with_its_code(client):
    r = await client.get(f"{BASE}/accesses/404/state")

    assert r.status_code == 404
    assert r.json()["code"] == "core_connectors.access.not_found"
    assert r.json()["params"] == {"id": 404}


async def test_a_too_long_connector_code_is_a_validation_error_not_a_db_failure(client):
    # The column is String(64); SQLite ignores the length, Postgres would fail on the insert
    r = await client.post(f"{BASE}/accesses", json={"connector": "t" * 65, "values": {}})

    assert r.status_code == 422


async def test_a_too_long_title_is_a_validation_error_not_a_db_failure(client):
    r = await client.post(f"{BASE}/accesses", json={"connector": "tavily", "title": "t" * 97})

    assert r.status_code == 422


async def test_connection_titles_travel_through_the_api(client):
    url = f"{BASE}/accesses"
    await client.post(url, json={"connector": "simple_web_scraper", "title": "Direct"})
    vpn = await client.post(url, json={"connector": "simple_web_scraper", "title": "Through VPN"})

    renamed = await client.put(f"{url}/{vpn.json()['id']}", json={"title": "VPN, Europe"})
    assert renamed.json()["title"] == "VPN, Europe"

    listed = (await client.get(f"{url}?connector=simple_web_scraper")).json()
    assert [row["title"] for row in listed] == ["Direct", "VPN, Europe"]


async def test_a_request_cannot_move_the_default_off_the_first_connection(client):
    # The default is always the first connection; there is no field that could move it
    url = f"{BASE}/accesses"
    first = await client.post(url, json={"connector": "tavily", "values": {"api_key": "1"}})
    second = await client.post(
        url, json={"connector": "tavily", "values": {"api_key": "2"}, "is_default": True}
    )
    await client.put(f"{url}/{second.json()['id']}", json={"is_default": True})
    await client.put(f"{url}/{first.json()['id']}", json={"is_default": False})

    listed = (await client.get(f"{url}?connector=tavily")).json()

    assert [(row["id"], row["is_default"]) for row in listed] == [
        (first.json()["id"], True),
        (second.json()["id"], False),
    ]


async def test_dates_come_out_as_second_precise_strings(client):
    created = await client.post(f"{BASE}/accesses", json={"connector": "tavily", "values": {}})

    body = created.json()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", body["created_at"])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", body["updated_at"])


async def test_detail_of_a_record_whose_connector_is_gone_still_opens(client):
    from src.modules.core_connectors.connectors.registry import connectors_registry
    from src.modules.core_connectors.connectors.tavily import TavilyConnector

    row = await service.create_access(connector="tavily", values={"api_key": "sk-1"})
    connectors_registry.unregister("tavily", owner="core_connectors")
    try:
        r = await client.get(f"{BASE}/accesses/{row.id}")
    finally:
        connectors_registry.register(TavilyConnector, owner="core_connectors")

    assert r.status_code == 200
    assert r.json()["connector_name"] == ""
    assert r.json()["fields"] == []  # no passport — nothing to build the form from
    assert r.json()["status"]["status"] != "ok"
    # No passport, no way to tell a secret from an address: every value is masked (no master key in
    # tests — without the mask the key would go out in plaintext)
    assert r.json()["values"] == {"api_key": "NOT_CHANGED"}
    assert "sk-1" not in r.text


async def test_check_of_a_record_whose_connector_is_gone_names_the_connector(client):
    from src.modules.core_connectors.connectors.registry import connectors_registry
    from src.modules.core_connectors.connectors.tavily import TavilyConnector

    row = await service.create_access(connector="tavily", values={"api_key": "sk-1"})
    connectors_registry.unregister("tavily", owner="core_connectors")
    try:
        r = await client.post(f"{BASE}/accesses/{row.id}/check")
    finally:
        connectors_registry.register(TavilyConnector, owner="core_connectors")

    assert r.json()["ok"] is False
    assert r.json()["error_code"] == "core_connectors.connector.unknown"
    assert r.json()["error_params"] == {"connector": "tavily"}  # the dictionary's text needs it


async def test_a_record_whose_connector_is_gone_can_be_switched_but_not_filled(client):
    from src.modules.core_connectors.connectors.registry import connectors_registry
    from src.modules.core_connectors.connectors.tavily import TavilyConnector

    row = await service.create_access(connector="tavily", values={"api_key": "sk-1"})
    connectors_registry.unregister("tavily", owner="core_connectors")
    try:
        switched = await client.put(f"{BASE}/accesses/{row.id}", json={"enabled": False})
        filled = await client.put(
            f"{BASE}/accesses/{row.id}", json={"values": {"api_key": "sk-2"}}
        )
    finally:
        connectors_registry.register(TavilyConnector, owner="core_connectors")

    # A switch needs no passport; values do, and without it the refusal is named, not a 500
    assert switched.status_code == 200 and switched.json()["enabled"] is False
    assert filled.status_code == 400
    assert filled.json()["code"] == "core_connectors.connector.unknown"
    assert filled.json()["params"] == {"connector": "tavily"}
    # The refused write left the stored value as it was (no master key in tests — plaintext)
    from src.modules.core_connectors.access import crud

    assert (await crud.access_get(row.id)).values == {"api_key": "sk-1"}


async def test_secret_never_appears_in_any_response(client):
    created = await client.post(
        f"{BASE}/accesses", json={"connector": "tavily", "values": {"api_key": "sk-super"}}
    )
    access_id = created.json()["id"]

    bodies = [
        created.text,
        (await client.get(f"{BASE}/accesses")).text,
        (await client.get(f"{BASE}/accesses/{access_id}")).text,
        (await client.get(f"{BASE}/connectors")).text,
    ]

    assert all("sk-super" not in body for body in bodies)
