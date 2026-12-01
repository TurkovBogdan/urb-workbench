import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  editAreaDescription,
  getArea,
  listAreaDocuments,
  listAreaQueries,
  renameArea,
  type AreaDetail,
  type SourceDocumentRow,
  type SourceQueryRow,
} from '../api'
import { matchesQuery, normalizeQuery } from '../search'

// An area's page: its brief (objective / scope / expectations), its result (the body), its queries
// and sources. The sources are loaded by the store, not the table: the page owns the data, the
// component only shows it.
export const useAreaDetailStore = defineStore('research-area-detail', () => {
  const area = ref<AreaDetail | null>(null)
  const queries = ref<SourceQueryRow[]>([])
  const sources = ref<SourceDocumentRow[]>([])
  const loading = ref(false)
  const error = ref<unknown>(null)

  const deleted = computed(() => Boolean(area.value?.deleted_at))

  // ── The page's search ─────────────────────────────────────────────────────────
  // The same promise as on a research, without the catching-up half: EVERYTHING searched — the
  // result and the sources' review included — is on the client already.
  const search = ref('')
  const needle = computed(() => normalizeQuery(search.value))
  const searching = computed(() => needle.value.length > 0)

  // The description and the brief are two cards and two places: "what the area is about" in one's
  // own words and the brief the agent filled in. Searched apart, as they are shown apart.
  const briefMatches = computed(() =>
    matchesQuery([area.value?.title, area.value?.description], needle.value),
  )
  const taskMatches = computed(() =>
    matchesQuery(
      [area.value?.objective, area.value?.scope, area.value?.expectations],
      needle.value,
    ),
  )
  const bodyMatches = computed(() => matchesQuery([area.value?.body], needle.value))

  const filteredQueries = computed(() =>
    queries.value.filter((query) => matchesQuery([query.query], needle.value)),
  )

  // A source is matched by its `summary`/`note` too — the table does not show them, but they are
  // its review.
  const filteredSources = computed(() =>
    sources.value.filter((source) =>
      matchesQuery([source.title, source.url, source.summary, source.note], needle.value),
    ),
  )

  const matchCount = computed(
    () =>
      Number(briefMatches.value) +
      Number(taskMatches.value) +
      Number(bodyMatches.value) +
      filteredQueries.value.length +
      filteredSources.value.length,
  )

  let current = ''

  async function load(code: string) {
    if (code !== current) search.value = ''
    current = code
    loading.value = true
    error.value = null
    try {
      const [areaData, queryRows, sourceRows] = await Promise.all([
        getArea(code, { report: false }),
        listAreaQueries(code, { report: false }),
        listAreaDocuments(code, { report: false }),
      ])
      if (current !== code) return
      area.value = areaData
      queries.value = queryRows
      sources.value = sourceRows
    } catch (e) {
      if (current !== code) return
      error.value = e
      area.value = null
      queries.value = []
      sources.value = []
    } finally {
      if (current === code) loading.value = false
    }
  }

  // A refused rename ends here: the client's toast has said it, and the edit stays open with the
  // typed text (a NEW title closes it). `error` is about reading the section, not this.
  const renaming = ref(false)

  async function rename(title: string) {
    const code = area.value?.code
    if (!code) return
    renaming.value = true
    try {
      area.value = await renameArea(code, title)
    } catch {
      // See above.
    } finally {
      renaming.value = false
    }
  }

  const describing = ref(false)

  async function saveDescription(description: string): Promise<boolean> {
    const code = area.value?.code
    if (!code) return false
    describing.value = true
    try {
      area.value = await editAreaDescription(code, description)
      return true
    } catch {
      return false
    } finally {
      describing.value = false
    }
  }

  return {
    area, deleted, queries, sources, loading, error, renaming, describing,
    search, searching, briefMatches, taskMatches, bodyMatches,
    filteredQueries, filteredSources, matchCount,
    load, rename, saveDescription,
  }
})
