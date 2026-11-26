// The client of the language model module (backend: /internal/llm-providers).
//
// The registry comes whole: models number in tens, and the screen filters the loaded list rather
// than asking per keystroke. A model's code is `provider@model`, and it may hold `/` and `.`, so
// it goes into the address through `encodeURIComponent`.
//
// Capabilities and prices are nullable on purpose: `null` is «nobody said», not «cannot». An edit
// sends only the changed fields; a `null` in a sent field is written as is.

import { internalApi, type RequestOptions } from '@/api/client/internal'

import type { ChatSortKey } from './constants'

const BASE = '/llm-providers'

export interface LlmModel {
  code: string
  enabled: boolean
  provider: string
  model: string
  input_text: boolean | null
  input_image: boolean | null
  input_audio: boolean | null
  input_video: boolean | null
  output_text: boolean | null
  output_image: boolean | null
  output_audio: boolean | null
  output_video: boolean | null
  supports_chat: boolean | null
  supports_function: boolean | null
  supports_structured: boolean | null
  supports_reasoning: boolean | null
  supports_temperature: boolean | null
  context_window: number | null
  /** USD per 1M input tokens. */
  price_input: number | null
  /** USD per 1M input tokens read from the provider's cache. */
  cached_price_input: number | null
  /** USD per 1M output tokens. */
  price_output: number | null
  published_at: string | null
  created_at: string
  updated_at: string
}

export type LlmModelUpdate = Partial<
  Omit<LlmModel, 'code' | 'provider' | 'model' | 'published_at' | 'created_at' | 'updated_at'>
>

export interface SyncReport {
  providers_synced: number
  models_total: number
  models_added: number
  models_updated: number
  errors: string[]
}

export interface LlmProvider {
  name: string
  /** The access record in «Integrations» exists, is on and filled in. Touches no network. */
  access_ready: boolean
}

function modelPath(code: string): string {
  return `${BASE}/models/${encodeURIComponent(code)}`
}

export function listModels(): Promise<LlmModel[]> {
  return internalApi.get<LlmModel[]>(`${BASE}/models`)
}

export function updateModel(code: string, body: LlmModelUpdate): Promise<LlmModel> {
  return internalApi.patch<LlmModel>(modelPath(code), body)
}

export function deleteModel(code: string): Promise<void> {
  return internalApi.del<void>(modelPath(code))
}

export function syncModels(): Promise<SyncReport> {
  return internalApi.post<SyncReport>(`${BASE}/models/sync`)
}

export function listProviders(): Promise<LlmProvider[]> {
  return internalApi.get<LlmProvider[]>(`${BASE}/providers`)
}

// ── Chats ────────────────────────────────────────────────────────────────────
// A chat is a journal session. The model, its settings and the system prompt lie in `meta` and
// change at any moment: every turn takes the ones set now. The backend assembles the history from
// the blocks, so after a reload the conversation is the same.

export interface ChatSessionMeta {
  provider?: string
  model?: string
  /** `null` or no key — the module's default. */
  temperature?: number | null
  max_tokens?: number | null
  /** The code of a system prompt from the library; `null` or no key — no prompt. A turn takes the
   * text from the library anew every time. */
  system_prompt?: string | null
  /** The codes of the switched-on installation MCP servers — the model sees all their tools; no
   * key — none. */
  mcp_servers?: string[]
}

export interface ChatSession {
  id: number
  type: string
  title: string | null
  status: string
  meta: ChatSessionMeta
  created_at: string
  updated_at: string
}

/** A row of the chat table: the session and what the journal says about it. */
export interface ChatListItem extends ChatSession {
  /** The journal's last block; for a chat without messages, the time it was created. */
  last_activity_at: string
  /** The person's messages. */
  turns: number
  /** Model calls that failed. */
  failed: number
}

export interface ChatPage {
  items: ChatListItem[]
  total: number
}

export interface ChatListParams {
  q?: string | null
  page: number
  page_size: number
  sort_by: ChatSortKey
  sort_dir: 'asc' | 'desc'
}

/** Changing the chat's model, settings, system prompt and MCP servers: only the changed fields
 * are sent; `null` in a setting brings back the module's default, in `system_prompt` clears the
 * prompt; `mcp_servers` replaces the set whole. */
export interface ChatSettingsUpdate {
  provider?: string
  model?: string
  temperature?: number | null
  max_tokens?: number | null
  system_prompt?: string | null
  mcp_servers?: string[]
}

/** The chat's model, its settings and system prompt as the dialog's and the panel's fields hold
 * them; `null` in a setting is the default, in the prompt — no prompt. */
