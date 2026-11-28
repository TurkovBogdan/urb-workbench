"""Live ``claude`` processes, one per session, driven by ``claude-agent-sdk``.

A session's process is born on its first message and lives with stdin open between messages: it
has passed the login and keeps the prompt cache, so the next message pays no cold start. A message
runs as a background task: the CLI's messages go into the event table as they come, the turn ends
on its ``ResultMessage``. One turn per session at a time; sessions run side by side up to
``max_live`` processes.

The process uses the CLI's own login (the person's subscription): the module reads no token. The
SDK writes ``env`` over the inherited environment and cannot remove a variable, so what the backend
inherited from a Claude host session (``CLAUDE*``, ``ANTHROPIC_*``) and its own secrets go to the
child as empty strings — the CLI treats an empty value as unset.

A permission question (``can_use_tool``) becomes an event and waits for the person's answer; an
interrupt denies what is waiting. A settings change stops the process: the next message starts a
new one with ``resume`` and the new settings. An idle process stops after ``idle_minutes``.

``claude_agent_sdk`` is imported inside the functions: the module is built in the worker too, and
the SDK pulls in the ``mcp`` package.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import shutil
import uuid
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.core.app_path import AppPath
from src.core.backend_launch import base_url
from src.core.config import Config
from src.core.loggers import get_logger
from src.core.mcp_headers import MCP_SESSION_HEADER, MCP_WORKSPACE_HEADER
from src.core.router.mcp import MCP_PREFIX
from src.core.utils.date import utc_now
from src.modules.claude_code import crud
from src.modules.claude_code.constants import (
    AUTO_TITLE_MAX,
    ERROR_MAX,
    EVENT_ASSISTANT,
    EVENT_ERROR,
    EVENT_PERMISSION,
    EVENT_PROMPT,
    EVENT_RATE_LIMIT,
    EVENT_RESULT,
    EVENT_SYSTEM,
    EVENT_USER,
    MODULE_NAME,
    PERMISSION_ALLOW,
    PERMISSION_DENY,
    PERMISSION_REQUEST,
    SESSION_STATUS_ERROR,
    SESSION_STATUS_IDLE,
    SESSION_STATUS_RUNNING,
    SESSION_STATUS_WAITING,
    TURN_STATUS_DONE,
    TURN_STATUS_ERROR,
    TURN_STATUS_INTERRUPTED,
    TURN_STATUS_RUNNING,
)
from src.modules.claude_code.models import ClaudeCodeSession, ClaudeCodeTurn

_LOG = get_logger(MODULE_NAME)

# What a Claude host (the CLI, an IDE plugin) gives its children: a backend started by the MCP
# bridge inherits it, and a nested ``claude`` would take the host's session, model and keys.
_HOST_PREFIXES = ("CLAUDE", "ANTHROPIC_")
_HOST_NAMES = frozenset({"MAX_THINKING_TOKENS"})
_SECRETS = frozenset({"MCP_TOKEN", "SECRETS_KEY", "DB_PASSWORD"})
# The SDK sets the entry point itself; a custom config dir is where the person's login lives.
_KEPT = frozenset({"CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CONFIG_DIR"})

_STDERR_LINES = 200
_DENIED = "The person declined this action in the workbench."

ClientFactory = Callable[[Any], Any]


class SessionBusy(RuntimeError):
    """A turn of the session is running."""


class TurnNotRunning(RuntimeError):
    """Nothing to interrupt."""


class PermissionNotPending(LookupError):
    """No such question is waiting."""


class LiveLimit(RuntimeError):
    """Every live process is busy with a turn."""


def child_env(environ: Mapping[str, str] = os.environ) -> dict[str, str]:
    """The variables to blank in the child's environment, plus the empty keys of the subscription."""
    blank = {
        name: ""
        for name in environ
        if name not in _KEPT
        and (name.startswith(_HOST_PREFIXES) or name in _HOST_NAMES or name in _SECRETS)
    }
    return {**blank, "ANTHROPIC_API_KEY": "", "ANTHROPIC_AUTH_TOKEN": ""}


def _jsonable(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str))


