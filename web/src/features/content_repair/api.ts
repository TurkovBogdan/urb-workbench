/**
 * The client of the `content_repair` API (backend: /internal/content-repair).
 *
 * The page reads the overview on entry and nothing more; a run starts by the person's click — the
 * backend takes a copy of the installation, builds the map of codes and answers the plan — and the
 * page sends the pieces itself, one at a time (`runner.ts`).
 */

import { internalApi, type RequestOptions } from '@/api/client/internal'

const BASE = '/content-repair'

// The copy of the installation and the map of codes come before the plan's answer: on a large
// base that is minutes, not the client's usual twenty seconds.
const START_TIMEOUT_MS = 15 * 60_000
// A piece of downloaded pages or long documents takes longer than a list does.
const PIECE_TIMEOUT_MS = 5 * 60_000

export interface KindTotal {
  /** `<module>.<entity>` — the key of the kind's label. */
  kind: string
  total: number
}

export interface Overview {
  content_version: number
  kinds: KindTotal[]
}

export interface PlannedKind extends KindTotal {
  /** How many rows the server takes in one piece of this kind. */
  piece_rows: number
}

export interface RunPlan {
  code: string
  /** Where the copy taken before the run lies, on the server. */
  backup: string
  kinds: PlannedKind[]
}

/** A text left as it was: rewritten, it would not fit its column. */
export interface SkippedText {
  kind: string
  /** The row's codes — a file of a task is named by both. */
  codes: string[]
  field: string
  references: number
  length: number
  limit: number
}

export interface PieceResult {
  kind: string
  processed: number
  fixed: number
  skipped: SkippedText[]
  /** The kind is walked. */
  done: boolean
  /** The whole run is walked; the content version is 2. */
  finished: boolean
}

export function getOverview(opts?: RequestOptions): Promise<Overview> {
  return internalApi.get<Overview>(`${BASE}/overview`, opts)
}

export function startRun(opts?: RequestOptions): Promise<RunPlan> {
  return internalApi.post<RunPlan>(`${BASE}/runs`, undefined, {
    timeoutMs: START_TIMEOUT_MS,
    ...opts,
  })
}

export function sendPiece(
  run: string,
  kind: string,
  limit: number,
  opts?: RequestOptions,
): Promise<PieceResult> {
  return internalApi.post<PieceResult>(
    `${BASE}/runs/${encodeURIComponent(run)}/pieces`,
    { kind, limit },
    { timeoutMs: PIECE_TIMEOUT_MS, ...opts },
  )
}