export interface ChatSettingsValue {
  provider: string | null
  model: string | null
  temperature: number | null
  max_tokens: number | null
  system_prompt: string | null
}

export function chatSettingsOf(meta: ChatSessionMeta): ChatSettingsValue {
  return {
    provider: meta.provider ?? null,
    model: meta.model ?? null,
    temperature: meta.temperature ?? null,
    max_tokens: meta.max_tokens ?? null,
    system_prompt: meta.system_prompt || null,
  }
}

export interface ChatCompletion {
  id: number
  /** The call's turn: for a success, the turn of its blocks; for a refusal, the turn an answer would
   * have taken; `null` — recorded before this column, when a message had exactly one call. */
  turn_index: number | null
  provider: string
  model: string
  /** The code of the system prompt the call ran under: `''` — no prompt, `null` — not recorded
   * (calls before this column, a turn with its own system text). */
  system_prompt: string | null
  status: 'ok' | 'error'
  finish_reason: string | null
  error: string | null
  error_type: string | null
  provider_response_id: string | null
  usage: Record<string, unknown>
  duration_ms: number | null
  created_at: string
}

export interface ChatBlock {
  id: number
  completion_id: number | null
  turn_index: number
  role: 'user' | 'assistant' | 'system'
  kind: 'text' | 'reasoning' | 'tool_use' | 'image'
  /** For a picture — a link to the storage file and a ready `url` for `<img src>`, no bytes; for a
   * tool call — its `id`, name and arguments. */
  content: {
    type: string
    text?: string
    thinking?: string
    storage_code?: string
    url?: string
    width?: number
    height?: number
    filename?: string
    id?: string
    name?: string
    input?: Record<string, unknown>
  }
  position: number
  tool_call_id: string | null
  tool_name: string | null
  created_at: string
}

export interface ChatCost {
  total_cost: number | null
  input_tokens: number
  cached_input_tokens: number
  output_tokens: number
  completions: number
  failed: number
  duration_ms: number
  per_model: Record<string, number | null>
}

/** A tool call's result; `block_id` — the `tool_use` block of the model turn. */
export interface ChatToolResult {
  block_id: number
  content: string
  is_error: boolean
  duration_ms: number | null
  created_at: string
}

export interface ChatSessionDetail {
  session: ChatSession
  completions: ChatCompletion[]
  blocks: ChatBlock[]
  tool_results: ChatToolResult[]
  cost: ChatCost
}

export interface ChatSessionCreate {
  model: string
  provider: string
  title?: string | null
  temperature?: number | null
  max_tokens?: number | null
  system_prompt?: string | null
  mcp_servers?: string[]
}

/** A tool of an installation MCP server under the name the chat's model calls it by. */
export interface ChatMcpTool {
  name: string
  description: string
  input_schema: Record<string, unknown>
}

/** An installation MCP server and its tools; `error` — the server could not be connected to. A
 * chat switches a server on whole. */
export interface ChatMcpServer {
  code: string
  error: string | null
  tools: ChatMcpTool[]
}

export function listChatMcpServers(opts?: RequestOptions): Promise<ChatMcpServer[]> {
  return internalApi.get<ChatMcpServer[]>(`${BASE}/mcp-servers`, opts)
}

export function listChatSessions(params: ChatListParams, opts?: RequestOptions): Promise<ChatPage> {
  return internalApi.get<ChatPage>(`${BASE}/sessions`, { ...opts, query: { ...params } })
}

export function createChatSession(body: ChatSessionCreate, opts?: RequestOptions): Promise<ChatSession> {
  return internalApi.post<ChatSession>(`${BASE}/sessions`, body, opts)
}

export function updateChatSettings(
  id: number,
  body: ChatSettingsUpdate,
  opts?: RequestOptions,
): Promise<ChatSession> {
  return internalApi.patch<ChatSession>(`${BASE}/sessions/${id}`, body, opts)
}

export function getChatSession(id: number, opts?: RequestOptions): Promise<ChatSessionDetail> {
  return internalApi.get<ChatSessionDetail>(`${BASE}/sessions/${id}`, opts)
}

export function deleteChatSession(id: number): Promise<void> {
  return internalApi.del<void>(`${BASE}/sessions/${id}`)
}

// A reasoning model's answer takes minutes, while the zone's shared ceiling is 20 s: a request cut
// by it would leave the turn finishing on the backend while the screen had already reported a
// refusal.
const TURN_TIMEOUT_MS = 5 * 60_000

/** A turn's outcome — the last model call; `iterations` — how many times the model was called in
 * the turn, `stopped` — why the turn stopped short of a text answer (`TURN_STOPS`). */
