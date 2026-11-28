"""``claude_code`` pieces without a database: the child's environment and the events kept from the
SDK's messages."""

from __future__ import annotations

import pytest
from claude_agent_sdk import AssistantMessage, StreamEvent, TextBlock, ThinkingBlock, ToolResultBlock, ToolUseBlock, UserMessage

from src.modules.claude_code.runtime import child_env, event_of

pytestmark = pytest.mark.pure


def test_the_child_environment_blanks_what_a_claude_host_and_the_installation_gave():
    inherited = {
        "PATH": "/usr/bin",
        "HOME": "/home/me",
        "CLAUDECODE": "1",
        "CLAUDE_CODE_SESSION_ID": "host-session",
        "CLAUDE_CODE_ENTRYPOINT": "cli",
        "CLAUDE_CONFIG_DIR": "/home/me/.claude-work",
        "ANTHROPIC_MODEL": "claude-host-model",
        "MAX_THINKING_TOKENS": "1000",
        "MCP_TOKEN": "secret",
    }

    env = child_env(inherited)

    assert env == {
        "CLAUDECODE": "",
        "CLAUDE_CODE_SESSION_ID": "",
        "ANTHROPIC_MODEL": "",
        "MAX_THINKING_TOKENS": "",
        "MCP_TOKEN": "",
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_AUTH_TOKEN": "",
    }


def test_an_assistant_message_keeps_its_blocks_without_the_thinking_signature():
    message = AssistantMessage(
        content=[
            ThinkingBlock(thinking="hmm", signature="sig"),
            TextBlock(text="hi"),
            ToolUseBlock(id="t1", name="Read", input={"file_path": "a"}),
        ],
        model="claude-test",
        parent_tool_use_id="agent-1",
    )

    type_, subtype, parent, payload = event_of(message)

    assert (type_, subtype, parent) == ("assistant", None, "agent-1")
    assert payload["content"] == [
        {"type": "thinking", "thinking": "hmm"},
        {"type": "text", "text": "hi"},
        {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "a"}},
    ]


def test_a_tool_result_comes_as_a_user_event_and_a_stream_delta_is_not_kept():
    message = UserMessage(content=[ToolResultBlock(tool_use_id="t1", content="text", is_error=False)])

    assert event_of(message)[3] == {
        "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "text", "is_error": False}]
    }
    assert event_of(StreamEvent(uuid="u", session_id="s", event={})) is None
