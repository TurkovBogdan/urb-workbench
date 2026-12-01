import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { getSourceDocument, type SourceDocumentDetail } from '../api'
import { matchesQuery, normalizeQuery } from '../search'

// A source's page — the target of a `RESEARCH_SOURCE@` code in a research's text.
export const useSourceDetailStore = defineStore('research-source-detail', () => {
  const source = ref<SourceDocumentDetail | null>(null)
  const loading = ref(false)
  const error = ref<unknown>(null)

  const deleted = computed(() => Boolean(source.value?.deleted_at))

  // The source's material is on the client whole, so the page searches it itself.
  const search = ref('')
  const needle = computed(() => normalizeQuery(search.value))
  const searching = computed(() => needle.value.length > 0)

  // The source's card — its name, address and review: what it turned out good for and what is wrong.
  const briefMatches = computed(() =>
    matchesQuery(
      [source.value?.title, source.value?.url, source.value?.summary, source.value?.note],
      needle.value,
    ),
  )
  const bodyMatches = computed(() => matchesQuery([source.value?.body], needle.value))

  const matchCount = computed(() => Number(briefMatches.value) + Number(bodyMatches.value))

  let current = ''

  async function load(code: string) {
    if (code !== current) search.value = ''
    current = code
    loading.value = true
    error.value = null
    try {
      const data = await getSourceDocument(code, { report: false })
      if (current !== code) return
      source.value = data
    } catch (e) {
      if (current !== code) return
      error.value = e
      source.value = null
    } finally {
      if (current === code) loading.value = false
    }
  }

  return {
    source, deleted, loading, error,
    search, searching, briefMatches, bodyMatches, matchCount,
    load,
  }
})
