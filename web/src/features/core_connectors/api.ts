/**
 * API client of the access module (backend: /internal/connectors + /internal/accesses).
 *
 * Two surfaces: the connectors' passports — what can be configured at all, and the access records —
 * what we hold. A secret never comes out: the record's values carry the sentinel `NOT_CHANGED`
 * instead of it, and the field descriptor the flag `is_set`. The same sentinel (or an empty string)
 * on the way back means «not changed»; a field is erased only by an explicit `clear`.
 *
 * Texts that arrive from the backend (group names, connector descriptions, field labels, metric
 * labels) are English literals: `labels.ts` translates them by their codes.
 */

import { internalApi, type RequestOptions } from '@/api/client/internal'
import type { FieldDescriptor } from '@/shared/settings-fields'

const CONNECTORS = '/connectors'
const ACCESSES = '/accesses'

// The live calls wait as long as the backend lets them: the module's settings cap a check or the
// state of a record at `balance_timeout` (up to 120 s, `core_connectors/settings.py`). The client's
// own 20 s would cut a slow service into a failed request; a margin above the cap leaves the verdict
// to the backend.
const LIVE_CALL_TIMEOUT_MS = 130_000

/** A secret is not handed out — this sentinel comes and goes in its place. */
export const SECRET_UNCHANGED = 'NOT_CHANGED'

export type AccessStatusCode = 'disabled' | 'unconfigured' | 'undecryptable' | 'error' | 'ok'

/** A connector's passport: what the service is and which fields an access to it consists of. */
export interface ConnectorPassport {
  service: string
  name: string
  description: string
  // The reference's group code; empty — the card goes to «Other».
  group: string
  owner: string
  has_balance: boolean
  fields: FieldDescriptor[]
}

/**
 * A group of the reference: what a service is by its nature.
 *
 * The name and the description are translated by the code (`core_connectors.group.<code>.*`) with
 * the backend literal as the fallback, the icon is a kebab name for `@/shared/icons`.
 */
export interface ConnectorGroup {
  code: string
  name: string
  description: string
  icon: string
}

/** A record's diagnosis: the first four come without the network, `error` — from a live check. */
export interface AccessStatus {
  status: AccessStatusCode
  detail: string | null
}

// One balance metric: a money value OR «used of the total». `code` keys the label's translation.
export interface BalanceMetric {
  label: string
  code: string
  amount: number | null
  currency: string | null
  used: number | null
  total: number | null
  used_percent: number | null
  unit: string | null
}

/**
 * Why a live call failed. `error` is the backend's English diagnosis; `error_code` (the same form as
 * the API refusals' codes) and `error_params` let the interface word it. An empty code — a failure
 * nobody foresaw, shown by its text.
 */
export interface Diagnosis {
  error: string | null
  error_code: string
  error_params: Record<string, string | number>
}

// A connector's balance: the metrics it has (balance, key limit, credits…). error — when not read;
// unlimited — the service has no limits at all, which is neither a failure nor «unavailable».
export interface ConnectorBalance extends Diagnosis {
  service: string
  name: string
  metrics: BalanceMetric[]
  unlimited: boolean
}

/** The result of a live check of an access. */
export interface ConnectorCheck extends Diagnosis {
  ok: boolean
  latency_ms: number | null
}

/**
 * A connection to a service. A connector may have several (the scraper direct and through a VPN);
 * modules go through the first one unless their settings pick another. The list comes in the
 * order of creation, so the first one is the first element.
 */
export interface AccessRow {
  id: number
  enabled: boolean
  connector: string
  connector_name: string
  // The connection's title; `null` — untitled.
  title: string | null
  status: AccessStatus
  created_at: string
  updated_at: string
}

/** A row + the balance read live. The check is not part of it — it runs by a button. */
export interface AccessView extends AccessRow {
  has_balance: boolean
  balance: ConnectorBalance | null
}

/** A record for the form: values (secrets — as the sentinel) + the descriptors of its fields. */
export interface AccessDetail extends AccessRow {
  values: Record<string, string>
  fields: FieldDescriptor[]
}

export interface AccessPayload {
  enabled?: boolean
  // An empty string removes the title.
  title?: string
  values?: Record<string, string>
  clear?: string[]
}

export async function fetchConnectors(opts?: RequestOptions): Promise<ConnectorPassport[]> {
  return internalApi.get<ConnectorPassport[]>(CONNECTORS, opts)
}

export async function fetchConnectorGroups(opts?: RequestOptions): Promise<ConnectorGroup[]> {
  return internalApi.get<ConnectorGroup[]>(`${CONNECTORS}/groups`, opts)
}

/** The records with their statuses, no external calls: the balance is not read here. */
export async function fetchAccesses(opts?: RequestOptions): Promise<AccessView[]> {
  return internalApi.get<AccessView[]>(ACCESSES, opts)
}

/** One record after the live balance poll — its balance and the status the poll gave. */
export async function fetchAccessState(id: number, opts?: RequestOptions): Promise<AccessView> {
  return internalApi.get<AccessView>(`${ACCESSES}/${id}/state`, {
    timeoutMs: LIVE_CALL_TIMEOUT_MS,
    ...opts,
  })
}

export async function fetchAccess(id: number, opts?: RequestOptions): Promise<AccessDetail> {
  return internalApi.get<AccessDetail>(`${ACCESSES}/${id}`, opts)
}

export async function createAccess(
  connector: string,
  payload: AccessPayload,
  opts?: RequestOptions,
): Promise<AccessRow> {
  return internalApi.post<AccessRow>(ACCESSES, { connector, ...payload }, opts)
}

export async function updateAccess(
  id: number,
  payload: AccessPayload,
  opts?: RequestOptions,
): Promise<AccessRow> {
  return internalApi.put<AccessRow>(`${ACCESSES}/${id}`, payload, opts)
}

export async function deleteAccess(id: number, opts?: RequestOptions): Promise<void> {
  await internalApi.del<void>(`${ACCESSES}/${id}`, undefined, opts)
}

export async function checkAccess(id: number, opts?: RequestOptions): Promise<ConnectorCheck> {
  return internalApi.post<ConnectorCheck>(`${ACCESSES}/${id}/check`, undefined, {
    timeoutMs: LIVE_CALL_TIMEOUT_MS,
    ...opts,
  })
}
