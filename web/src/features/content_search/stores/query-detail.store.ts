import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { getQuery, type QueryDetail } from '../api'

// The page of a run: the run itself and its results with the fields of their pages.
export const useQueryDetailStore = defineStore('content_search-query-detail', () => {
  const query = ref<QueryDetail | null>(null)
  const loading = ref(false)
  // The refusal itself, not its text: `SectionError` tells «no such thing» from a failure by the
  // response status and takes the wording from `errorText`.
  const error = ref<unknown>(null)

  const results = computed(() => query.value?.results ?? [])

  async function load(code: string) {
    loading.value = true
    error.value = null
    try {
      query.value = await getQuery(code)
    } catch (e) {
      error.value = e
      query.value = null
    } finally {
      loading.value = false
    }
  }

  return { query, results, loading, error, load }
})
