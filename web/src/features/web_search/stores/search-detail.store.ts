import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { getSearch, type SearchDetail } from '../api'

// The page of a run: the run itself and its results with the fields of their pages.
export const useSearchDetailStore = defineStore('web_search-search-detail', () => {
  const search = ref<SearchDetail | null>(null)
  const loading = ref(false)
  // The refusal itself, not its text: `SectionError` tells «no such thing» from a failure by the
  // response status and takes the wording from `errorText`.
  const error = ref<unknown>(null)

  const results = computed(() => search.value?.results ?? [])

  async function load(code: string) {
    loading.value = true
    error.value = null
    try {
      search.value = await getSearch(code)
    } catch (e) {
      error.value = e
      search.value = null
    } finally {
      loading.value = false
    }
  }

  return { search, results, loading, error, load }
})
