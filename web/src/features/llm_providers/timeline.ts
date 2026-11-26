// A chat's feed from the session journal — a pure function without Vue and the DOM: it is checked by
// running it in Node (`tests/apps/test_web_llm_chat_timeline.py`).
//
// The order is by turns (`turn_index`), not by time: the journal's stamps are to the second, and a
// whole conversation fits into one second. A failed call leaves no blocks; its place is the call's
// `turn_index`, the turn an answer would have taken: the refusal stands before that turn, right after
// the one it happened on. Calls recorded before this column have an empty `turn_index`, and the place
// is derived the old way: then every message of the person had exactly one call, and the i-th call
// by id answered the i-th message.
//
// Tool calls stand inside their model turn together with their results. A turn with calls followed
// by neither a model turn nor a refusal is an interrupted one: the loop used up its steps per message
// or the process fell. The feed says so if no turn is running now.
//
// A chat's system prompt changes at any moment, and every call records which one it ran under. Where
// it changed, the feed puts a mark — before the message first answered under the new prompt. The
// start of a conversation counts as «no prompt»: the first message gets a mark only if there was a
// prompt. A call without a record (before this column, or with its own system text) shows no change.

import type { ChatBlock, ChatCompletion, ChatToolResult } from './api'

export interface TimelineImage {
  key: string
  url: string
  name: string
}

export interface TimelineToolCall {
  key: string
  name: string
  input: Record<string, unknown>
  /** `null` — no result: the call is running now, or the turn broke off before the record. */
  result: ChatToolResult | null
}

export type TimelineItem =
  | { kind: 'user'; key: string; at: string; text: string; images: TimelineImage[] }
  | {
      kind: 'assistant'
      key: string
      at: string
      text: string
      reasoning: string
      model: string
      calls: TimelineToolCall[]
    }
  | { kind: 'failed'; key: string; at: string; error: string }
  | { kind: 'interrupted'; key: string; at: string }
  /** From this message on the model answers under prompt `code`; `''` — no prompt. */
  | { kind: 'prompt'; key: string; at: string; code: string }

export interface TimelineSource {
  completions: ChatCompletion[]
  blocks: ChatBlock[]
  tool_results: ChatToolResult[]
}

function failedItem(completion: ChatCompletion): TimelineItem {
  return {
    kind: 'failed',
    key: `failed-${completion.id}`,
    at: completion.created_at,
    error: completion.error ?? completion.error_type ?? '',
  }
}

function turnsOf(blocks: ChatBlock[]): [number, ChatBlock[]][] {
  const turns = new Map<number, ChatBlock[]>()
  for (const block of blocks) {
    if (block.role === 'system') continue
    const turn = turns.get(block.turn_index) ?? []
    turn.push(block)
    turns.set(block.turn_index, turn)
  }
  return [...turns.entries()]
    .sort(([a], [b]) => a - b)
    .map(([index, turn]) => [index, [...turn].sort((a, b) => a.position - b.position)])
}

/**
 * The messages before which the prompt changed: the message's turn number → the code (`''` — no
 * prompt). A call belongs to the last message with a lower turn number — the same way the feed places
 * refusals: a refusal's number is the turn an answer would have taken, and it may equal the next
 * message's number. A message's prompt is that of its first call with a record.
 */
function promptChanges(completions: ChatCompletion[], userTurns: number[]): Map<number, string> {
  const recorded = completions
    .filter(c => c.turn_index !== null && c.turn_index !== undefined && typeof c.system_prompt === 'string')
    .sort((a, b) => (a.turn_index ?? 0) - (b.turn_index ?? 0) || a.id - b.id)
  const promptOf = new Map<number, string>()
  for (const call of recorded) {
    const owner = userTurns.filter(turn => turn < (call.turn_index ?? 0)).pop()
    if (owner !== undefined && !promptOf.has(owner)) promptOf.set(owner, call.system_prompt ?? '')
  }
  const changes = new Map<number, string>()
  let current = ''
  for (const turn of userTurns) {
    const code = promptOf.get(turn)
    if (code === undefined || code === current) continue
    changes.set(turn, code)
    current = code
  }
  return changes
}

