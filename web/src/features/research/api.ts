/**
 * The client of the `research` API (backend: /internal/research).
 *
 * The content is written by the agent through the research MCP server; the person owns the groups,
 * the names and descriptions, the group of a research and the trash. The hierarchy: research →
 * area → source query (a search of the area) → source (a page the search found); notes hang on the
 * research. Codes come with their type word (`RESEARCH_GROUP@`, `RESEARCH@`, `RESEARCH_AREA@`,
 * `RESEARCH_NOTE@`, `RESEARCH_QUERY@`, `RESEARCH_SOURCE@`); a run and a page are web search's
 * `WEB_SEARCH@` / `WEB_PAGE@`.
 * Dates come in the SQL format `shared/utils/date` formats.
 */

import { internalApi, type RequestOptions } from '@/api/client/internal'

const BASE = '/research'

// What the backend keeps of a title and a description — it cuts the rest silently, so the fields
// do not take more.
export const TITLE_MAX = 96
export const DESCRIPTION_MAX = 512

export type SortDir = 'asc' | 'desc'
export type SourceStatus = 'pending' | 'kept' | 'filtered' | 'error'
export type NoteKind = 'result' | 'idea' | 'question' | 'memory' | 'decision' | 'clarification'

export interface Paged<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

// ── Rows ──────────────────────────────────────────────────────────────────────
// `deleted_at` — not null: the entity is in the trash.

export interface ResearchListRow {
  code: string
  title: string
  description: string
  group_code: string | null
  group_name: string
  // The group's look comes with the row — names from the `shared/icons.ts` / `shared/colors.ts`
  // registries, empty without a group: otherwise the list would hold the group catalogue just for
  // the mark.
  group_icon: string
  group_color: string
  area_count: number
  query_count: number
  // Sources in one column: the total, and beside it the review — kept, filtered and not fetched.
  document_count: number
  document_kept: number
  document_filtered: number
  document_error: number
  created_at: string
  updated_at: string
  deleted_at: string | null
}

export interface AreaRow {
  code: string
  title: string
  description: string
  updated_at: string
  deleted_at: string | null
}

export interface SourceQueryRow {
  code: string
  area_code: string
  query: string
  /** The web search run behind the query (`WEB_SEARCH@…`). */
  search_code: string | null
  deleted_at: string | null
}

export interface NoteRow {
  code: string
  kind: NoteKind
  title: string
  description: string
  updated_at: string
  deleted_at: string | null
}

export interface SourceDocumentRow {
  code: string
  status: SourceStatus
  url: string | null
  title: string | null
  summary: string
  note: string
  relevance: number | null
  /** The web search page the source reads (`WEB_PAGE@…`). */
  page_code: string | null
  /** Why the page's last attempt brought no material — a web search fetch error code. */
  error?: string | null
  updated_at: string
  deleted_at: string | null
}

// ── Details ───────────────────────────────────────────────────────────────────

export interface ResearchDetail {
  code: string
  title: string
  description: string
  group_code: string | null
  group_name: string
  group_icon: string
  group_color: string
  body: string
  areas: AreaRow[]
  queries: SourceQueryRow[]
  notes: NoteRow[]
  updated_at: string
  deleted_at: string | null
}

// The way up comes with the detail rather than from the navigation history: a direct link has no
// history, and a page must always be able to return to its parent.
export interface AreaDetail {
  code: string
  title: string
  description: string
  objective: string
  scope: string
  expectations: string
  body: string
  research_code: string
  research_title: string
  updated_at: string
  deleted_at: string | null
}

export interface SourceQueryDetail extends SourceQueryRow {
  research_code: string
  research_title: string
  area_title: string
  documents: SourceDocumentRow[]
}

export interface NoteDetail {
  code: string
  kind: NoteKind
  title: string
  description: string
  body: string
  research_code: string
  research_title: string
  updated_at: string
  deleted_at: string | null
}

export interface SourceDocumentDetail extends SourceDocumentRow {
  body: string | null
  research_code: string
  research_title: string
  area_code: string
  area_title: string
}

// ── Researches ────────────────────────────────────────────────────────────────

// What the backend sorts the registry by (its white list): two dates and the title are columns,
// the counters are subqueries. The order is the order of the sort picker.
export const RESEARCH_SORT_FIELDS = [
  'created_at',
  'updated_at',
  'title',
  'area_count',
  'query_count',
  'document_count',
] as const

export type ResearchSortBy = (typeof RESEARCH_SORT_FIELDS)[number]