_BLOCK_TYPES = {
    "TextBlock": "text",
    "ThinkingBlock": "thinking",
    "ToolUseBlock": "tool_use",
    "ToolResultBlock": "tool_result",
    "ServerToolUseBlock": "server_tool_use",
    "ServerToolResultBlock": "server_tool_result",
}


def _block(block: Any) -> dict[str, Any]:
    data = dataclasses.asdict(block) if dataclasses.is_dataclass(block) else {"value": block}
    # The thinking signature is for replaying the turn to the API; the feed has no use for it.
    data.pop("signature", None)
    return {"type": _BLOCK_TYPES.get(type(block).__name__, type(block).__name__), **data}


def _content(content: Any) -> Any:
    return content if isinstance(content, str) else [_block(item) for item in content]


def event_of(message: Any) -> tuple[str, str | None, str | None, dict[str, Any]] | None:
    """An SDK message → ``(type, subtype, parent_tool_use_id, payload)``; ``None`` — not kept."""
    kind = type(message).__name__
    if kind == "AssistantMessage":
        payload = {"model": message.model, "content": _content(message.content), "error": message.error}
        return EVENT_ASSISTANT, None, message.parent_tool_use_id, _jsonable(payload)
    if kind == "UserMessage":
        return EVENT_USER, None, message.parent_tool_use_id, _jsonable({"content": _content(message.content)})
    if kind == "ResultMessage":
        return EVENT_RESULT, message.subtype, None, _jsonable(dataclasses.asdict(message))
    if kind == "StreamEvent":
        return None
    if kind == "RateLimitEvent":
        return EVENT_RATE_LIMIT, None, None, _jsonable(dataclasses.asdict(message))
    if kind == "SystemMessage" or isinstance(getattr(message, "data", None), dict):
        return EVENT_SYSTEM, getattr(message, "subtype", None), None, _jsonable(message.data)
    data = dataclasses.asdict(message) if dataclasses.is_dataclass(message) else {"repr": repr(message)}
    return EVENT_SYSTEM, kind, None, _jsonable(data)


@dataclass
class _Pending:
    request_id: str
    tool_name: str
    tool_input: dict[str, Any]
    title: str | None
    future: asyncio.Future[bool]


@dataclass
class _Live:
    client: Any
    config_file: Path | None
    stderr: deque[str] = field(default_factory=lambda: deque(maxlen=_STDERR_LINES))
    idle: asyncio.TimerHandle | None = None


