/**
 * The client of the `web_search` API (backend: /internal/web-search).
 *
 * Reading: the lists of runs and pages (pagination and filters) and the detail of each — a run
 * with its results, a page with its text and its attempts. Launching: a run goes to the background
 * and the `pending` row comes back at once. Refetching by hand answers once the pages are fetched.
 * Dates come in the SQL format `shared/utils/date` formats; codes come with their type word
 * (`WEB_SEARCH@…`, `WEB_PAGE@…`).
 */

import { internalApi, type RequestOptions } from '@/api/client/internal'

const BASE = '/web-search'

export type RunStatus = 'pending' | 'processing' | 'done' | 'error'
export type SortDir = 'asc' | 'desc'

export interface Paged<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface SearchRow {
  code: string
  search_engine: string
  fetch_route: string | null
  status: RunStatus
  status_at: string
  query: string
  params: Record<string, unknown> | null
  error_status: number | null
  error_text: string | null
  created_at: string
  updated_at: string
}

export interface ResultRow {
  page_code: string
  rank: number
  score: number | null
  summary: string | null
  meta: Record<string, unknown> | null
  page_url: string
  page_title: string | null
  page_host: string
  page_status: RunStatus
  page_fetched_at: string | null
  page_last_error: string | null
  /** While the page waits after a failed round: when the retry task fetches it again. */
  page_retry_at: string | null
}

export interface SearchDetail extends SearchRow {
  results: ResultRow[]
}

export interface PageRow {
  code: string
  type: string
  url: string
  host: string
  status: RunStatus
  status_at: string
  title: string | null
  body_size: number | null
  revision: number
  fetched_at: string | null
  created_at: string
  updated_at: string
  last_engine: string | null
  last_error: string | null
  /** While the page waits in `pending` after a failed round: when the retry task fetches it again. */
  retry_at: string | null
}

export interface PageFetchRow {
  id: number
  fetch_engine: string
  fetch_access_id: number | null
  /** The round: 0 — a search run or a refetch by hand, n — the n-th automatic retry. */
  retry: number
  error: string | null
  error_status: number | null
  error_text: string | null
  finished_at: string | null
  created_at: string
}

export interface PageDetail extends PageRow {
  body: string | null
  fetches: PageFetchRow[]
}

/** A run's pages without material and how many codes one piece of a refetch takes. */
export interface RefetchPlan {
  pages: PageRow[]
  chunk_size: number
}

export interface EngineOption {
  code: string
  label: string
  ready: boolean
}

/**
 * What the launch form chooses from, and how many links a search takes: the module's default and
 * the ceiling a launch may ask.
 */
export interface EnginesInfo {
  search: EngineOption[]
  fetch: EngineOption[]
  search_default: string
  pages_default: number
  pages_max: number
}

export interface ListSearchesParams {
  query?: string
  status?: RunStatus | null
  search_engine?: string | null
  sort_by?: string
  sort_dir?: SortDir
  page?: number
  page_size?: number
}

export interface ListPagesParams {
  query?: string
  status?: RunStatus | null
  host?: string | null
  sort_by?: string
  sort_dir?: SortDir
  page?: number
  page_size?: number
}

export interface CreateSearchBody {
  query: string
  search_engine?: string | null
  fetch_route?: string | null
  max_results?: number | null
}

type QueryValue = string | number | boolean | null | undefined

export async function listSearches(params: ListSearchesParams): Promise<Paged<SearchRow>> {
  return internalApi.get<Paged<SearchRow>>(`${BASE}/searches`, {
    query: { ...params } as Record<string, QueryValue>,
  })
}

export async function getSearch(code: string): Promise<SearchDetail> {
  return internalApi.get<SearchDetail>(`${BASE}/searches/${encodeURIComponent(code)}`)
}

export async function listPages(params: ListPagesParams): Promise<Paged<PageRow>> {
  return internalApi.get<Paged<PageRow>>(`${BASE}/pages`, {
    query: { ...params } as Record<string, QueryValue>,
  })
}

export async function getPage(code: string): Promise<PageDetail> {
  return internalApi.get<PageDetail>(`${BASE}/pages/${encodeURIComponent(code)}`)
}

// A launch is fire-and-forget: the backend runs the search in the background and answers with the
// `pending` row at once. `report: false` — the launch dialog shows the refusal itself, next to the
// button and with the query kept; a toast over the open dialog would say the same twice.
export async function createSearch(body: CreateSearchBody): Promise<SearchRow> {
  return internalApi.post<SearchRow>(`${BASE}/searches`, body, { report: false })
}

// The search engines and fetch routes the launch form chooses from, with their readiness, and the
// number of links a launch takes by default and at most.
export async function listEngines(): Promise<EnginesInfo> {
  return internalApi.get<EnginesInfo>(`${BASE}/engines`)
}

// A refetch answers once the pages are fetched, and that outlives the zone's ordinary 20 s: a
// scraper's batch waits out both tries of its daemon, over six minutes, and a page the primary
// route missed goes through the fallback after it — a scraper again at worst; a minute on top.
// Cutting the wait short would leave the person without the answer while the backend finishes
// anyway.
const REFETCH_TIMEOUT_MS = 14 * 60 * 1000

// One page by hand, in any status but `processing`; `fetchRoute` replaces the policy of the
// settings, as at a launch. The answer is the page as it stands after the attempt.
export async function refetchPage(code: string, fetchRoute: string | null = null): Promise<PageDetail> {
  return internalApi.post<PageDetail>(
    `${BASE}/pages/${encodeURIComponent(code)}/refetch`,
    { fetch_route: fetchRoute },
    { timeoutMs: REFETCH_TIMEOUT_MS },
  )
}

// A piece of a refetch plan. A page another run holds is left to it; the answer is the pages
// found, in the order asked.
export async function refetchPages(codes: string[], opts: RequestOptions = {}): Promise<PageRow[]> {
  return internalApi.post<PageRow[]>(`${BASE}/pages/refetch`, { codes }, { timeoutMs: REFETCH_TIMEOUT_MS, ...opts })
}

// The plan of «fetch again what did not come» for a run: its pages without material and the size
// of a piece — the backend knows it, it depends on the primary route's engine.
export async function listUnfetched(code: string, opts: RequestOptions = {}): Promise<RefetchPlan> {
  return internalApi.get<RefetchPlan>(`${BASE}/searches/${encodeURIComponent(code)}/unfetched`, opts)
}