/** An unknown key (an edited localStorage, an older build) must not reach the request: the
    backend would refuse it, and the list would stay empty with no visible reason. */
export function resolveResearchSortBy(value: string): ResearchSortBy {
  return RESEARCH_SORT_FIELDS.includes(value as ResearchSortBy)
    ? (value as ResearchSortBy)
    : RESEARCH_SORT_FIELDS[0]
}

export function resolveSortDir(value: string): SortDir {
  return value === 'asc' ? 'asc' : 'desc'
}

export interface ListResearchesParams {
  query?: string
  // Layers of the haystack on top of the base. The base — title and description — is always
  // searched: that is what names a research in the list. The sources' material is off by default
  // on the backend: it outweighs everything written by hand by an order of magnitude.
  in_body?: boolean
  in_areas_and_notes?: boolean
  in_sources?: boolean
  // A group's code, or `UNGROUPED_CODE` — only the researches in no group.
  group_code?: string
  include_deleted?: boolean
  sort_by?: ResearchSortBy
  sort_dir?: SortDir
  page?: number
  page_size?: number
}

type QueryValue = string | number | boolean | null | undefined

const seg = (code: string) => encodeURIComponent(code)

// The pseudo-group "No group": the group word with an empty hash. It is the address of its page
// (the same route as a real group), and the backend's list reads an empty `group_code` as "in no
// group".
export const UNGROUPED_CODE = 'RESEARCH_GROUP@'

export async function listResearches(
  params: ListResearchesParams,
  opts?: RequestOptions,
): Promise<Paged<ResearchListRow>> {
  const { group_code, ...rest } = params
  return internalApi.get<Paged<ResearchListRow>>(`${BASE}/researches`, {
    ...opts,
    query: {
      ...rest,
      group_code: group_code === UNGROUPED_CODE ? '' : group_code,
    } as Record<string, QueryValue>,
  })
}

export async function getResearch(code: string, opts?: RequestOptions): Promise<ResearchDetail> {
  return internalApi.get<ResearchDetail>(`${BASE}/researches/${seg(code)}`, opts)
}

// The deep search: where the query occurs IN THE BODIES of the areas and notes and in the sources'
// material. The detail carries the nested entities without their bodies — the material of one
// research runs to tens of megabytes — so the client has nothing to search them by. Codes only.
export interface DeepSearchResult {
  areas: string[]
  notes: string[]
  sources: string[]
}

export async function searchResearchBodies(
  code: string,
  query: string,
  opts?: RequestOptions,
): Promise<DeepSearchResult> {
  return internalApi.get<DeepSearchResult>(`${BASE}/researches/${seg(code)}/search`, {
    ...opts,
    query: { q: query },
  })
}

// ── Groups ────────────────────────────────────────────────────────────────────

export interface GroupRow {
  code: string
  title: string
  description: string
  /** An icon name from the `shared/icons.ts` registry. */
  icon: string
  /** A color name from the `shared/colors.ts` registry. */
  color: string
  /** A larger `sort` stands higher. */
  sort: number
  updated_at: string
  deleted_at: string | null
}

// A card of the groups page: the group and how many researches it holds.
export interface GroupListRow extends GroupRow {
  research_count: number
  // When the group was last worked in — the latest update among its researches; null for an empty
  // one. NOT the group's own `updated_at`, which a rename or a new icon moves.
  research_updated_at: string | null
}

export interface GroupBody {
  title: string
  description?: string
  icon?: string
  color?: string
  sort?: number
}

// What the backend sorts the groups by. `sort` is the manual position from the group form — one of
// the keys, not the only order. The order is the order of the sort picker.
export const GROUP_SORT_FIELDS = [
  'research_updated_at',
  'sort',
  'title',
  'research_count',
  'created_at',
] as const

export type GroupSortBy = (typeof GROUP_SORT_FIELDS)[number]

export function resolveGroupSortBy(value: string): GroupSortBy {
  return GROUP_SORT_FIELDS.includes(value as GroupSortBy)
    ? (value as GroupSortBy)
    : GROUP_SORT_FIELDS[0]
}

export interface ListGroupsParams {
  sort_by?: GroupSortBy
  sort_dir?: SortDir
  include_deleted?: boolean
}

export async function listGroups(
  params: ListGroupsParams = {},
  opts?: RequestOptions,
): Promise<GroupListRow[]> {
  return internalApi.get<GroupListRow[]>(`${BASE}/groups`, {
    ...opts,
    query: { ...params } as Record<string, QueryValue>,
  })
}

