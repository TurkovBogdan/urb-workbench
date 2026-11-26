import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { getSourceQuery, type SourceQueryDetail } from '../api'

// A query's page: the search itself and the sources it found, in the order of the run.
export const useQueryDetailStore = defineStore('research-query-detail', () => {
  const query = ref<SourceQueryDetail | null>(null)
  const loading = ref(false)
  const error = ref<unknown>(null)

  const deleted = computed(() => Boolean(query.value?.deleted_at))
  const documents = computed(() => query.value?.documents ?? [])

  let current = ''

  async function load(code: string) {
    current = code
    loading.value = true
    error.value = null
    try {
      const data = await getSourceQuery(code, { report: false })
      if (current !== code) return
      query.value = data
    } catch (e) {
      if (current !== code) return
      error.value = e
      query.value = null
    } finally {
      if (current === code) loading.value = false
    }
  }

  return { query, deleted, documents, loading, error, load }
})
