"""apps/app.mcp_stdio: the shim — code resolution, backend detect/spawn, browser, proxy.

Launching the backend itself and polling for readiness live in `src/core/backend_launch.py`
(shared with the updater) — their tests sit alongside, `tests/core/test_backend_launch.py`.
"""

from __future__ import annotations

import subprocess
import types
from datetime import datetime

import pytest

from src.apps.app import mcp_stdio
from src.core import backend_launch
from src.core.backend_launch import BackendHealth
from src.core.maintenance import MaintenanceFlag


def _cfg(**over):
    base = dict(
        server_host="127.0.0.1", server_port=12200, app_log_level="INFO",
        mcp_token="", mcp_stdio_code="", mcp_stdio_start_worker=False,
        mcp_stdio_boot_timeout=30, mcp_stdio_open_browser=True, mcp_workspace="",
    )
    return types.SimpleNamespace(**{**base, **over})


@pytest.fixture(autouse=True)
def no_maintenance_flag(monkeypatch):
    """The shim reads the flag on the live machine — tests must not depend on whether an update
    is running there; the test of the gate itself overrides this with its own value."""
    monkeypatch.setattr(mcp_stdio.maintenance, "active", lambda: None)


@pytest.fixture(autouse=True)
def no_client_session_env(monkeypatch):
    """The suite is often run from inside an agent's own session, which puts its conversation id
    in the environment — and every connection in a test would share it. The tests of that source
    set the variable themselves."""
    for name in mcp_stdio._SESSION_ID_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.mark.pure
def test_resolve_code_prefers_config():
    assert mcp_stdio._resolve_code(_cfg(mcp_stdio_code="explicit")) == "explicit"


@pytest.mark.pure
def test_resolve_code_picks_sole_mounted_server(monkeypatch):
    """Empty → the only server the modules mount.

    The module list is monkeypatched rather than taken live: the build already has two servers,
    and a test of the "only one, so that one" rule must not break every time a third is added.
    """
    monkeypatch.setattr(
        "src.apps.app.modules.build_modules",
        lambda: [types.SimpleNamespace(mcp_servers={"only": object()})],
    )
    assert mcp_stdio._resolve_code(_cfg()) == "only"


@pytest.mark.pure
def test_resolve_code_opens_workbench_when_several_are_mounted(monkeypatch):
    """Several servers and no code named — ``workbench``, whatever else is mounted.

    Every client config issued while ``workbench`` was the only server carries a bare
    ``--mcp-stdio``; a second server must not make those stop connecting. The list is set here, so
    the rule does not depend on what the build happens to mount.
    """
    monkeypatch.setattr(
        "src.apps.app.modules.build_modules",
        lambda: [
            types.SimpleNamespace(mcp_servers={"research": object(), "workbench": object()}),
            types.SimpleNamespace(mcp_servers={"third": object()}),
        ],
    )
    assert mcp_stdio._resolve_code(_cfg()) == "workbench"
    assert mcp_stdio._resolve_code(_cfg(mcp_stdio_code="research")) == "research"


@pytest.mark.pure
def test_resolve_code_refuses_loudly_when_several_are_mounted_without_workbench(monkeypatch):
    """Several servers and none of them ``workbench`` — any pick would be a guess, so the shim
    refuses and names the setting: otherwise "Connection Failed" explains nothing."""
    monkeypatch.setattr(
        "src.apps.app.modules.build_modules",
        lambda: [
            types.SimpleNamespace(mcp_servers={"first": object()}),
            types.SimpleNamespace(mcp_servers={"second": object()}),
        ],
    )
    with pytest.raises(RuntimeError, match="MCP_STDIO_CODE"):
        mcp_stdio._resolve_code(_cfg())


@pytest.mark.pure
def test_the_build_s_bare_shim_opens_workbench_and_a_named_one_research():
    """The live module list: ``--mcp-stdio`` without a code keeps the issued configs on
    ``workbench``, ``--mcp-stdio=research`` opens the research server."""
    from src.apps.app.modules import build_modules

    mounted = [code for module in build_modules() for code in module.mcp_servers]

    assert mounted == ["workbench", "research"]
    assert mcp_stdio._resolve_code(_cfg()) == "workbench"
    assert mcp_stdio._resolve_code(_cfg(mcp_stdio_code="research")) == "research"


