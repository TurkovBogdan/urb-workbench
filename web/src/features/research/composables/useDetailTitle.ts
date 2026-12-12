import { useRoute } from 'vue-router'
import { usePageTitle } from '@/composables/usePageTitle'

/**
 * The tab names the record of a detail page — shared by the five pages of the frame, as
 * `useDetailReload` is.
 *
 * The store keeps the previous record while the next one loads: only the record the address names
 * lends its name, and until it arrives the tab keeps the route's title.
 */
export function useDetailTitle<T extends { code: string }>(
  record: () => T | null | undefined,
  name: (record: T) => string | null | undefined,
): void {
  const route = useRoute()

  usePageTitle(() => {
    const shown = record()
    const addressed = String(route.params.code ?? '').toUpperCase()
    return shown?.code === addressed ? name(shown) : null
  })
}
