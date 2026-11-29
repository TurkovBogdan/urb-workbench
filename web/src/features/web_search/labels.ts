import { useI18n } from 'vue-i18n'
import type { RunStatus } from './api'

type BadgeColor = 'accent' | 'success' | 'error' | 'warn' | 'muted'

// A status → the StatusBadge colour. The text of a status comes from the dictionary
// (`web_search.status.<status>`): one machine for a run and a page.
export const STATUS_COLOR: Record<RunStatus, BadgeColor> = {
  pending: 'muted',
  processing: 'accent',
  done: 'success',
  error: 'error',
}

export const STATUSES: RunStatus[] = ['pending', 'processing', 'done', 'error']

// The backend names why an attempt brought no material by a code of its vocabulary
// (`web_search/constants.py`). The text is the dictionary's `web_search.fetch_error.<code>`; a
// code the dictionary does not know yet shows as it came.
export function useFetchErrorLabels() {
  const { t, te } = useI18n()

  function fetchErrorText(code: string | null): string {
    if (!code) return ''
    const key = `web_search.fetch_error.${code}`
    return te(key) ? t(key) : code
  }

  return { fetchErrorText }
}
