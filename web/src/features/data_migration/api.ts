/**
 * The client of the `data_migration` API (backend: /internal/data-migration).
 *
 * The page asks nothing on entry. The person picks a `.urbk` file: it goes up as the request body
 * into the module's temporary folder. The import starts by a click — the backend checks the
 * archive, takes a copy of the installation and answers the plan — and the page sends the pieces
 * itself, one at a time (`runner.ts`).
 */

import { internalApi, internalUpload, type RequestOptions } from '@/api/client/internal'

const BASE = '/data-migration'

// The check of a whole archive and the copy of the installation come before the plan's answer: on
// the full export that is a minute or more, not the client's usual twenty seconds.
const START_TIMEOUT_MS = 15 * 60_000
// A piece of pages carries their material: megabytes, not the size of a list.
const PIECE_TIMEOUT_MS = 5 * 60_000

export interface UploadedArchive {
  upload_id: string
  file_name: string
  size: number
}

export interface ArchiveInfo {
  file_name: string
  archive_id: string
  /** The build's start, UTC, `YYYY-MM-DD HH:MM:SS`. */
  created_at: string
  install_id: string
  app_version: string
}

export interface PlannedTable {
  /** The snapshot's table — the key of its label. */
  table: string
  total: number
}

export interface RunPlan {
  code: string
  /** Where the copy taken before the import lies, on the server. */
  backup: string
  archive: ArchiveInfo
  tables: PlannedTable[]
}

export interface PieceResult {
  /** `null` — the run had nothing left. */
  table: string | null
  processed: number
  /** Written here. */
  added: number
  /** Here already: the code, the pair or, for a page, the url. */
  skipped: number
  /** What the rows hang on is not here. */
  missing: number
  /** Written, naming a run or a page the archive lacks. */
  dangling: number
  /** The table is walked. */
  done: boolean
  /** The whole import is walked. */
  finished: boolean
}

export function uploadArchive(
  file: File,
  onProgress: (loaded: number, total: number) => void,
  signal?: AbortSignal,
): Promise<UploadedArchive> {
  return internalUpload<UploadedArchive>(`${BASE}/uploads`, file, {
    query: { filename: file.name },
    onProgress,
    signal,
  })
}

/** Give the uploaded archive back without importing it. */
export async function dropUpload(uploadId: string): Promise<void> {
  await internalApi.del<void>(`${BASE}/uploads/${encodeURIComponent(uploadId)}`, undefined, {
    report: false,
  })
}

export function startRun(uploadId: string, opts?: RequestOptions): Promise<RunPlan> {
  return internalApi.post<RunPlan>(
    `${BASE}/runs`,
    { upload_id: uploadId },
    { timeoutMs: START_TIMEOUT_MS, ...opts },
  )
}

export function sendPiece(run: string, opts?: RequestOptions): Promise<PieceResult> {
  return internalApi.post<PieceResult>(`${BASE}/runs/${encodeURIComponent(run)}/pieces`, undefined, {
    timeoutMs: PIECE_TIMEOUT_MS,
    ...opts,
  })
}