@pytest.mark.pure
def test_proxy_introduces_the_connection_with_a_session_header():
    """The shim introduces itself to the backend: without this header agent sessions are
    indistinguishable."""
    from src.core.mcp_headers import MCP_SESSION_HEADER, MCP_WORKSPACE_HEADER

    headers = mcp_stdio._session_headers(_cfg())

    assert headers[MCP_SESSION_HEADER]
    # No workspace in the config — so no default header either: the backend would read an empty
    # value as "configured as empty", which is a different state.
    assert MCP_WORKSPACE_HEADER not in headers


@pytest.mark.pure
def test_each_connection_gets_its_own_session_id():
    """A key per process, not per installation: two clients — two independent sessions."""
    first = mcp_stdio._session_headers(_cfg())
    second = mcp_stdio._session_headers(_cfg())

    from src.core.mcp_headers import MCP_SESSION_HEADER

    assert first[MCP_SESSION_HEADER] != second[MCP_SESSION_HEADER]


@pytest.mark.pure
def test_a_restarted_shim_keeps_the_conversation_key(monkeypatch):
    """The PyCharm plugin starts a new shim between user turns: the binding survives only if the
    next shim of the same conversation comes back under the same key."""
    from src.core.mcp_headers import MCP_SESSION_HEADER

    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "4aebbef3-0bd3-43b8-9a5e-1d556e4b04c3")
    first = mcp_stdio._session_headers(_cfg())
    second = mcp_stdio._session_headers(_cfg())

    assert first[MCP_SESSION_HEADER] == "4aebbef3-0bd3-43b8-9a5e-1d556e4b04c3"
    assert second[MCP_SESSION_HEADER] == first[MCP_SESSION_HEADER]


@pytest.mark.pure
def test_different_conversations_stay_apart(monkeypatch):
    from src.core.mcp_headers import MCP_SESSION_HEADER

    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "first-conversation")
    first = mcp_stdio._session_headers(_cfg())
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "second-conversation")
    second = mcp_stdio._session_headers(_cfg())

    assert first[MCP_SESSION_HEADER] != second[MCP_SESSION_HEADER]


@pytest.mark.pure
def test_a_blank_conversation_id_falls_back_to_a_random_key(monkeypatch):
    """An empty or whitespace value is "not named", not a key every such client would share."""
    from src.core.mcp_headers import MCP_SESSION_HEADER

    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "  ")
    first = mcp_stdio._session_headers(_cfg())
    second = mcp_stdio._session_headers(_cfg())

    assert first[MCP_SESSION_HEADER].strip()
    assert first[MCP_SESSION_HEADER] != second[MCP_SESSION_HEADER]


@pytest.mark.pure
def test_the_first_named_source_wins(monkeypatch):
    """The list is ordered: with several clients' variables set, the earlier one is the key."""
    from src.core.mcp_headers import MCP_SESSION_HEADER

    monkeypatch.setattr(mcp_stdio, "_SESSION_ID_ENV", ("PRIMARY_ID", "SECONDARY_ID"))
    monkeypatch.setenv("SECONDARY_ID", "secondary")
    assert mcp_stdio._session_headers(_cfg())[MCP_SESSION_HEADER] == "secondary"

    monkeypatch.setenv("PRIMARY_ID", "primary")
    assert mcp_stdio._session_headers(_cfg())[MCP_SESSION_HEADER] == "primary"


@pytest.mark.pure
def test_configured_workspace_rides_along():
    from src.core.mcp_headers import MCP_WORKSPACE_HEADER

    headers = mcp_stdio._session_headers(_cfg(mcp_workspace="WORKSPACE@18e948522f"))

    assert headers[MCP_WORKSPACE_HEADER] == "WORKSPACE@18e948522f"


