"""``claude_code`` over HTTP on the scripted client: sessions, a turn and its feed, a permission
question, refusals by their codes, the process's life across turns and settings changes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from src.modules.claude_code.errors import (
    CWD_INVALID,
    PERMISSION_MODE_UNKNOWN,
    PERMISSION_NOT_PENDING,
    SERVER_UNKNOWN,
    SESSION_BUSY,
    SESSION_NOT_FOUND,
    TURN_EMPTY,
    TURN_NOT_RUNNING,
)
from tests.modules.claude_code.conftest import result, settled, text

pytestmark = pytest.mark.db

_BASE = "/claude-code"


async def _session(client, cwd: Path, **body) -> dict:
    response = await client.post(f"{_BASE}/sessions", json={"cwd": str(cwd), **body})
    assert response.status_code == 201, response.text
    return response.json()


async def _turn(client, session_id: int, text_: str = "hello") -> dict:
    response = await client.post(f"{_BASE}/sessions/{session_id}/turns", json={"text": text_})
    assert response.status_code == 202, response.text
    return response.json()


async def test_a_session_is_created_listed_and_read(client, tmp_path):
    session = await _session(client, tmp_path, title="Проверка", mcp_servers=["workbench", "workbench"])

    listed = (await client.get(f"{_BASE}/sessions")).json()
    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()

    assert (session["cwd"], session["permission_mode"], session["mcp_servers"]) == (
        str(tmp_path.resolve()),
        "default",
        ["workbench"],
    )
    assert [row["id"] for row in listed] == [session["id"]]
    assert (listed[0]["turns"], listed[0]["live"], listed[0]["running"]) == (0, False, False)
    assert (detail["events"], detail["turns"], detail["pending"]) == ([], [], [])


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"cwd": "relative/dir"}, CWD_INVALID),
        ({"permission_mode": "yolo"}, PERMISSION_MODE_UNKNOWN),
        ({"mcp_servers": ["research"]}, SERVER_UNKNOWN),
    ],
)
async def test_bad_settings_are_refused_by_their_code(client, tmp_path, body, code):
    response = await client.post(f"{_BASE}/sessions", json={"cwd": str(tmp_path), **body})

    assert (response.status_code, response.json()["code"]) == (422, code)
    assert (await client.get(f"{_BASE}/sessions")).json() == []


async def test_a_turn_writes_its_stream_and_result_and_names_the_session(client, live, tmp_path, scripts):
    scripts.append([text("Привет"), result("cli-1", total_cost_usd=0.02)])
    session = await _session(client, tmp_path)

    turn = await _turn(client, session["id"], "Скажи привет одним словом")
    await settled(session["id"])
    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()

    assert turn["status"] == "running"
    assert [event["type"] for event in detail["events"]] == ["prompt", "assistant", "result"]
    assert detail["events"][1]["payload"]["content"] == [{"type": "text", "text": "Привет"}]
    assert (detail["turns"][0]["status"], detail["turns"][0]["total_cost_usd"]) == ("done", 0.02)
    assert (detail["session"]["status"], detail["session"]["cli_session_id"]) == ("idle", "cli-1")
    assert detail["session"]["title"] == "Скажи привет одним словом"
    assert detail["session"]["live"] is True


async def test_the_next_turn_goes_to_the_same_process(client, live, tmp_path, cli_log):
    session = await _session(client, tmp_path)

    await _turn(client, session["id"], "one")
    await settled(session["id"])
    await _turn(client, session["id"], "two")
    await settled(session["id"])

    assert len(cli_log["clients"]) == 1
    assert cli_log["clients"][0].prompts == ["one", "two"]


async def test_events_after_a_cursor_return_only_what_is_new(client, live, tmp_path):
    session = await _session(client, tmp_path)
    await _turn(client, session["id"])
    await settled(session["id"])
    first = (await client.get(f"{_BASE}/sessions/{session['id']}/events")).json()["events"]

    await _turn(client, session["id"], "again")
    await settled(session["id"])
    page = (await client.get(f"{_BASE}/sessions/{session['id']}/events", params={"after": first[-1]["id"]})).json()

    assert [event["type"] for event in page["events"]] == ["prompt", "assistant", "result"]
    assert page["events"][0]["payload"] == {"text": "again"}


async def test_a_permission_question_waits_for_the_person(client, live, tmp_path, scripts):
    answers: list = []

    async def ask(options):
        from claude_agent_sdk import ToolPermissionContext

        answers.append(await options.can_use_tool("Write", {"file_path": "a.txt"}, ToolPermissionContext(tool_use_id="t1")))

    scripts.append([ask, text("done"), result()])
    session = await _session(client, tmp_path)
    await _turn(client, session["id"], "write a file")

    for _ in range(100):
        waiting = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()
        if waiting["pending"]:
            break
        await asyncio.sleep(0.01)
    busy = await client.post(f"{_BASE}/sessions/{session['id']}/turns", json={"text": "more"})
    patch = await client.patch(f"{_BASE}/sessions/{session['id']}", json={"model": "opus"})
    answered = await client.post(f"{_BASE}/sessions/{session['id']}/permissions/t1", json={"allow": True})
    await settled(session["id"])
    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()

    assert waiting["session"]["status"] == "waiting"
    assert waiting["pending"] == [{"request_id": "t1", "tool_name": "Write", "input": {"file_path": "a.txt"}, "title": None}]
    assert (busy.status_code, busy.json()["code"]) == (409, SESSION_BUSY)
    assert (patch.status_code, patch.json()["code"]) == (409, SESSION_BUSY)
    assert answered.status_code == 204
    assert type(answers[0]).__name__ == "PermissionResultAllow"
    permissions = [event["subtype"] for event in detail["events"] if event["type"] == "permission"]
    assert permissions == ["request", "allow"]
    assert (detail["session"]["status"], detail["turns"][0]["status"]) == ("idle", "done")


async def test_an_interrupt_denies_the_waiting_question_and_marks_the_turn(client, live, tmp_path, scripts, cli_log):
    answers: list = []

    async def ask(options):
        from claude_agent_sdk import ToolPermissionContext

        answers.append(await options.can_use_tool("Bash", {"command": "rm -rf /tmp/x"}, ToolPermissionContext(tool_use_id="t2")))

    scripts.append([ask, result(subtype="error_during_execution", is_error=True)])
    session = await _session(client, tmp_path)
    await _turn(client, session["id"], "clean up")
    for _ in range(100):
        if (await client.get(f"{_BASE}/sessions/{session['id']}")).json()["pending"]:
            break
        await asyncio.sleep(0.01)

    interrupted = await client.post(f"{_BASE}/sessions/{session['id']}/interrupt")
    await settled(session["id"])
    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()
    again = await client.post(f"{_BASE}/sessions/{session['id']}/interrupt")

    assert interrupted.status_code == 204
    assert cli_log["clients"][0].interrupted is True
    assert (type(answers[0]).__name__, answers[0].interrupt) == ("PermissionResultDeny", True)
    assert detail["turns"][0]["status"] == "interrupted"
    assert (again.status_code, again.json()["code"]) == (409, TURN_NOT_RUNNING)


async def test_a_settings_change_stops_the_process_and_the_next_turn_resumes(client, live, tmp_path, cli_log):
    session = await _session(client, tmp_path)
    await _turn(client, session["id"])
    await settled(session["id"])

    changed = await client.patch(f"{_BASE}/sessions/{session['id']}", json={"model": "opus", "permission_mode": "acceptEdits"})
    await _turn(client, session["id"], "after")
    await settled(session["id"])

    first, second = cli_log["clients"]
    assert changed.status_code == 200
    assert (changed.json()["model"], changed.json()["live"]) == ("opus", False)
    assert first.disconnected is True
    assert (second.options.resume, second.options.model, second.options.permission_mode) == ("cli-1", "opus", "acceptEdits")


async def test_the_session_takes_only_its_chosen_servers_unless_told_to_inherit(client, live, tmp_path, cli_log):
    """The person's own servers (mail, trackers) reach the agent only when the session asks for them."""
    strict = await _session(client, tmp_path, mcp_servers=["workbench"])
    inheriting = await _session(client, tmp_path, inherit_mcp=True)

    for session in (strict, inheriting):
        await _turn(client, session["id"])
        await settled(session["id"])

    first, second = cli_log["clients"]
    assert (strict["inherit_mcp"], inheriting["inherit_mcp"]) == (False, True)
    assert first.options.strict_mcp_config is True
    assert second.options.strict_mcp_config is False


