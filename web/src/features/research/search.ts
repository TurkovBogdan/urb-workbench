import { computed, type WritableComputedRef } from 'vue'
import { IconFileText, IconNotes, IconWorldSearch } from '@tabler/icons-vue'

import type { SearchScope } from '@/components/SearchField.vue'

import type { SearchScopes } from './stores/researches.store'

// The matching rule of the search over a detail page. Case is ignored, and an empty query matches
// everything: "the filter is off" needs no branch of its own in every consumer.
export function normalizeQuery(query: string): string {
  return query.trim().toLowerCase()
}

export function matchesQuery(fields: (string | null | undefined)[], needle: string): boolean {
  if (!needle) return true
  return fields.some((field) => field && field.toLowerCase().includes(needle))
}

// The deep search service's `MIN_QUERY_LENGTH`: for a single letter the backend would read every
// body of the research for a useless answer, so the client does not ask.
export const MIN_DEEP_QUERY_LENGTH = 2

// ── One "deeper" scope at the search field ────────────────────────────────────
// The groups page and a group's page share one meaning of it — "go one layer below what the page
// shows": the researches of a group there, the texts of the researches here. What lies below is
// the page's to name; the backend takes a flag, `SearchField` speaks in a set of keys — the adapter
// lives here.
const DEEPER_SCOPE = 'deeper'

export function deeperScope(label: string): SearchScope[] {
  return [{ key: DEEPER_SCOPE, icon: IconFileText, label }]
}

export function deeperScopeModel(
  enabled: () => boolean,
  toggle: (value: boolean) => void,
): WritableComputedRef<string[]> {
  return computed({
    get: () => (enabled() ? [DEEPER_SCOPE] : []),
    set: (keys) => toggle(keys.includes(DEEPER_SCOPE)),
  })
}

// ── Three scopes of the registry's search ─────────────────────────────────────
// The registry shows EVERY research, so its haystack is built in layers rather than one depth: the
// research's body, what is written inside it (areas with their brief and notes) and the sources'
// material. The title and description are always in it — they name a research in the list, and a
// base that could be switched off would make a search that misses the research by its name.
export const SCOPE_BODY = 'body'
export const SCOPE_AREAS_AND_NOTES = 'areas_and_notes'
export const SCOPE_SOURCES = 'sources'

const SCOPE_ICONS = {
  [SCOPE_BODY]: IconFileText,
  [SCOPE_AREAS_AND_NOTES]: IconNotes,
  [SCOPE_SOURCES]: IconWorldSearch,
}

/** The field's scopes; the labels come from the page — the dictionary is the feature's. */
export function registryScopes(label: (scope: string) => string): SearchScope[] {
  return Object.entries(SCOPE_ICONS).map(([key, icon]) => ({ key, icon, label: label(key) }))
}

export function registryScopesModel(
  scopes: () => SearchScopes,
  apply: (next: SearchScopes) => void,
): WritableComputedRef<string[]> {
  return computed({
    get: () => {
      const { inBody, inAreasAndNotes, inSources } = scopes()
      return [
        ...(inBody ? [SCOPE_BODY] : []),
        ...(inAreasAndNotes ? [SCOPE_AREAS_AND_NOTES] : []),
        ...(inSources ? [SCOPE_SOURCES] : []),
      ]
    },
    set: (keys) =>
      apply({
        inBody: keys.includes(SCOPE_BODY),
        inAreasAndNotes: keys.includes(SCOPE_AREAS_AND_NOTES),
        inSources: keys.includes(SCOPE_SOURCES),
      }),
  })
}
