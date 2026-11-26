"""The chat feed (``features/llm_providers/timeline.ts``) — run in Node, not read as text.

The feed is built from the journal: turns by ``turn_index``, tool calls inside their turn with
their results, refusals by the call's ``turn_index``, and for calls older than that column by the old
rule «the i-th call answers the i-th message». A turn with calls followed by neither a model turn nor
a refusal is interrupted, unless a turn is running now. Where the system prompt recorded by the calls
changed, a mark stands before the message. The module has no runtime imports, Node 22 runs it itself
(``--experimental-strip-types``); no Node — skipped.
"""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from src.core.app_path import project_root

pytestmark = pytest.mark.pure

TIMELINE = project_root() / "web" / "src" / "features" / "llm_providers" / "timeline.ts"

SCRIPT = """
import { buildTimeline, prettyText } from '%(timeline)s'

const AT = '2026-11-24 10:00:00'
const user = (id, turn, text) => ({
  id, completion_id: null, turn_index: turn, role: 'user', kind: 'text', content: { type: 'text', text },
  position: 0, tool_call_id: null, tool_name: null, created_at: AT,
})
const said = (id, turn, completion, text, position = 0) => ({
  id, completion_id: completion, turn_index: turn, role: 'assistant', kind: 'text',
  content: { type: 'text', text }, position, tool_call_id: null, tool_name: null, created_at: AT,
})
const call = (id, turn, completion, name, input, position = 0) => ({
  id, completion_id: completion, turn_index: turn, role: 'assistant', kind: 'tool_use',
  content: { type: 'tool_use', id: `c-${id}`, name, input }, position, tool_call_id: `c-${id}`,
  tool_name: name, created_at: AT,
})
const done = (id, turn = null, model = 'grok') => ({
  id, turn_index: turn, provider: 'xai', model, status: 'ok', finish_reason: 'stop', error: null,
  error_type: null, provider_response_id: null, usage: {}, duration_ms: 1, created_at: AT,
})
const failed = (id, turn = null) => ({
  ...done(id, turn), status: 'error', finish_reason: null, error: `boom ${id}`, error_type: 'server',
})
const under = (completion, code) => ({ ...completion, system_prompt: code })
const result = (blockId, content, isError = false) => ({
  block_id: blockId, content, is_error: isError, duration_ms: 7, created_at: AT,
})

const shape = (items) => items.map(item => {
  if (item.kind === 'assistant') {
    return { kind: item.kind, text: item.text, model: item.model,
      calls: item.calls.map(c => ({ name: c.name, input: c.input, result: c.result && c.result.content, error: c.result ? c.result.is_error : null })) }
  }
  if (item.kind === 'failed') return { kind: item.kind, error: item.error }
  if (item.kind === 'user') return { kind: item.kind, text: item.text }
  if (item.kind === 'prompt') return { kind: item.kind, code: item.code }
  return { kind: item.kind }
})

const cases = {
  legacy: buildTimeline({
    completions: [done(1), failed(2), done(3)],
    blocks: [user(1, 0, 'a'), said(2, 1, 1, 'A'), user(3, 2, 'b'), user(4, 3, 'c'), said(5, 4, 3, 'C')],
    tool_results: [],
  }),
  loopFailure: buildTimeline({
    completions: [done(1, 1), failed(2, 2)],
    blocks: [user(1, 0, 'go'), call(2, 1, 1, 'kit__echo', { text: 'x' })],
    tool_results: [result(2, 'x')],
  }),
  firstCallFailure: buildTimeline({
    completions: [failed(1, 1)],
    blocks: [user(1, 0, 'go')],
    tool_results: [],
  }),
  failureThenNewReply: buildTimeline({
    completions: [failed(1, 1), done(2, 2)],
    blocks: [user(1, 0, 'go'), user(2, 1, 'again'), said(3, 2, 2, 'ok')],
    tool_results: [],
  }),
  interrupted: buildTimeline({
    completions: [done(1, 1)],
    blocks: [user(1, 0, 'go'), call(2, 1, 1, 'kit__echo', { text: 'x' })],
    tool_results: [result(2, 'x')],
  }),
  running: buildTimeline({
    completions: [done(1, 1)],
    blocks: [user(1, 0, 'go'), call(2, 1, 1, 'kit__echo', { text: 'x' })],
    tool_results: [],
  }, { running: true }),
  limitThenReply: buildTimeline({
    completions: [done(1, 1), done(2, 3)],
    blocks: [user(1, 0, 'go'), call(2, 1, 1, 'kit__echo', { text: 'x' }), user(3, 2, 'go on'), said(4, 3, 2, 'ok')],
    tool_results: [result(2, 'x')],
  }),
  chain: buildTimeline({
    completions: [done(1, 1), done(2, 2, 'grok-r'), done(3, 3)],
    blocks: [
      user(1, 0, 'go'),
      said(2, 1, 1, 'looking', 0), call(3, 1, 1, 'kit__echo', { text: 'one' }, 1), call(4, 1, 1, 'kit__refuse', {}, 2),
      call(5, 2, 2, 'kit__echo', { text: 'two' }),
      said(6, 3, 3, 'done'),
    ],
    tool_results: [result(3, 'one'), result(4, 'refused', true), result(5, 'two')],
  }),
  noResult: buildTimeline({
    completions: [done(1, 1), failed(2, 2)],
    blocks: [user(1, 0, 'go'), call(2, 1, 1, 'kit__slow', {})],
    tool_results: [],
  }),
  promptFromStart: buildTimeline({
    completions: [under(done(1, 1), 'pirate')],
    blocks: [user(1, 0, 'hi'), said(2, 1, 1, 'Arr')],
    tool_results: [],
  }),
  noPrompt: buildTimeline({
    completions: [under(done(1, 1), '')],
    blocks: [user(1, 0, 'hi'), said(2, 1, 1, 'Hello')],
    tool_results: [],
  }),
  promptChanges: buildTimeline({
    completions: [
      under(done(1, 1), 'pirate'), under(done(2, 3), 'pirate'), under(done(3, 5), 'poet'), under(done(4, 7), ''),
    ],
    blocks: [
      user(1, 0, 'a'), said(2, 1, 1, 'A'), user(3, 2, 'b'), said(4, 3, 2, 'B'),
      user(5, 4, 'c'), said(6, 5, 3, 'C'), user(7, 6, 'd'), said(8, 7, 4, 'D'),
    ],
    tool_results: [],
  }),
  unrecorded: buildTimeline({
    completions: [done(1, 1), under(done(2, 3), null), under(done(3, 5), 'pirate')],
    blocks: [
      user(1, 0, 'a'), said(2, 1, 1, 'A'), user(3, 2, 'b'), said(4, 3, 2, 'B'), user(5, 4, 'c'), said(6, 5, 3, 'C'),
    ],
    tool_results: [],
  }),
  promptOfAFailure: buildTimeline({
    completions: [under(failed(1, 1), 'poet'), under(done(2, 2), 'poet')],
    blocks: [user(1, 0, 'go'), user(2, 1, 'again'), said(3, 2, 2, 'ok')],
    tool_results: [],
  }),
  promptOfALoop: buildTimeline({
    completions: [under(done(1, 1), 'pirate'), under(done(2, 2), 'pirate')],
    blocks: [user(1, 0, 'go'), call(2, 1, 1, 'kit__echo', { text: 'x' }), said(3, 2, 2, 'done')],
    tool_results: [result(2, 'x')],
  }),
  promptAfterInterruption: buildTimeline({
    completions: [under(done(1, 1), 'pirate'), under(done(2, 3), 'poet')],
    blocks: [user(1, 0, 'go'), call(2, 1, 1, 'kit__echo', { text: 'x' }), user(3, 2, 'next'), said(4, 3, 2, 'ok')],
    tool_results: [result(2, 'x')],
  }),
}

console.log(JSON.stringify({
  cases: Object.fromEntries(Object.entries(cases).map(([name, items]) => [name, shape(items)])),
  pretty: [prettyText('{"a":1}'), prettyText('refused: no'), prettyText({ b: [1] }), prettyText('42')],
}))
"""