export interface ChatTurnResult {
  completion_id: number
  turn_index: number
  model: string
  finish_reason: string | null
  text: string
  iterations: number
  stopped: string | null
}

/**
 * A turn: the message (text and/or pictures) and the chat model's answer. The body is multipart, so
 * the pictures travel with the text in one request. The refusal goes to the caller — the screen
 * shows it itself.
 */
export function sendChatTurn(id: number, text: string, images: File[] = []): Promise<ChatTurnResult> {
  const body = new FormData()
  body.append('text', text)
  for (const image of images) body.append('images', image, image.name)
  return internalApi.post<ChatTurnResult>(
    `${BASE}/sessions/${id}/turns`,
    body,
    { report: false, timeoutMs: TURN_TIMEOUT_MS },
  )
}

/** The picture limits from the module's settings — the screen checks them before sending. */
export interface ChatLimits {
  image_max_per_message: number
  image_upload_max_mb: number
}

export function getChatLimits(): Promise<ChatLimits> {
  return internalApi.get<ChatLimits>(`${BASE}/chats/limits`)
}

// ── System prompts ───────────────────────────────────────────────────────────
// A group is a shelf with a name and a sign; a prompt always lies in a group. The group's look is
// names, not pictures: `icon` from the `shared/icons.ts` registry, `color` from the `shared/colors.ts`
// palette, an empty string — «not set». A bigger `sort` stands higher.

export interface PromptGroup {
  id: number
  title: string
  description: string
  icon: string
  color: string
  sort: number
  prompt_count: number
  created_at: string
  updated_at: string
}

export interface PromptGroupBody {
  title: string
  description: string
  icon: string
  color: string
  sort: number
}

export interface SystemPrompt {
  id: number
  group_id: number
  /** The key the project's code takes the prompt by. */
  code: string
  title: string
  description: string
  text: string
  sort: number
  /** The chats that take the prompt by code: changing the code carries them over to the new one,
   * and after a deletion their next turn refuses. */
  chat_count: number
  created_at: string
  updated_at: string
}

export interface SystemPromptBody {
  group_id: number
  code: string
  title: string
  description: string
  text: string
  sort: number
}

/** Where a prompt went: under which one (`null` — first) and, for a move, into which group. */
export interface PromptMove {
  after_id: number | null
  group_id?: number
}

export function listPromptGroups(opts?: RequestOptions): Promise<PromptGroup[]> {
  return internalApi.get<PromptGroup[]>(`${BASE}/system-prompt-groups`, opts)
}

export function createPromptGroup(body: PromptGroupBody, opts?: RequestOptions): Promise<PromptGroup> {
  return internalApi.post<PromptGroup>(`${BASE}/system-prompt-groups`, body, opts)
}

export function updatePromptGroup(
  id: number,
  body: Partial<PromptGroupBody>,
  opts?: RequestOptions,
): Promise<PromptGroup> {
  return internalApi.patch<PromptGroup>(`${BASE}/system-prompt-groups/${id}`, body, opts)
}

export function movePromptGroup(id: number, direction: -1 | 1): Promise<PromptGroup> {
  return internalApi.post<PromptGroup>(`${BASE}/system-prompt-groups/${id}/move`, { direction })
}

export function deletePromptGroup(id: number, opts?: RequestOptions): Promise<void> {
  return internalApi.del<void>(`${BASE}/system-prompt-groups/${id}`, undefined, opts)
}

export function listSystemPrompts(opts?: RequestOptions): Promise<SystemPrompt[]> {
  return internalApi.get<SystemPrompt[]>(`${BASE}/system-prompts`, opts)
}

export function createSystemPrompt(body: SystemPromptBody, opts?: RequestOptions): Promise<SystemPrompt> {
  return internalApi.post<SystemPrompt>(`${BASE}/system-prompts`, body, opts)
}

export function updateSystemPrompt(
  id: number,
  body: Partial<SystemPromptBody>,
  opts?: RequestOptions,
): Promise<SystemPrompt> {
  return internalApi.patch<SystemPrompt>(`${BASE}/system-prompts/${id}`, body, opts)
}

export function reorderSystemPrompt(id: number, move: PromptMove): Promise<SystemPrompt> {
  return internalApi.post<SystemPrompt>(`${BASE}/system-prompts/${id}/reorder`, move)
}

export function deleteSystemPrompt(id: number, opts?: RequestOptions): Promise<void> {
  return internalApi.del<void>(`${BASE}/system-prompts/${id}`, undefined, opts)
}