// Which groups stay on the groups page: the backend searches the group itself and the whole text
// of its researches, area and note bodies included — the client has none of them. Codes only: the
// cards are loaded, only which of them to show is needed. `ungrouped` — about the pseudo-group.
export interface GroupSearchResult {
  codes: string[]
  ungrouped: boolean
}

export async function searchGroups(
  query: string,
  params?: { in_researches?: boolean },
  opts?: RequestOptions,
): Promise<GroupSearchResult> {
  return internalApi.get<GroupSearchResult>(`${BASE}/groups/search`, {
    ...opts,
    query: { q: query, ...params },
  })
}

export async function getGroup(code: string, opts?: RequestOptions): Promise<GroupRow> {
  return internalApi.get<GroupRow>(`${BASE}/groups/${seg(code)}`, opts)
}

export async function createGroup(body: GroupBody, opts?: RequestOptions): Promise<GroupRow> {
  return internalApi.post<GroupRow>(`${BASE}/groups`, body, opts)
}

export async function updateGroup(
  code: string,
  body: GroupBody,
  opts?: RequestOptions,
): Promise<GroupRow> {
  return internalApi.put<GroupRow>(`${BASE}/groups/${seg(code)}`, body, opts)
}

// What becomes of the researches of a group sent to the trash: taken out of it, moved to another
// group, or sent to the trash with it.
export type ResearchesAction = 'detach' | 'move' | 'delete'

export interface DeleteGroupParams {
  researches: ResearchesAction
  /** Where to move them; required with `researches: 'move'`. */
  move_to?: string | null
}

/** To the trash; `restoreEntity('group', …)` brings it back. */
export async function deleteGroup(
  code: string,
  params?: DeleteGroupParams,
  opts?: RequestOptions,
): Promise<void> {
  await internalApi.del<void>(`${BASE}/groups/${seg(code)}`, undefined, {
    ...opts,
    query: { ...params } as Record<string, QueryValue>,
  })
}

// null — take the research out of its group.
export async function setResearchGroup(
  researchCode: string,
  groupCode: string | null,
  opts?: RequestOptions,
): Promise<ResearchDetail> {
  return internalApi.put<ResearchDetail>(
    `${BASE}/researches/${seg(researchCode)}/group`,
    { group_code: groupCode },
    opts,
  )
}

/** To the trash, with everything under it; `restoreEntity('research', …)` brings it back. */
export async function deleteResearch(code: string, opts?: RequestOptions): Promise<void> {
  await internalApi.del<void>(`${BASE}/researches/${seg(code)}`, undefined, opts)
}

// ── The trash ─────────────────────────────────────────────────────────────────
// A source has no trash of its own: it goes and comes back with its query, area or research.

const TRASH_PATH = {
  group: 'groups',
  research: 'researches',
  area: 'areas',
  note: 'notes',
  query: 'source-queries',
} as const

export type TrashEntity = keyof typeof TRASH_PATH

export async function restoreEntity(
  entity: TrashEntity,
  code: string,
  opts?: RequestOptions,
): Promise<void> {
  await internalApi.post<unknown>(`${BASE}/${TRASH_PATH[entity]}/${seg(code)}/restore`, undefined, opts)
}

/** Deleted from the database for good: there will be nothing to restore. */
export async function purgeEntity(
  entity: TrashEntity,
  code: string,
  opts?: RequestOptions,
): Promise<void> {
  await internalApi.del<void>(`${BASE}/${TRASH_PATH[entity]}/${seg(code)}/purge`, undefined, opts)
}

// ── Titles and descriptions ───────────────────────────────────────────────────
// Narrow handlers (`…/title`, `…/description`) answering with the whole fresh detail: the page does
// not assemble the new state from the answer and the old object piece by piece. An empty
// description means "erase it".

export async function renameResearch(
  code: string,
  title: string,
  opts?: RequestOptions,
): Promise<ResearchDetail> {
  return internalApi.put<ResearchDetail>(`${BASE}/researches/${seg(code)}/title`, { title }, opts)
}

export async function renameArea(code: string, title: string): Promise<AreaDetail> {
  return internalApi.put<AreaDetail>(`${BASE}/areas/${seg(code)}/title`, { title })
}

export async function renameNote(code: string, title: string): Promise<NoteDetail> {
  return internalApi.put<NoteDetail>(`${BASE}/notes/${seg(code)}/title`, { title })
}

export async function editResearchDescription(
  code: string,
  description: string,
): Promise<ResearchDetail> {
  return internalApi.put<ResearchDetail>(
    `${BASE}/researches/${seg(code)}/description`,
    { description },
  )
}

