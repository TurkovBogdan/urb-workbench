import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { DEFAULT_PAGE_SIZE } from '@/constants/pagination'

import { listPages, refetchPage, type PageRow, type RunStatus, type SortDir } from '../api'

// The list of pages. The text filter goes by the url. Sorting is on the server by a click on a
// column; the newest first by default.
export const usePagesStore = defineStore('content_search-pages', () => {
  const query = ref('')
  const status = ref<RunStatus | null>(null)
  const host = ref<string | null>(null)
  const sortBy = ref('created_at')
  const sortDir = ref<SortDir>('desc')
  const page = ref(1)
  const pageSize = ref(DEFAULT_PAGE_SIZE)

  const items = ref<PageRow[]>([])
  const total = ref(0)
  const loading = ref(false)
  // The refusal itself, not its text: `SectionError` tells «no such thing» from a failure by the
  // response status and takes the wording from `errorText`.
  const error = ref<unknown>(null)
  // The rows a refetch by hand is under way for — each its own: a slow page does not hold others.
  const refetching = ref(new Set<string>())

  const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))
  const hasActiveFilters = computed(() => !!query.value || !!status.value || !!host.value)

  async function load() {
    loading.value = true
    error.value = null
    try {
      const res = await listPages({
        query: query.value || undefined,
        status: status.value,
        host: host.value,
        sort_by: sortBy.value,
        sort_dir: sortDir.value,
        page: page.value,
        page_size: pageSize.value,
      })
      items.value = res.items
      total.value = res.total
    } catch (e) {
      error.value = e
    } finally {
      loading.value = false
    }
  }

  /**
   * «Fetch it again» from a row, by the policy of the settings. A refusal is swallowed: the
   * client's toast has already reported it, and the answer either way is the list read anew.
   */
  async function refetch(code: string) {
    refetching.value = new Set(refetching.value).add(code)
    try {
      await refetchPage(code)
    } catch {
      // see above
    } finally {
      const rest = new Set(refetching.value)
      rest.delete(code)
      refetching.value = rest
    }
    await load()
  }

  function resetPage() {
    page.value = 1
  }

  function clearFilters() {
    query.value = ''
    status.value = null
    host.value = null
    resetPage()
  }

  return {
    query, status, host, sortBy, sortDir, page, pageSize,
    items, total, loading, error, refetching,
    pageCount, hasActiveFilters,
    load, refetch, resetPage, clearFilters,
  }
})
