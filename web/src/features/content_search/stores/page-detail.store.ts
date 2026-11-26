import { ref } from 'vue'
import { defineStore } from 'pinia'

import { getPage, refetchPage, type PageDetail } from '../api'

// The page of a page: its state, its markdown text and every attempt to fetch it.
export const usePageDetailStore = defineStore('content_search-page-detail', () => {
  const page = ref<PageDetail | null>(null)
  const loading = ref(false)
  // The refusal itself, not its text: `SectionError` tells «no such thing» from a failure by the
  // response status and takes the wording from `errorText`.
  const error = ref<unknown>(null)
  const refetching = ref(false)

  async function load(code: string) {
    loading.value = true
    error.value = null
    try {
      page.value = await getPage(code)
    } catch (e) {
      error.value = e
      page.value = null
    } finally {
      loading.value = false
    }
  }

  /**
   * «Fetch it again» by hand; `fetchRoute` — `null` for the policy of the settings. The answer is
   * the page after the attempt. A refusal is swallowed: the client's toast has already reported
   * it, and the page on screen is still what the database holds.
   */
  async function refetch(fetchRoute: string | null) {
    if (!page.value) return
    refetching.value = true
    try {
      page.value = await refetchPage(page.value.code, fetchRoute)
    } catch {
      // see above
    } finally {
      refetching.value = false
    }
  }

  return { page, loading, error, refetching, load, refetch }
})