@pytest.mark.pure
def test_spawn_backend_command_env_and_detached(monkeypatch, tmp_path):
    rec = {}

    def _fake_popen(cmd, **kw):
        rec["cmd"] = cmd
        rec["kw"] = kw

    monkeypatch.setattr(backend_launch.subprocess, "Popen", _fake_popen)
    monkeypatch.setattr(mcp_stdio, "_backend_log_path", lambda c: tmp_path / "backend.log")

    mcp_stdio._spawn_backend(_cfg(mcp_stdio_start_worker=False))

    assert rec["cmd"][1].endswith("/app.py")
    assert "--backend" in rec["cmd"]
    assert "--worker" not in rec["cmd"]
    assert rec["kw"]["env"]["SERVER_ENABLED"] == "true"
    assert rec["kw"]["env"]["WORKER_ENABLED"] == "false"
    assert rec["kw"]["env"]["SERVER_HOT_RELOAD"] == "false"
    assert rec["kw"]["start_new_session"] is True
    assert rec["kw"]["stdin"] is subprocess.DEVNULL


@pytest.mark.pure
def test_spawn_backend_adds_worker_when_enabled(monkeypatch, tmp_path):
    rec = {}
    monkeypatch.setattr(
        backend_launch.subprocess, "Popen", lambda cmd, **kw: rec.update(cmd=cmd, kw=kw)
    )
    monkeypatch.setattr(mcp_stdio, "_backend_log_path", lambda c: tmp_path / "backend.log")

    mcp_stdio._spawn_backend(_cfg(mcp_stdio_start_worker=True))

    assert "--worker" in rec["cmd"]
    assert rec["kw"]["env"]["WORKER_ENABLED"] == "true"


@pytest.mark.pure
def test_ensure_backend_noop_when_alive(monkeypatch):
    calls = []
    monkeypatch.setattr(mcp_stdio, "probe_health", lambda c: BackendHealth("ok"))
    monkeypatch.setattr(mcp_stdio, "_spawn_backend", lambda c: calls.append("spawn"))
    monkeypatch.setattr(mcp_stdio, "_open_home", lambda c: calls.append("browser"))
    mcp_stdio._ensure_backend(_cfg())
    assert calls == []


@pytest.mark.pure
def test_ensure_backend_boots_then_opens_browser(monkeypatch):
    calls = []
    monkeypatch.setattr(mcp_stdio, "probe_health", lambda c: None)
    monkeypatch.setattr(mcp_stdio, "_spawn_backend", lambda c: calls.append("spawn"))
    monkeypatch.setattr(mcp_stdio, "wait_until_ready", lambda c, timeout: BackendHealth("ok"))
    monkeypatch.setattr(mcp_stdio, "_open_home", lambda c: calls.append("browser"))
    mcp_stdio._ensure_backend(_cfg())
    assert calls == ["spawn", "browser"]


@pytest.mark.pure
def test_ensure_backend_raises_and_skips_browser_on_timeout(monkeypatch):
    calls = []
    monkeypatch.setattr(mcp_stdio, "probe_health", lambda c: None)
    monkeypatch.setattr(mcp_stdio, "_spawn_backend", lambda c: calls.append("spawn"))
    monkeypatch.setattr(mcp_stdio, "wait_until_ready", lambda c, timeout: None)
    monkeypatch.setattr(mcp_stdio, "_open_home", lambda c: calls.append("browser"))
    with pytest.raises(RuntimeError):
        mcp_stdio._ensure_backend(_cfg())
    assert calls == ["spawn"]


@pytest.mark.pure
def test_ensure_backend_raises_when_the_spawned_backend_comes_up_degraded(monkeypatch):
    """It came up but the schema is behind: no browser, and the revisions are named."""
    calls = []
    monkeypatch.setattr(mcp_stdio, "probe_health", lambda c: None)
    monkeypatch.setattr(mcp_stdio, "_spawn_backend", lambda c: calls.append("spawn"))
    monkeypatch.setattr(
        mcp_stdio, "wait_until_ready", lambda c, timeout: BackendHealth("degraded", ("rem_005",))
    )
    monkeypatch.setattr(mcp_stdio, "_open_home", lambda c: calls.append("browser"))

    with pytest.raises(RuntimeError) as refusal:
        mcp_stdio._ensure_backend(_cfg())

    assert "rem_005" in str(refusal.value)
    assert calls == ["spawn"]


