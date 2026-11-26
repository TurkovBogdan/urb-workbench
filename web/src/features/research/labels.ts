import { useI18n } from 'vue-i18n'

import type { NoteKind, SourceStatus } from './api'

type BadgeColor = 'accent' | 'success' | 'error' | 'warn' | 'muted'

// A source's status → the StatusBadge colour. The text — `research.source.status.<status>`.
export const SOURCE_STATUS_COLOR: Record<SourceStatus, BadgeColor> = {
  pending: 'warn',
  kept: 'success',
  filtered: 'muted',
  error: 'error',
}

// A note's kind → the StatusBadge colour. The text — `research.note.kind.<kind>`.
export const NOTE_KIND_COLOR: Record<NoteKind, BadgeColor> = {
  result: 'success',
  idea: 'accent',
  question: 'warn',
  memory: 'muted',
  decision: 'accent',
  clarification: 'muted',
}

// Why a page brought no material comes as a code of content search's vocabulary of fetch errors
// (`content_search/constants.py`). The text is this feature's own `research.fetch_error.<code>` — a
// feature does not read another's dictionary; a code the dictionary does not know shows as it came.
export function useFetchErrorLabels() {
  const { t, te } = useI18n()

  function fetchErrorText(code: string | null | undefined): string {
    if (!code) return ''
    const key = `research.fetch_error.${code}`
    return te(key) ? t(key) : code
  }

  return { fetchErrorText }
}
