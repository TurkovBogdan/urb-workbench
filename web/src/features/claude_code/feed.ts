// The feed of a session, built from its stored events — pure functions, no Vue.
//
// A tool call and its result arrive in different events: the call in the model's message, the
// result in the next `user` event. The result is attached to its call by `tool_use_id`, so a call
// shows its answer in place. A permission question is one card: the request, then the decision.

import type { AgentEvent, AgentTurn } from './api'

export interface ToolCall {
  id: string
  name: string
  input: unknown
  result: { content: unknown; is_error: boolean } | null
}

export type FeedBlock =
  | { kind: 'text'; text: string }
  | { kind: 'thinking'; text: string }
  | { kind: 'tool'; call: ToolCall }

export type FeedItem =
  | { kind: 'prompt'; key: string; at: string; text: string }
  | { kind: 'assistant'; key: string; at: string; model: string; parent: string | null; blocks: FeedBlock[] }
  | { kind: 'note'; key: string; at: string; parent: string | null; text: string }
  | {
    kind: 'permission'
    key: string
    at: string
    requestId: string
    tool: string
    input: unknown
    title: string | null
    decision: 'allow' | 'deny' | null
  }
  | {
    kind: 'result'
    key: string
    at: string
    subtype: string | null
    isError: boolean
    interrupted: boolean
    cost: number | null
    durationMs: number | null
    turns: number | null
    text: string | null
  }
  | { kind: 'error'; key: string; at: string; text: string }
  | { kind: 'system'; key: string; at: string; subtype: string | null; text: string }

type Block = Record<string, unknown>

function asBlocks(content: unknown): Block[] {
  return Array.isArray(content) ? (content as Block[]) : []
}

function str(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

export function buildFeed(events: AgentEvent[], turns: AgentTurn[] = []): FeedItem[] {
  // An interrupted turn ends with the CLI's error result; the turn's own status says it was the
  // person who stopped it.
  const interrupted = new Set(turns.filter(turn => turn.status === 'interrupted').map(turn => turn.id))
  const items: FeedItem[] = []
  const calls = new Map<string, ToolCall>()
  const permissions = new Map<string, Extract<FeedItem, { kind: 'permission' }>>()
  let lastInit = ''

  for (const event of events) {
    const key = `e${event.id}`
    const at = event.created_at
    const payload = event.payload
    switch (event.type) {
      case 'prompt':
        items.push({ kind: 'prompt', key, at, text: str(payload.text) })
        break
      case 'assistant': {
        const blocks: FeedBlock[] = []
        for (const block of asBlocks(payload.content)) {
          if (block.type === 'text' && str(block.text)) blocks.push({ kind: 'text', text: str(block.text) })
          else if (block.type === 'thinking' && str(block.thinking)) blocks.push({ kind: 'thinking', text: str(block.thinking) })
          else if (block.type === 'tool_use' || block.type === 'server_tool_use') {
            const call: ToolCall = { id: str(block.id), name: str(block.name), input: block.input, result: null }
            calls.set(call.id, call)
            blocks.push({ kind: 'tool', call })
          }
        }
        if (blocks.length) {
          items.push({ kind: 'assistant', key, at, model: str(payload.model), parent: event.parent_tool_use_id, blocks })
        }
        break
      }
      case 'user': {
        const content = payload.content
        if (typeof content === 'string') {
          if (content.trim()) items.push({ kind: 'note', key, at, parent: event.parent_tool_use_id, text: content })
          break
        }
        for (const block of asBlocks(content)) {
          if (block.type === 'tool_result' || block.type === 'server_tool_result') {
            const call = calls.get(str(block.tool_use_id))
            if (call) call.result = { content: block.content, is_error: block.is_error === true }
          } else if (block.type === 'text' && str(block.text).trim()) {
            items.push({ kind: 'note', key, at, parent: event.parent_tool_use_id, text: str(block.text) })
          }
        }
        break
      }
      case 'permission': {
        const requestId = str(payload.request_id)
        if (event.subtype === 'request') {
          const card: Extract<FeedItem, { kind: 'permission' }> = {
            kind: 'permission',
            key,
            at,
            requestId,
            tool: str(payload.tool_name),
            input: payload.input,
            title: typeof payload.title === 'string' ? payload.title : null,
            decision: null,
          }
          permissions.set(requestId, card)
          items.push(card)
        } else {
          const card = permissions.get(requestId)
          if (card) card.decision = event.subtype === 'allow' ? 'allow' : 'deny'
        }
        break
      }
      case 'result':
        items.push({
          kind: 'result',
          key,
          at,
          subtype: event.subtype,
          isError: payload.is_error === true,
          interrupted: event.turn_id !== null && interrupted.has(event.turn_id),
          cost: typeof payload.total_cost_usd === 'number' ? payload.total_cost_usd : null,
          durationMs: typeof payload.duration_ms === 'number' ? payload.duration_ms : null,
          turns: typeof payload.num_turns === 'number' ? payload.num_turns : null,
          text: payload.is_error === true && typeof payload.result === 'string' ? payload.result : null,
        })
        break
      case 'error':
        items.push({ kind: 'error', key, at, text: str(payload.text) })
        break
      case 'system': {
        // The CLI reports its start before every message of a live process; the feed shows it
        // when something in it changed — a new model, a server that connected or fell off.
        if (event.subtype !== 'init') break
        const text = initLine(payload)
        if (text !== lastInit) items.push({ kind: 'system', key, at, subtype: 'init', text })
        lastInit = text
        break
      }
      default:
        break
    }
  }
  return items
}

function initLine(payload: Record<string, unknown>): string {
  const model = str(payload.model)
  const servers = Array.isArray(payload.mcp_servers)
    ? (payload.mcp_servers as Block[]).map(server => `${str(server.name)}: ${str(server.status)}`).join(', ')
    : ''
  return [model, servers].filter(Boolean).join(' · ')
}

/** A value for a `<pre>`: a string as is, anything else as indented JSON. */
export function pretty(value: unknown): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value) && value.every(part => typeof part === 'object' && part && 'text' in part)) {
    return value.map(part => str((part as Block).text)).join('\n')
  }
  return JSON.stringify(value, null, 2)
}