class ClaudeCodeRuntime:
    def __init__(self, client_factory: ClientFactory | None = None) -> None:
        self._client_factory = client_factory
        self._config: Config | None = None
        self._server_codes: Callable[[], Iterable[str]] = lambda: ()
        self._cli_path = ""
        self.default_model = ""
        self.default_permission_mode = "default"
        self._idle_seconds = 30 * 60
        self._max_live = 4
        self._live: dict[int, _Live] = {}
        self._turns: dict[int, asyncio.Task[None]] = {}
        # Sessions between the busy check and the turn's task: two messages sent at once must not
        # both pass the check while the first one writes its turn.
        self._starting: set[int] = set()
        self._turn_ids: dict[int, int] = {}
        self._pending: dict[int, dict[str, _Pending]] = {}
        self._interrupted: set[int] = set()
        # The loop keeps only weak references to tasks: an idle stop without a strong one may vanish.
        self._background: set[asyncio.Task[None]] = set()

    # ── wiring ──────────────────────────────────────────────────────────

    def bind(self, config: Config, server_codes: Callable[[], Iterable[str]]) -> None:
        self._config = config
        self._server_codes = server_codes

    def use_client_factory(self, factory: ClientFactory | None) -> None:
        self._client_factory = factory

    def apply_settings(self, store: Any) -> None:
        self._cli_path = str(store.cli_path or "")
        self.default_model = str(store.default_model or "")
        self.default_permission_mode = str(store.default_permission_mode)
        self._idle_seconds = int(store.idle_minutes) * 60
        self._max_live = int(store.max_live)

    def server_codes(self) -> set[str]:
        return set(self._server_codes())

    def cli_path(self) -> str | None:
        """The binary the next process runs: the setting, else what the SDK would find itself."""
        if self._cli_path:
            return self._cli_path
        found = shutil.which("claude")
        if found:
            return found
        local = Path.home() / ".local" / "bin" / "claude"
        return str(local) if local.exists() else None

    # ── state ───────────────────────────────────────────────────────────

    def is_live(self, session_id: int) -> bool:
        return session_id in self._live

    def is_running(self, session_id: int) -> bool:
        return session_id in self._turns or session_id in self._starting

    def pending(self, session_id: int) -> list[dict[str, Any]]:
        return [
            {"request_id": item.request_id, "tool_name": item.tool_name, "input": item.tool_input, "title": item.title}
            for item in self._pending.get(session_id, {}).values()
        ]

    # ── commands ────────────────────────────────────────────────────────

    async def start_turn(self, session: ClaudeCodeSession, prompt: str) -> ClaudeCodeTurn:
        if self.is_running(session.id):
            raise SessionBusy(f"Session {session.id} is running a turn")
        self._starting.add(session.id)
        try:
            if not self.is_live(session.id):
                await self._make_room()
            turn = await crud.turn_create(session.id, prompt, TURN_STATUS_RUNNING)
            await crud.event_add(session.id, turn.id, EVENT_PROMPT, {"text": prompt})
            state: dict[str, Any] = {"status": SESSION_STATUS_RUNNING, "error": None, "last_activity_at": utc_now()}
            if not session.title:
                state["title"] = " ".join(prompt.split())[:AUTO_TITLE_MAX]
            await crud.session_set_state(session.id, **state)
            self._turn_ids[session.id] = turn.id
            self._turns[session.id] = asyncio.create_task(self._run(session.id, turn.id, prompt))
        finally:
            self._starting.discard(session.id)
        return turn

    async def interrupt(self, session_id: int) -> None:
        if not self.is_running(session_id):
            raise TurnNotRunning(f"Session {session_id} runs no turn")
        self._interrupted.add(session_id)
        self._deny_pending(session_id)
        live = self._live.get(session_id)
        if live is not None:
            await live.client.interrupt()

    def answer(self, session_id: int, request_id: str, allow: bool) -> None:
        item = self._pending.get(session_id, {}).get(request_id)
        if item is None or item.future.done():
            raise PermissionNotPending(f"No question {request_id!r} is waiting in session {session_id}")
        item.future.set_result(allow)

    async def stop(self, session_id: int) -> None:
        """Stop the session's process; a running turn is cancelled first."""
        task = self._turns.get(session_id)
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        await self._disconnect(session_id)

    async def shutdown(self) -> None:
        for session_id in list(self._turns) + list(self._live):
            await self.stop(session_id)

    async def recover(self) -> None:
        """Close what a stopped process left open: its turns ran with it."""
        for turn in await crud.turns_left_running(TURN_STATUS_RUNNING):
            await crud.turn_finish(turn.id, status=TURN_STATUS_INTERRUPTED, error="The backend stopped during the turn")
            await crud.session_set_state(turn.session_id, status=SESSION_STATUS_IDLE)

    # ── the turn ────────────────────────────────────────────────────────

    async def _run(self, session_id: int, turn_id: int, prompt: str) -> None:
        result: Any = None
        try:
            live = await self._connected(session_id)
            await live.client.query(prompt)
            async for message in live.client.receive_response():
                await self._record(session_id, turn_id, message)
                if type(message).__name__ == "ResultMessage":
                    result = message
            await self._finish(session_id, turn_id, result)
        except asyncio.CancelledError:
            await crud.turn_finish(turn_id, status=TURN_STATUS_INTERRUPTED, error="The process was stopped")
            await crud.session_set_state(session_id, status=SESSION_STATUS_IDLE)
            raise
        except Exception as exc:  # noqa: BLE001 — a failed turn is shown in the feed, not raised
            text = self._failure_text(session_id, exc)
            _LOG.warning("session %s: turn %s failed: %s", session_id, turn_id, text)
            await crud.event_add(session_id, turn_id, EVENT_ERROR, {"text": text})
            await crud.turn_finish(turn_id, status=TURN_STATUS_ERROR, is_error=True, error=text)
            await crud.session_set_state(session_id, status=SESSION_STATUS_ERROR, error=text)
            await self._disconnect(session_id)
        finally:
            self._turns.pop(session_id, None)
            self._turn_ids.pop(session_id, None)
            self._interrupted.discard(session_id)
            self._deny_pending(session_id)
            self._arm_idle(session_id)

    async def _finish(self, session_id: int, turn_id: int, result: Any) -> None:
        interrupted = session_id in self._interrupted
        if result is None:
            status = TURN_STATUS_INTERRUPTED if interrupted else TURN_STATUS_ERROR
            await crud.turn_finish(turn_id, status=status, is_error=not interrupted, error="The stream ended without a result")
        else:
            status = TURN_STATUS_INTERRUPTED if interrupted else (TURN_STATUS_ERROR if result.is_error else TURN_STATUS_DONE)
            await crud.turn_finish(
                turn_id,
                status=status,
                result_subtype=result.subtype,
                stop_reason=result.stop_reason,
                is_error=bool(result.is_error),
                num_turns=result.num_turns,
                duration_ms=result.duration_ms,
                duration_api_ms=result.duration_api_ms,
                total_cost_usd=result.total_cost_usd,
                usage=_jsonable(result.usage) if result.usage is not None else None,
            )
        state: dict[str, Any] = {"status": SESSION_STATUS_IDLE, "last_activity_at": utc_now()}
        if result is not None and result.session_id:
            state["cli_session_id"] = result.session_id
        await crud.session_set_state(session_id, **state)

    async def _record(self, session_id: int, turn_id: int, message: Any) -> None:
        event = event_of(message)
        if event is None:
            return
        type_, subtype, parent, payload = event
        await crud.event_add(session_id, turn_id, type_, payload, subtype=subtype, parent_tool_use_id=parent)

    def _failure_text(self, session_id: int, exc: BaseException) -> str:
        live = self._live.get(session_id)
        tail = "\n".join(list(live.stderr)[-20:]) if live is not None else ""
        text = f"{type(exc).__name__}: {exc}"
        return (f"{text}\n{tail}" if tail else text)[:ERROR_MAX]

    # ── the process ─────────────────────────────────────────────────────

    async def _connected(self, session_id: int) -> _Live:
        live = self._live.get(session_id)
        if live is not None:
            if live.idle is not None:
                live.idle.cancel()
                live.idle = None
            return live
        session = await crud.session_get(session_id)
        if session is None:
            raise LookupError(f"Session {session_id} is gone")
        config_file = self._mcp_config_file(session)
        live = _Live(client=None, config_file=config_file)
        options = self._options(session, config_file, live)
        live.client = (self._client_factory or _sdk_client)(options)
        self._live[session_id] = live
        try:
            await live.client.connect()
        except BaseException:
            self._live.pop(session_id, None)
            _remove(config_file)
            raise
        return live

    def _options(self, session: ClaudeCodeSession, config_file: Path | None, live: _Live) -> Any:
        from claude_agent_sdk import ClaudeAgentOptions

        system_prompt: dict[str, Any] = {"type": "preset", "preset": "claude_code"}
        if session.system_prompt_append:
            system_prompt["append"] = session.system_prompt_append
        return ClaudeAgentOptions(
            cli_path=self._cli_path or None,
            cwd=session.cwd,
            model=session.model or None,
            permission_mode=session.permission_mode,
            resume=session.cli_session_id,
            mcp_servers=config_file if config_file is not None else {},
            strict_mcp_config=not session.inherit_mcp,
            can_use_tool=self._permission_callback(session.id),
            system_prompt=system_prompt,
            setting_sources=["user", "project", "local"],
            env=child_env(),
            stderr=live.stderr.append,
        )

    def _mcp_config_file(self, session: ClaudeCodeSession) -> Path | None:
        """The installation's servers the session switched on, as a file: in argv the bearer token
        would be in every process listing."""
        codes = [code for code in session.mcp_servers if code in self.server_codes()]
        if not codes or self._config is None:
            return None
        headers = {MCP_SESSION_HEADER: f"{MODULE_NAME}-{session.mcp_key}"}
        if self._config.mcp_token:
            headers["Authorization"] = f"Bearer {self._config.mcp_token}"
        if session.workspace:
            headers[MCP_WORKSPACE_HEADER] = session.workspace
        root = base_url(self._config)
        servers = {
            code: {"type": "http", "url": f"{root}{MCP_PREFIX}/{code}/", "headers": headers} for code in codes
        }
        folder = AppPath.from_root().tmp / MODULE_NAME
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"mcp-{session.id}-{uuid.uuid4().hex}.json"
        path.touch(mode=0o600)
        path.write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
        return path

    async def _make_room(self) -> None:
        if len(self._live) < self._max_live:
            return
        idle = [session_id for session_id in self._live if session_id not in self._turns]
        if not idle:
            raise LiveLimit(f"All {self._max_live} live processes are running turns")
        await self._disconnect(idle[0])

    async def _disconnect(self, session_id: int) -> None:
        live = self._live.pop(session_id, None)
        if live is None:
            return
        if live.idle is not None:
            live.idle.cancel()
        try:
            await live.client.disconnect()
        except Exception as exc:  # noqa: BLE001 — a process gone already is stopped all the same
            _LOG.warning("session %s: disconnect failed: %s", session_id, exc)
        finally:
            _remove(live.config_file)

    def _arm_idle(self, session_id: int) -> None:
        live = self._live.get(session_id)
        if live is None:
            return
        if live.idle is not None:
            live.idle.cancel()
        live.idle = asyncio.get_running_loop().call_later(self._idle_seconds, self._spawn_idle_stop, session_id)

    def _spawn_idle_stop(self, session_id: int) -> None:
        task = asyncio.get_running_loop().create_task(self._idle_stop(session_id))
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _idle_stop(self, session_id: int) -> None:
        if not self.is_running(session_id):
            await self._disconnect(session_id)

    # ── permissions ─────────────────────────────────────────────────────

    def _permission_callback(self, session_id: int) -> Callable[..., Any]:
        async def can_use_tool(tool_name: str, tool_input: dict[str, Any], context: Any) -> Any:
            from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

            turn_id = self._turn_ids.get(session_id)
            request_id = getattr(context, "tool_use_id", None) or uuid.uuid4().hex
            future: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
            title = getattr(context, "title", None)
            await crud.event_add(
                session_id,
                turn_id,
                EVENT_PERMISSION,
                _jsonable({"request_id": request_id, "tool_name": tool_name, "input": tool_input, "title": title}),
                subtype=PERMISSION_REQUEST,
            )
            await crud.session_set_state(session_id, status=SESSION_STATUS_WAITING)
            # Shown to the page only once the session says it waits: the question and the status
            # come in one read.
            self._pending.setdefault(session_id, {})[request_id] = _Pending(
                request_id, tool_name, tool_input, title, future
            )
            if session_id in self._interrupted:
                future.set_result(False)
            try:
                allow = await future
            finally:
                self._pending.get(session_id, {}).pop(request_id, None)
            await crud.event_add(
                session_id,
                turn_id,
                EVENT_PERMISSION,
                {"request_id": request_id, "tool_name": tool_name},
                subtype=PERMISSION_ALLOW if allow else PERMISSION_DENY,
            )
            if self.is_running(session_id) and not self._pending.get(session_id):
                await crud.session_set_state(session_id, status=SESSION_STATUS_RUNNING)
            if allow:
                return PermissionResultAllow(updated_input=tool_input)
            return PermissionResultDeny(message=_DENIED, interrupt=session_id in self._interrupted)

        return can_use_tool

    def _deny_pending(self, session_id: int) -> None:
        for item in self._pending.get(session_id, {}).values():
            if not item.future.done():
                item.future.set_result(False)


def _sdk_client(options: Any) -> Any:
    from claude_agent_sdk import ClaudeSDKClient

    return ClaudeSDKClient(options=options)


def _remove(path: Path | None) -> None:
    if path is not None:
        path.unlink(missing_ok=True)


runtime = ClaudeCodeRuntime()

__all__ = [
    "ClaudeCodeRuntime",
    "LiveLimit",
    "PermissionNotPending",
    "SessionBusy",
    "TurnNotRunning",
    "child_env",
    "event_of",
    "runtime",
]