@pytest.mark.pure
def test_ensure_backend_fails_fast_on_degraded_backend(monkeypatch):
    """A degraded backend is alive — don't spawn a second one, name the cause and revisions."""
    calls = []
    degraded = BackendHealth("degraded", ("rem_005",))
    monkeypatch.setattr(mcp_stdio, "probe_health", lambda c: degraded)
    monkeypatch.setattr(mcp_stdio, "_spawn_backend", lambda c: calls.append("spawn"))
    monkeypatch.setattr(mcp_stdio, "wait_until_ready", lambda c, timeout: calls.append("wait"))
    monkeypatch.setattr(mcp_stdio, "_open_home", lambda c: calls.append("browser"))

    with pytest.raises(RuntimeError) as refusal:
        mcp_stdio._ensure_backend(_cfg())

    assert "degraded" in str(refusal.value)
    assert "rem_005" in str(refusal.value)
    assert calls == []


@pytest.mark.pure
def test_ensure_backend_refuses_while_an_update_holds_the_flag(monkeypatch):
    calls = []
    held = MaintenanceFlag(
        pid=4242, started_at=datetime(2026, 9, 11, 10, 0), reason="update to head"
    )
    monkeypatch.setattr(mcp_stdio.maintenance, "active", lambda: held)
    monkeypatch.setattr(mcp_stdio, "probe_health", lambda c: calls.append("probe"))
    monkeypatch.setattr(mcp_stdio, "_spawn_backend", lambda c: calls.append("spawn"))

    with pytest.raises(RuntimeError) as refusal:
        mcp_stdio._ensure_backend(_cfg())

    assert "being updated" in str(refusal.value)
    assert "4242" in str(refusal.value)
    assert "update to head" in str(refusal.value)
    assert calls == []


@pytest.mark.pure
def test_open_home_respects_toggle(monkeypatch):
    opened = []
    monkeypatch.setattr(mcp_stdio.webbrowser, "open", lambda url: opened.append(url))
    mcp_stdio._open_home(_cfg(mcp_stdio_open_browser=False))
    assert opened == []
    mcp_stdio._open_home(_cfg(server_port=8080, mcp_stdio_open_browser=True))
    assert opened == ["http://127.0.0.1:8080/"]


@pytest.mark.pure
def test_build_proxy_targets_backend_mcp_url():
    proxy = mcp_stdio._build_proxy(_cfg(server_port=8080), "research")
    assert proxy.name == "research"


@pytest.mark.pure
@pytest.mark.parametrize("era", ["legacy", "auto"])
async def test_the_bridge_hands_the_client_the_backend_s_instructions_and_release(era):
    """What the agent learns about the server comes through the bridge whole: the rules of the
    server and the application's release, not the proxy's empty instructions and the fork's
    version. ``legacy`` is the handshake today's clients speak, ``auto`` the sessionless era a
    newer client negotiates."""
    from fastmcp import Client
    from fastmcp.client.transports import FastMCPTransport
    from fastmcp.server.middleware import Middleware

    from src.core.mcp.context import McpServerContext
    from src.core.version import app_version
    from src.modules.workbench.research.server import _INSTRUCTIONS, research_mcp_server

    backend = research_mcp_server(McpServerContext(auth=None, audit=Middleware(), allowed_hosts=[]))
    bridge = mcp_stdio._proxy_over(FastMCPTransport(backend), "research")

    async with Client(bridge, mode=era) as client:
        assert client.instructions == _INSTRUCTIONS
        assert client.server_info.name == "research"
        assert client.server_info.version == app_version()