export async function editAreaDescription(code: string, description: string): Promise<AreaDetail> {
  return internalApi.put<AreaDetail>(`${BASE}/areas/${seg(code)}/description`, { description })
}

export async function editNoteDescription(code: string, description: string): Promise<NoteDetail> {
  return internalApi.put<NoteDetail>(`${BASE}/notes/${seg(code)}/description`, { description })
}

// ── Areas, queries, notes, sources ────────────────────────────────────────────

export async function getArea(code: string, opts?: RequestOptions): Promise<AreaDetail> {
  return internalApi.get<AreaDetail>(`${BASE}/areas/${seg(code)}`, opts)
}

export async function getSourceQuery(code: string, opts?: RequestOptions): Promise<SourceQueryDetail> {
  return internalApi.get<SourceQueryDetail>(`${BASE}/source-queries/${seg(code)}`, opts)
}

export async function listAreaQueries(areaCode: string, opts?: RequestOptions): Promise<SourceQueryRow[]> {
  return internalApi.get<SourceQueryRow[]>(`${BASE}/areas/${seg(areaCode)}/queries`, opts)
}

export async function listAreaDocuments(areaCode: string, opts?: RequestOptions): Promise<SourceDocumentRow[]> {
  return internalApi.get<SourceDocumentRow[]>(`${BASE}/areas/${seg(areaCode)}/documents`, opts)
}

export async function listResearchDocuments(
  researchCode: string,
  opts?: RequestOptions,
): Promise<SourceDocumentRow[]> {
  return internalApi.get<SourceDocumentRow[]>(`${BASE}/researches/${seg(researchCode)}/documents`, opts)
}

export async function getNote(code: string, opts?: RequestOptions): Promise<NoteDetail> {
  return internalApi.get<NoteDetail>(`${BASE}/notes/${seg(code)}`, opts)
}

export async function getSourceDocument(code: string, opts?: RequestOptions): Promise<SourceDocumentDetail> {
  return internalApi.get<SourceDocumentDetail>(`${BASE}/source-documents/${seg(code)}`, opts)
}

// ── Fetching the material again ───────────────────────────────────────────────
// One source at a time from its row's menu: the source goes back to the review queue whatever its
// status (the verdict was passed on the old material). The answer is the row itself — its new
// status tells how it ended: `pending` — the material came, `error` — still none.
//
// Many at once go by a plan (`unfetched`) in pieces (`refetchSources`): hundreds of pages fit
// neither the zone's ceiling of a request nor a person's idea of what is going on.

// The pages are fetched by web search, and that outlives the zone's ordinary 20 s: a scraper's
// batch waits out both tries of its daemon, over six minutes, and a page the primary route missed
// goes through the fallback after it — the same ceiling as web search's own refetch.
const REFETCH_TIMEOUT_MS = 14 * 60 * 1000

/** A page without material: how many sources wait for it and why it did not come. */
export interface UnfetchedPage {
  /** The code of ONE of the waiting sources — a refetch is asked by source, the page is fixed. */
  code: string
  url: string | null
  title: string | null
  /** The page's last attempt — a web search fetch error code. */
  error: string | null
  sources: number
}

export interface UnfetchedPlan {
  pages: UnfetchedPage[]
  sources_total: number
  /** How many codes go at once: the backend knows the size, it depends on the fetch engine. */
  chunk_size: number
}

const UNFETCHED_LEVEL = { research: 'researches', area: 'areas' } as const

export type SourcesLevel = keyof typeof UNFETCHED_LEVEL

export async function listUnfetched(
  level: SourcesLevel,
  code: string,
  opts: RequestOptions = {},
): Promise<UnfetchedPlan> {
  return internalApi.get<UnfetchedPlan>(
    `${BASE}/${UNFETCHED_LEVEL[level]}/${seg(code)}/documents/unfetched`,
    opts,
  )
}

/** One piece of a plan. A code that is gone is skipped silently: only the rows touched answer. */
export async function refetchSources(
  codes: string[],
  opts: RequestOptions = {},
): Promise<SourceDocumentRow[]> {
  return internalApi.post<SourceDocumentRow[]>(
    `${BASE}/documents/refetch`,
    { codes },
    { timeoutMs: REFETCH_TIMEOUT_MS, ...opts },
  )
}

export async function refetchSourceDocument(code: string): Promise<SourceDocumentRow> {
  return internalApi.post<SourceDocumentRow>(
    `${BASE}/source-documents/${seg(code)}/refetch`,
    undefined,
    { timeoutMs: REFETCH_TIMEOUT_MS },
  )
}
