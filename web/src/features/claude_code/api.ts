// The client of the Claude Code sessions module (backend: /internal/claude-code).
//
// A message answers 202 at once: the turn runs on the backend, and the page reads the events that
// came after the last one it holds (`listSessionEvents`) while the session is busy.

import { internalApi, type RequestOptions } from '@/api/client/internal'

const BASE = '/claude-code'

export type SessionStatus = 'idle' | 'running' | 'waiting' | 'error'

export interface AgentSession {
  id: number
  title: string
  cwd: string
  model: string | null
  permission_mode: string
  system_prompt_append: string
  mcp_servers: string[]
  inherit_mcp: boolean
  workspace: string | null
  cli_session_id: string | null
  status: SessionStatus
  error: string | null
  live: boolean
  running: boolean
  created_at: string
  updated_at: string
  last_activity_at: string
}

export interface AgentSessionListItem extends AgentSession {
  turns: number
  total_cost_usd: number | null
}

export interface AgentTurn {
  id: number
  number: number
  prompt: string
  status: 'running' | 'done' | 'error' | 'interrupted'
  result_subtype: string | null
  stop_reason: string | null
  is_error: boolean
  error: string | null
  num_turns: number | null
  duration_ms: number | null
  duration_api_ms: number | null
  total_cost_usd: number | null
  usage: Record<string, unknown> | null
  started_at: string
  finished_at: string | null
}

export interface AgentEvent {
  id: number
  turn_id: number | null
  type: string
  subtype: string | null
  parent_tool_use_id: string | null
  payload: Record<string, unknown>
  created_at: string
}

export interface PendingPermission {
  request_id: string
  tool_name: string
  input: Record<string, unknown>
  title: string | null
}

export interface AgentSessionDetail {
  session: AgentSession
  turns: AgentTurn[]
  events: AgentEvent[]
  pending: PendingPermission[]
}

export interface SessionSettings {
  title: string
  cwd: string
  model: string | null
  permission_mode: string
  system_prompt_append: string
  mcp_servers: string[]
  inherit_mcp: boolean
  workspace: string | null
}

export interface SessionOptions {
  servers: string[]
  permission_modes: string[]
  default_model: string
  default_permission_mode: string
}

export interface CliStatus {
  path: string | null
  version: string | null
  error: string | null
}

export function getSessionOptions(opts?: RequestOptions) {
  return internalApi.get<SessionOptions>(`${BASE}/options`, opts)
}

export function getCliStatus(opts?: RequestOptions) {
  return internalApi.get<CliStatus>(`${BASE}/cli`, opts)
}

export function listAgentSessions(opts?: RequestOptions) {
  return internalApi.get<AgentSessionListItem[]>(`${BASE}/sessions`, opts)
}

export function createAgentSession(body: SessionSettings, opts?: RequestOptions) {
  return internalApi.post<AgentSession>(`${BASE}/sessions`, body, opts)
}

export function getAgentSession(id: number, opts?: RequestOptions) {
  return internalApi.get<AgentSessionDetail>(`${BASE}/sessions/${id}`, opts)
}

export function listSessionEvents(id: number, after: number, opts?: RequestOptions) {
  return internalApi.get<AgentSessionDetail>(`${BASE}/sessions/${id}/events`, { ...opts, query: { after } })
}

export function updateAgentSession(id: number, body: Partial<SessionSettings>, opts?: RequestOptions) {
  return internalApi.patch<AgentSession>(`${BASE}/sessions/${id}`, body, opts)
}

export function deleteAgentSession(id: number) {
  return internalApi.del<void>(`${BASE}/sessions/${id}`)
}

export function sendAgentTurn(id: number, text: string, opts?: RequestOptions) {
  return internalApi.post<AgentTurn>(`${BASE}/sessions/${id}/turns`, { text }, opts)
}

export function interruptAgentTurn(id: number, opts?: RequestOptions) {
  return internalApi.post<void>(`${BASE}/sessions/${id}/interrupt`, undefined, opts)
}

export function answerPermission(id: number, requestId: string, allow: boolean, opts?: RequestOptions) {
  return internalApi.post<void>(`${BASE}/sessions/${id}/permissions/${encodeURIComponent(requestId)}`, { allow }, opts)
}

export function stopAgentProcess(id: number, opts?: RequestOptions) {
  return internalApi.post<void>(`${BASE}/sessions/${id}/stop`, undefined, opts)
}