def _refusing_transport():
    """A backend that turns the bridge away, as the MCP mount answers a token it does not take."""
    from fastmcp.client.transports import StreamableHttpTransport
    from httpx2 import ASGITransport, AsyncClient

    async def refuse(scope, receive, send):
        await send({"type": "http.response.start", "status": 401, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    def factory(**kwargs):
        kwargs.pop("timeout", None)
        return AsyncClient(transport=ASGITransport(app=refuse), base_url="http://test", **kwargs)

    return StreamableHttpTransport(
        "http://test/mcp/workbench/", auth="stale-token", httpx_client_factory=factory
    )


@pytest.mark.pure
@pytest.mark.parametrize("era", ["legacy", "auto"])
async def test_the_bridge_reports_a_refusing_backend_instead_of_an_empty_server(era):
    """A backend that turns the bridge away mid-session is an error the client sees. By default
    the proxy logs the failure and lists nothing, and the agent takes the server for one that has
    no tools."""
    from fastmcp import Client
    from fastmcp.exceptions import McpError

    bridge = mcp_stdio._proxy_over(_refusing_transport(), "workbench")

    async with Client(bridge, mode=era) as client:
        with pytest.raises(McpError):
            await client.list_tools()


@pytest.mark.pure
def test_require_handshake_refuses_when_the_backend_turns_the_bridge_away(monkeypatch):
    monkeypatch.setattr(mcp_stdio, "_transport", lambda config, code: _refusing_transport())

    with pytest.raises(RuntimeError) as refusal:
        mcp_stdio._require_handshake(_cfg(), "workbench")

    assert "refused the bridge" in str(refusal.value)
    assert "MCP_TOKEN" in str(refusal.value)


@pytest.mark.pure
def test_require_handshake_passes_a_backend_that_takes_the_bridge(monkeypatch):
    from fastmcp.client.transports import FastMCPTransport
    from fastmcp.server.middleware import Middleware

    from src.core.mcp.context import McpServerContext
    from src.modules.workbench.research.server import research_mcp_server

    backend = research_mcp_server(McpServerContext(auth=None, audit=Middleware(), allowed_hosts=[]))
    monkeypatch.setattr(mcp_stdio, "_transport", lambda config, code: FastMCPTransport(backend))

    mcp_stdio._require_handshake(_cfg(), "research")


@pytest.mark.pure
def test_run_mcp_stdio_serves_nothing_when_the_handshake_is_refused(monkeypatch):
    built = []

    def refuse(config, code):
        raise RuntimeError("mcp-stdio: refused the bridge")

    monkeypatch.setattr(mcp_stdio, "_use_file_only_logging", lambda config: None)
    monkeypatch.setattr(mcp_stdio, "_ensure_backend", lambda config: None)
    monkeypatch.setattr(mcp_stdio, "_require_handshake", refuse)
    monkeypatch.setattr(mcp_stdio, "_build_proxy", lambda config, code: built.append(code))

    with pytest.raises(RuntimeError):
        mcp_stdio.run_mcp_stdio(_cfg(mcp_stdio_code="workbench"))

    assert built == []


@pytest.mark.pure
def test_file_only_logging_omits_stdout_handler():
    """The shim's factory yields a logger with no stdout handler (file only) — stdout belongs to
    MCP."""
    import logging
    import sys

    from src.core.loggers.logger_store import LoggerStore

    try:
        mcp_stdio._use_file_only_logging(_cfg())
        handlers = LoggerStore.get("mcp")._logger.handlers
        assert any(isinstance(h, logging.FileHandler) for h in handlers)
        assert not any(
            type(h) is logging.StreamHandler and getattr(h, "stream", None) is sys.stdout
            for h in handlers
        )
    finally:
        LoggerStore.reset()


@pytest.mark.pure
def test_run_mcp_stdio_boots_backend_then_runs_proxy(monkeypatch):
    calls = []
    monkeypatch.setattr(mcp_stdio, "_use_file_only_logging", lambda c: None)
    monkeypatch.setattr(mcp_stdio, "_resolve_code", lambda c: "research")
    monkeypatch.setattr(mcp_stdio, "_ensure_backend", lambda c: calls.append("ensure"))
    monkeypatch.setattr(mcp_stdio, "_require_handshake", lambda c, code: calls.append("handshake"))

    class _FakeProxy:
        def run(self, show_banner):
            calls.append(("run", show_banner))

    monkeypatch.setattr(mcp_stdio, "_build_proxy", lambda c, code: _FakeProxy())
    mcp_stdio.run_mcp_stdio(_cfg())
    assert calls == ["ensure", "handshake", ("run", False)]
