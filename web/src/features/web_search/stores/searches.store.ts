import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { DEFAULT_PAGE_SIZE } from '@/constants/pagination'

import {
  createSearch,
  listEngines,
  listSearches,
  type CreateSearchBody,
  type EnginesInfo,
  type RunStatus,
  type SearchRow,
  type SortDir,
} from '../api'

// The list of search runs. Each filter is its own ref; `load()` builds the params and drops the
// empty ones. Sorting is on the server by a click on a column (sortBy = the column, sortDir = the
// direction); the newest first by default.
export const useSearchesStore = defineStore('web_search-searches', () => {
  const query = ref('')
  const status = ref<RunStatus | null>(null)
  const searchEngine = ref<string | null>(null)
  const sortBy = ref('created_at')
  const sortDir = ref<SortDir>('desc')
  const page = ref(1)
  const pageSize = ref(DEFAULT_PAGE_SIZE)

  const items = ref<SearchRow[]>([])
  const total = ref(0)
  const loading = ref(false)
  // The refusal itself, not its text: `SectionError` tells «no such thing» from a failure by the
  // response status and takes the wording from `errorText`.
  const error = ref<unknown>(null)

  // What the launch form chooses from and its limits; loaded once per visit of the list.
  const engines = ref<EnginesInfo | null>(null)
  const creating = ref(false)

  const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))
  const hasActiveFilters = computed(() => !!query.value || !!status.value || !!searchEngine.value)

  async function load() {
    loading.value = true
    error.value = null
    try {
      const res = await listSearches({
        query: query.value || undefined,
        status: status.value,
        search_engine: searchEngine.value,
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

  async function loadEngines() {
    engines.value = await listEngines()
  }

  // Fire-and-forget: the backend runs the search in the background; the list is reread at once.
  async function create(body: CreateSearchBody) {
    creating.value = true
    try {
      await createSearch(body)
      resetPage()
      await load()
    } finally {
      creating.value = false
    }
  }

  function resetPage() {
    page.value = 1
  }

  function clearFilters() {
    query.value = ''
    status.value = null
    searchEngine.value = null
    resetPage()
  }

  return {
    query, status, searchEngine, sortBy, sortDir, page, pageSize,
    items, total, loading, error,
    engines, creating,
    pageCount, hasActiveFilters,
    load, loadEngines, create, resetPage, clearFilters,
  }
})
