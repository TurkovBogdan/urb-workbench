import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { DEFAULT_PAGE_SIZE } from '@/constants/pagination'
import { persisted, strCodec, type Codec } from '@/shared/utils/persisted'

import {
  listResearches,
  resolveResearchSortBy,
  resolveSortDir,
  type ResearchListRow,
  type ResearchSortBy,
  type SortDir,
} from '../api'

/** The layers of the search on top of the base — what the buttons in the query field switch. */
export interface SearchScopes {
  inBody: boolean
  inAreasAndNotes: boolean
  inSources: boolean
}

// How the list is drawn: a table, or tiles laid out by group. The table is the default: a research
// has five counters, and columns are the one layout that compares them between rows.
export const LIST_VIEWS = ['table', 'grouped'] as const

export type ListView = (typeof LIST_VIEWS)[number]

// An unknown value (an edited localStorage, an older build) must not leave the list without a layout.
const listViewCodec: Codec<ListView> = {
  parse: (raw) => (LIST_VIEWS.includes(raw as ListView) ? (raw as ListView) : LIST_VIEWS[0]),
  serialize: (view) => view,
}

// The list of researches — the registry's and a group page's. The layout and the order are the
// person's choice of this browser and outlive a reload (`persisted`); filters and the trash are a
// visit's and do not.
//
// The group comes from two sides, and the roles differ:
//   groupCode   — the page's context, from the address (`/research/researches/RESEARCH_GROUP@…`).
//                 Not cleared with the filters and not a filter: the group's page is the group.
//   groupFilter — the person's pick in the registry's filter panel. An ordinary filter.
// They never meet (they belong to different pages), and the context outweighs the pick.
export const useResearchesStore = defineStore('research-researches', () => {
  const query = ref('')
  // The layers of the haystack on top of the base (title and description, always searched). All
  // are off: a search answers "what was it called" by default, the most frequent question. Each
  // layer adds material that is not on screen — it is switched on deliberately, in the field itself.
  const inBody = ref(false)
  const inAreasAndNotes = ref(false)
  const inSources = ref(false)
  const groupCode = ref<string | null>(null)
  const groupFilter = ref<string | null>(null)
  // The trash is the registry's: a group's page lists the group's live researches.
  const includeDeleted = ref(false)

  const view = persisted<ListView>('ui.research.view', LIST_VIEWS[0], listViewCodec)

  // The registry's default is "recently updated first", not "when created": opening it, one returns
  // to what was being worked on.
  const storedSortBy = persisted('ui.research.sort.by', 'updated_at', strCodec)
  const storedSortDir = persisted('ui.research.sort.dir', 'desc', strCodec)
  const sortBy = computed<ResearchSortBy>({
    get: () => resolveResearchSortBy(storedSortBy.value),
    set: (value) => { storedSortBy.value = value },
  })
  const sortDir = computed<SortDir>({
    get: () => resolveSortDir(storedSortDir.value),
    set: (value) => { storedSortDir.value = value },
  })

  const page = ref(1)
  const pageSize = ref(DEFAULT_PAGE_SIZE)

  const items = ref<ResearchListRow[]>([])
  const total = ref(0)
  const loading = ref(false)
  // The refusal itself, not its text: `SectionError` tells "no such thing" from a failure by the
  // response status and takes the wording from `errorText`.
  const error = ref<unknown>(null)

  const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))

  // The latest request wins: a search typed while a live reload is in flight must not be
  // overwritten by the older answer.
  let latest = 0

  async function load() {
    const ticket = ++latest
    // A group's page has one layer below its list — the texts inside the researches, the body with
    // the areas and notes — and no sources: the registry's own layers do not come down to it.
    const inGroup = groupCode.value !== null
    loading.value = true
    error.value = null
    try {
      const res = await listResearches(
        {
          query: query.value || undefined,
          in_body: inBody.value,
          in_areas_and_notes: inGroup ? inBody.value : inAreasAndNotes.value,
          in_sources: inGroup ? false : inSources.value,
          group_code: groupCode.value ?? groupFilter.value ?? undefined,
          include_deleted: !inGroup && includeDeleted.value ? true : undefined,
          sort_by: sortBy.value,
          sort_dir: sortDir.value,
          page: page.value,
          page_size: pageSize.value,
        },
        // A failed read is shown by the page (`SectionError`); a toast over it would say it twice.
        { report: false },
      )
      if (ticket !== latest) return
      items.value = res.items
      total.value = res.total
    } catch (e) {
      if (ticket !== latest) return
      error.value = e
    } finally {
      if (ticket === latest) loading.value = false
    }
  }

  function resetPage() {
    page.value = 1
  }

  // The layers change the haystack, not the query: with an empty query the list is not narrowed,
  // and there is nothing to ask again. The page resets — a different set of rows.
  function searchScopes(next: Partial<SearchScopes>) {
    if (next.inBody !== undefined) inBody.value = next.inBody
    if (next.inAreasAndNotes !== undefined) inAreasAndNotes.value = next.inAreasAndNotes
    if (next.inSources !== undefined) inSources.value = next.inSources
    if (!query.value.trim()) return
    resetPage()
    return load()
  }

  // The trash costs a new request: the ordinary answer has no deleted researches.
  function showDeleted(enabled: boolean) {
    includeDeleted.value = enabled
    resetPage()
    return load()
  }

  function clearFilters() {
    query.value = ''
    groupFilter.value = null
    includeDeleted.value = false
    resetPage()
  }

  return {
    query, inBody, inAreasAndNotes, inSources, groupCode, groupFilter, includeDeleted,
    view, sortBy, sortDir, page, pageSize,
    items, total, loading, error, pageCount,
    load, resetPage, searchScopes, showDeleted, clearFilters,
  }
})
