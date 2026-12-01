import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'

import {
  editResearchDescription,
  getResearch,
  listResearchDocuments,
  renameResearch,
  searchResearchBodies,
  type ResearchDetail,
  type SourceDocumentRow,
} from '../api'
import { MIN_DEEP_QUERY_LENGTH, matchesQuery, normalizeQuery } from '../search'

// A research's page: its body, its areas and notes. The queries are not shown here — they belong
// to an area and are seen there (`/research/areas/…`).
export const useResearchDetailStore = defineStore('research-research-detail', () => {
  const research = ref<ResearchDetail | null>(null)
  const loading = ref(false)
  // The refusal itself, not its text: `SectionError` tells "no such thing" from a failure by the
  // response status and takes the wording from `errorText`.
  const error = ref<unknown>(null)

  const deleted = computed(() => Boolean(research.value?.deleted_at))
  const areas = computed(() => research.value?.areas ?? [])
  // Freshest first — the page's order, not the backend's: the agent gets the notes in the order
  // they appeared (a working log), the person needs "what was thought of last". The SQL date string
  // (`YYYY-MM-DD HH:MM:SS`) sorts lexically the way it sorts in time.
  const notes = computed(() =>
    [...(research.value?.notes ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
  )

  // The sources are loaded here rather than in the table: the page's search looks through them on a
  // par with the areas and notes, and a store cannot filter what a component owns.
  const sources = ref<SourceDocumentRow[]>([])

  // ── The page's search ─────────────────────────────────────────────────────────
  // One query for everything on the page. A source is matched by its `summary`/`note` too — the
  // table does not show them, but they are its review: "where in the research is X" would be
  // answered incompletely without them.
  const search = ref('')
  const needle = computed(() => normalizeQuery(search.value))
  const searching = computed(() => needle.value.length > 0)

  // The research itself is a document that is searched too: its description and body count as
  // places on a par with the nested entities.
  const briefMatches = computed(() =>
    matchesQuery([research.value?.title, research.value?.description], needle.value),
  )
  const bodyMatches = computed(() => matchesQuery([research.value?.body], needle.value))

  // ── The catching-up half ──────────────────────────────────────────────────────
  // The bodies of the areas and notes and the sources' material do not come to the client, so the
  // backend searches them and sends codes. The client shows its own matches at once and adds these
  // when they arrive.
  const deepAreas = ref(new Set<string>())
  const deepNotes = ref(new Set<string>())
  const deepSources = ref(new Set<string>())
  const deepSearching = ref(false)

  // Typing is faster than an answer: without a pause every intermediate query would read all the
  // bodies for nothing.
  const DEEP_DEBOUNCE_MS = 350
  let deepTimer: ReturnType<typeof setTimeout> | undefined
  let deepRun: AbortController | undefined

  function forgetDeep() {
    deepAreas.value = new Set()
    deepNotes.value = new Set()
    deepSources.value = new Set()
  }

  function cancelDeep() {
    clearTimeout(deepTimer)
    deepRun?.abort()
    deepRun = undefined
    deepSearching.value = false
  }

  async function runDeep(code: string, query: string) {
    const run = new AbortController()
    deepRun = run
    deepSearching.value = true
    try {
      // Quiet: the instant matches are on screen, and "failed" over them would confuse — the page
      // simply stays with them.
      const found = await searchResearchBodies(code, query, { signal: run.signal, report: false })
      if (deepRun !== run) return
      deepAreas.value = new Set(found.areas)
      deepNotes.value = new Set(found.notes)
      deepSources.value = new Set(found.sources)
    } catch {
      if (deepRun === run) forgetDeep()
    } finally {
      if (deepRun === run) {
        deepRun = undefined
        deepSearching.value = false
      }
    }
  }

  watch([needle, () => research.value?.code], ([query, code]) => {
    cancelDeep()
    forgetDeep()
    if (!code || query.length < MIN_DEEP_QUERY_LENGTH) return
    deepSearching.value = true
    deepTimer = setTimeout(() => runDeep(code, query), DEEP_DEBOUNCE_MS)
  })

  const filteredAreas = computed(() =>
    areas.value.filter(
      (area) =>
        matchesQuery([area.title, area.description], needle.value) || deepAreas.value.has(area.code),
    ),
  )
  const filteredNotes = computed(() =>
    notes.value.filter(
      (note) =>
        matchesQuery([note.title, note.description], needle.value) || deepNotes.value.has(note.code),
    ),
  )
  const filteredSources = computed(() =>
    sources.value.filter(
      (source) =>
        matchesQuery([source.title, source.url, source.summary, source.note], needle.value) ||
        deepSources.value.has(source.code),
    ),
  )

  // The description and the body count on a par with the nested entities: "found" answers "how
  // many places in the research are about this".
  const matchCount = computed(
    () =>
      Number(briefMatches.value) +
      Number(bodyMatches.value) +
      filteredAreas.value.length +
      filteredNotes.value.length +
      filteredSources.value.length,
  )

  // The latest navigation wins: a slower answer for a code already left is dropped.
  let current = ''

  async function load(code: string) {
    // The query survives a reload of the same research, not a move to another one: carried over, it
    // would search someone else's data.
    if (code !== current) search.value = ''
    current = code
    loading.value = true
    error.value = null
    try {
      const [data, sourceRows] = await Promise.all([
        getResearch(code, { report: false }),
        listResearchDocuments(code, { report: false }),
      ])
      if (current !== code) return
      research.value = data
      sources.value = sourceRows
    } catch (e) {
      if (current !== code) return
      error.value = e
      research.value = null
      sources.value = []
    } finally {
      if (current === code) loading.value = false
    }
  }

  // A rename does not touch `error`: the section is read and on screen, and the refusal of the write
  // is the client's toast. The refusal ends here: what is left of the reaction is not to change the
  // title, so the edit stays open with the typed text (a NEW title closes it) — the person is where
  // they would try again.
  const renaming = ref(false)

  async function rename(title: string) {
    const code = research.value?.code
    if (!code) return
    renaming.value = true
    try {
      research.value = await renameResearch(code, title)
    } catch {
      // See above.
    } finally {
      renaming.value = false
    }
  }

  // The description follows the rename's rules. The answer says whether it worked: the field's
  // owner closes the edit, and "saved" would otherwise be indistinguishable from "saved the same".
  const describing = ref(false)

  async function saveDescription(description: string): Promise<boolean> {
    const code = research.value?.code
    if (!code) return false
    describing.value = true
    try {
      research.value = await editResearchDescription(code, description)
      return true
    } catch {
      return false
    } finally {
      describing.value = false
    }
  }

  return {
    research, deleted, areas, notes, sources, loading, error, renaming, describing,
    search, searching, deepSearching, briefMatches, bodyMatches,
    filteredAreas, filteredNotes, filteredSources, matchCount,
    load, rename, saveDescription,
  }
})