@pytest.fixture(scope="module")
def results() -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run(
        [
            node,
            "--experimental-strip-types",
            "--no-warnings",
            "--input-type=module",
            "-e",
            SCRIPT % {"timeline": TIMELINE.as_uri()},
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode != 0 and "strip-types" in done.stderr:
        pytest.skip(f"this node cannot strip types: {done.stderr.strip()[:200]}")
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _kinds(results: dict, case: str) -> list[str]:
    return [item["kind"] for item in results["cases"][case]]


def test_old_failures_without_a_turn_follow_their_reply_by_order(results):
    assert _kinds(results, "legacy") == ["user", "assistant", "user", "failed", "user", "assistant"]
    assert results["cases"]["legacy"][3]["error"] == "boom 2"


def test_a_failure_mid_loop_stands_after_the_tool_step_and_needs_no_interruption(results):
    assert _kinds(results, "loopFailure") == ["user", "assistant", "failed"]
    step = results["cases"]["loopFailure"][1]
    assert step["calls"] == [{"name": "kit__echo", "input": {"text": "x"}, "result": "x", "error": False}]


def test_a_failure_of_the_first_call_stands_after_the_reply(results):
    assert _kinds(results, "firstCallFailure") == ["user", "failed"]


def test_a_failure_stands_before_the_reply_that_took_its_turn(results):
    assert _kinds(results, "failureThenNewReply") == ["user", "failed", "user", "assistant"]


def test_a_tool_step_without_an_answer_is_interrupted_unless_the_turn_runs(results):
    assert _kinds(results, "interrupted") == ["user", "assistant", "interrupted"]
    assert _kinds(results, "running") == ["user", "assistant"]
    assert results["cases"]["running"][1]["calls"][0]["result"] is None


def test_a_step_stopped_by_the_limit_is_interrupted_before_the_next_reply(results):
    assert _kinds(results, "limitThenReply") == ["user", "assistant", "interrupted", "user", "assistant"]


def test_a_chain_of_steps_keeps_calls_in_their_turns_with_results_and_models(results):
    chain = results["cases"]["chain"]
    assert _kinds(results, "chain") == ["user", "assistant", "assistant", "assistant"]
    assert chain[1]["text"] == "looking"
    assert chain[1]["calls"] == [
        {"name": "kit__echo", "input": {"text": "one"}, "result": "one", "error": False},
        {"name": "kit__refuse", "input": {}, "result": "refused", "error": True},
    ]
    assert (chain[2]["model"], chain[2]["calls"][0]["result"]) == ("grok-r", "two")
    assert chain[3]["text"] == "done"


def test_a_call_without_a_result_shows_none_before_the_failure(results):
    assert _kinds(results, "noResult") == ["user", "assistant", "failed"]
    assert results["cases"]["noResult"][1]["calls"][0]["result"] is None


def test_answers_are_shown_pretty_when_they_are_json(results):
    assert results["pretty"] == ['{\n  "a": 1\n}', "refused: no", '{\n  "b": [\n    1\n  ]\n}', "42"]


def _prompts(results: dict, case: str) -> list[str]:
    return [item["code"] for item in results["cases"][case] if item["kind"] == "prompt"]


def test_a_chat_started_with_a_prompt_is_marked_before_its_first_reply(results):
    assert _kinds(results, "promptFromStart") == ["prompt", "user", "assistant"]
    assert _prompts(results, "promptFromStart") == ["pirate"]


def test_a_chat_without_a_prompt_has_no_marker(results):
    assert _kinds(results, "noPrompt") == ["user", "assistant"]


def test_a_marker_stands_before_each_reply_where_the_prompt_changed(results):
    assert _kinds(results, "promptChanges") == [
        "prompt", "user", "assistant", "user", "assistant",
        "prompt", "user", "assistant",
        "prompt", "user", "assistant",
    ]
    assert _prompts(results, "promptChanges") == ["pirate", "poet", ""]


def test_calls_without_a_record_show_no_change(results):
    assert _kinds(results, "unrecorded") == ["user", "assistant", "user", "assistant", "prompt", "user", "assistant"]
    assert _prompts(results, "unrecorded") == ["pirate"]


def test_a_failure_carries_the_prompt_of_its_reply(results):
    assert _kinds(results, "promptOfAFailure") == ["prompt", "user", "failed", "user", "assistant"]
    assert _prompts(results, "promptOfAFailure") == ["poet"]


def test_the_steps_of_a_tool_loop_share_one_marker(results):
    assert _kinds(results, "promptOfALoop") == ["prompt", "user", "assistant", "assistant"]


def test_an_interruption_comes_before_the_marker_of_the_next_reply(results):
    assert _kinds(results, "promptAfterInterruption") == [
        "prompt", "user", "assistant", "interrupted", "prompt", "user", "assistant",
    ]
    assert _prompts(results, "promptAfterInterruption") == ["pirate", "poet"]