function withInterruptions(items: TimelineItem[], running: boolean): TimelineItem[] {
  const out: TimelineItem[] = []
  items.forEach((item, index) => {
    out.push(item)
    if (item.kind !== 'assistant' || item.calls.length === 0) return
    const following = items[index + 1]
    if (following === undefined && running) return
    if (following?.kind === 'assistant' || following?.kind === 'failed') return
    out.push({ kind: 'interrupted', key: `interrupted-${item.key}`, at: item.at })
  })
  return out
}

/** The feed from the journal: `running` — a turn runs now, and its tail is not interrupted yet. */
export function buildTimeline(source: TimelineSource, { running = false } = {}): TimelineItem[] {
  const modelByCompletion = new Map(source.completions.map(c => [c.id, c.model]))
  const resultByBlock = new Map(source.tool_results.map(r => [r.block_id, r]))

  const byTurn: ChatCompletion[] = []
  const byReply = new Map<number, TimelineItem[]>()
  ;[...source.completions]
    .sort((a, b) => a.id - b.id)
    .forEach((completion, ordinal) => {
      if (completion.status !== 'error') return
      if (completion.turn_index !== null && completion.turn_index !== undefined) {
        byTurn.push(completion)
        return
      }
      byReply.set(ordinal, [...(byReply.get(ordinal) ?? []), failedItem(completion)])
    })
  byTurn.sort((a, b) => (a.turn_index ?? 0) - (b.turn_index ?? 0) || a.id - b.id)

  const items: TimelineItem[] = []
  let placed = 0
  const placeFailuresUpTo = (turn: number) => {
    while (placed < byTurn.length && (byTurn[placed].turn_index ?? 0) <= turn) {
      items.push(failedItem(byTurn[placed]))
      placed += 1
    }
  }

  const turns = turnsOf(source.blocks)
  const prompts = promptChanges(
    source.completions,
    turns.filter(([, blocks]) => blocks[0].role === 'user').map(([index]) => index),
  )

  let replies = 0
  for (const [index, blocks] of turns) {
    placeFailuresUpTo(index)
    const first = blocks[0]
    const text = blocks.filter(b => b.kind === 'text').map(b => b.content.text ?? '').join('')
    if (first.role === 'user') {
      const images = blocks
        .filter(b => b.kind === 'image' && b.content.url)
        .map(b => ({ key: `image-${b.id}`, url: b.content.url ?? '', name: b.content.filename ?? '' }))
      const prompt = prompts.get(index)
      if (prompt !== undefined) items.push({ kind: 'prompt', key: `prompt-${index}`, at: first.created_at, code: prompt })
      items.push({ kind: 'user', key: `turn-${index}`, at: first.created_at, text, images })
      items.push(...(byReply.get(replies) ?? []))
      byReply.delete(replies)
      replies += 1
      continue
    }
    items.push({
      kind: 'assistant',
      key: `turn-${index}`,
      at: first.created_at,
      text,
      reasoning: blocks
        .filter(b => b.kind === 'reasoning')
        .map(b => b.content.thinking ?? '')
        .join('\n\n')
        .trim(),
      model: (first.completion_id && modelByCompletion.get(first.completion_id)) || '',
      calls: blocks
        .filter(b => b.kind === 'tool_use')
        .map(b => ({
          key: `call-${b.id}`,
          name: b.tool_name ?? b.content.name ?? '',
          input: b.content.input ?? {},
          result: resultByBlock.get(b.id) ?? null,
        })),
    })
  }
  placeFailuresUpTo(Number.POSITIVE_INFINITY)
  // A call without its message (the journal was written past the chat) goes to the end, not nowhere.
  for (const orphans of byReply.values()) items.push(...orphans)
  return withInterruptions(items, running)
}

/** A text for showing: JSON — indented, the rest — as is. */
export function prettyText(value: unknown): string {
  if (typeof value !== 'string') return JSON.stringify(value, null, 2)
  try {
    return JSON.stringify(JSON.parse(value), null, 2)
  } catch {
    return value
  }
}