async def test_a_failed_start_is_shown_in_the_feed(client, live, tmp_path, cli_log):
    cli_log["refuse_connect"] = "claude is not logged in"
    session = await _session(client, tmp_path)

    await _turn(client, session["id"])
    await settled(session["id"])
    detail = (await client.get(f"{_BASE}/sessions/{session['id']}")).json()

    assert [event["type"] for event in detail["events"]] == ["prompt", "error"]
    assert "claude is not logged in" in detail["events"][1]["payload"]["text"]
    assert (detail["turns"][0]["status"], detail["session"]["status"], detail["session"]["live"]) == ("error", "error", False)


async def test_the_mcp_servers_go_through_a_private_file_not_argv(client, live, tmp_path, cli_log):
    session = await _session(client, tmp_path, mcp_servers=["workbench"], workspace="WORKSPACE@ABCDEF0123")
    await _turn(client, session["id"])
    await settled(session["id"])
    config_file = Path(cli_log["clients"][0].options.mcp_servers)

    servers = json.loads(config_file.read_text(encoding="utf-8"))["mcpServers"]
    mode = config_file.stat().st_mode & 0o777
    await client.post(f"{_BASE}/sessions/{session['id']}/stop")

    workbench = servers["workbench"]
    assert workbench["url"] == "http://127.0.0.1:22240/mcp/workbench/"
    assert workbench["headers"]["Authorization"] == "Bearer secret"
    assert workbench["headers"]["x-workbench-workspace"] == "WORKSPACE@ABCDEF0123"
    assert workbench["headers"]["x-workbench-session"].startswith("claude_code-")
    assert mode == 0o600
    assert not config_file.exists()


async def test_refusals_carry_their_codes(client, live, tmp_path):
    session = await _session(client, tmp_path)

    empty = await client.post(f"{_BASE}/sessions/{session['id']}/turns", json={"text": "   "})
    missing = await client.get(f"{_BASE}/sessions/999")
    not_pending = await client.post(f"{_BASE}/sessions/{session['id']}/permissions/x", json={"allow": True})

    assert (empty.status_code, empty.json()["code"]) == (422, TURN_EMPTY)
    assert (missing.status_code, missing.json()["code"]) == (404, SESSION_NOT_FOUND)
    assert (not_pending.status_code, not_pending.json()["code"]) == (409, PERMISSION_NOT_PENDING)


async def test_deleting_a_session_stops_its_process_and_removes_its_rows(client, live, tmp_path, cli_log):
    session = await _session(client, tmp_path)
    await _turn(client, session["id"])
    await settled(session["id"])

    deleted = await client.delete(f"{_BASE}/sessions/{session['id']}")

    assert deleted.status_code == 204
    assert cli_log["clients"][0].disconnected is True
    assert (await client.get(f"{_BASE}/sessions/{session['id']}")).status_code == 404
