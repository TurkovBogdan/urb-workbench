import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { persisted, strCodec } from '@/shared/utils/persisted'

import {
  listGroups,
  listResearches,
  resolveGroupSortBy,
  resolveSortDir,
  restoreEntity,
  searchGroups,
  UNGROUPED_CODE,
  type GroupListRow,
  type GroupSortBy,
  type SortDir,
} from '../api'
import { useGroupCatalogStore } from './group-catalog.store'

// The groups page. The list is short and has no pages, and the order is the backend's (the sort is
// its white list of keys), so the store sorts nothing itself: it remembers the choice and asks again.
//
// The pseudo-group "No group" is not a row of the database: its counter is the total of the
// researches list narrowed to the ungrouped, so it comes from a second request beside the list.
//
// The search narrows the set of cards rather than replacing it: the groups stay in `items` whole,
// and the matched codes come apart and work as a mask (`visibleItems`). Clearing the query reloads
// nothing, and a card's counter stays the group's counter, not the number of matches.
//
// Showing deleted groups is a new request, not a mask: without the flag the backend does not send
// them at all.
export const useGroupsStore = defineStore('research-groups', () => {
  const catalog = useGroupCatalogStore()

  const items = ref<GroupListRow[]>([])
  const ungroupedCount = ref(0)
  // `loading` covers the first read only — the skeleton; `fetching` — any read in flight.
  const loading = ref(true)
  const fetching = ref(false)
  const error = ref<unknown>(null)
  const includeDeleted = ref(false)

  // The order outlives a reload of the tab. The default mirrors the backend's: the group worked in
  // most recently on top.
  const storedSortBy = persisted('ui.research.groups.sort.by', 'research_updated_at', strCodec)
  const storedSortDir = persisted('ui.research.groups.sort.dir', 'desc', strCodec)
  const sortBy = computed<GroupSortBy>({
    get: () => resolveGroupSortBy(storedSortBy.value),
    set: (value) => { storedSortBy.value = value },
  })
  const sortDir = computed<SortDir>({
    get: () => resolveSortDir(storedSortDir.value),
    set: (value) => { storedSortDir.value = value },
  })

  const query = ref('')
  // The depth of the search: on — the haystack holds the whole text of the group's researches too,
  // off — only the groups' own text.
  const inResearches = ref(true)
  const searching = ref(false)
  // null — no search, everything shows; otherwise a mask: the matched groups and the "No group" flag.
  const matches = ref<{ codes: Set<string>; ungrouped: boolean } | null>(null)

  const visibleItems = computed(() => {
    const mask = matches.value
    return mask === null ? items.value : items.value.filter((group) => mask.codes.has(group.code))
  })

  const ungroupedVisible = computed(() => matches.value?.ungrouped ?? true)

  const isEmpty = computed(() => !visibleItems.value.length && !ungroupedVisible.value)

  let latest = 0

  async function load() {
    const ticket = ++latest
    fetching.value = true
    error.value = null
    try {
      // A failed read is shown by the page (`SectionError`); a toast over it would say it twice.
      const [groups, ungrouped] = await Promise.all([
        listGroups(
          { sort_by: sortBy.value, sort_dir: sortDir.value, include_deleted: includeDeleted.value || undefined },
          { report: false },
        ),
        listResearches({ group_code: UNGROUPED_CODE, page_size: 1 }, { report: false }),
      ])
      if (ticket !== latest) return
      items.value = groups
      ungroupedCount.value = ungrouped.total
      // The groups are here already — the catalogue takes them without a second request and feeds
      // the dialogs and filters after this page is left.
      catalog.adopt(groups)
    } catch (e) {
      if (ticket !== latest) return
      error.value = e
    } finally {
      if (ticket === latest) {
        loading.value = false
        fetching.value = false
      }
    }
  }

  // An empty query lifts the mask without asking the backend: "nothing typed" is no search, not a
  // search with an empty result.
  async function search(text: string) {
    query.value = text
    if (!text.trim()) {
      matches.value = null
      searching.value = false
      return
    }
    searching.value = true
    try {
      const found = await searchGroups(text, { in_researches: inResearches.value })
      // The answer may come after the query was changed: only the fresh one applies.
      if (query.value !== text) return
      matches.value = { codes: new Set(found.codes), ungrouped: found.ungrouped }
    } catch {
      // The client's toast has said it. The mask goes: showing everything is more honest than the
      // previous query's result, which would look like the answer to this one.
      if (query.value === text) matches.value = null
    } finally {
      if (query.value === text) searching.value = false
    }
  }

  // The depth changes the haystack, not the query: asking again makes sense only with a query.
  function searchDeeper(enabled: boolean) {
    inResearches.value = enabled
    if (query.value.trim()) return search(query.value)
  }

  // The order is the backend's, so a new key is a new request. The search mask stays: it is about
  // WHAT shows, not in which order.
  function sort(by: GroupSortBy, dir: SortDir) {
    sortBy.value = by
    sortDir.value = dir
    return load()
  }

  function showDeleted(enabled: boolean) {
    includeDeleted.value = enabled
    return load()
  }

  // Restoring has no dialog of its own: it is reversible, and a confirmation would ask about
  // nothing. A refusal is the client's toast; the list is read anyway — a drift from the database
  // is the usual reason for one.
  async function restore(code: string) {
    try {
      await restoreEntity('group', code)
    } catch {
      // The toast has said it.
    }
    await load()
  }

  return {
    items,
    ungroupedCount,
    loading,
    fetching,
    error,
    includeDeleted,
    sortBy,
    sortDir,
    sort,
    query,
    inResearches,
    searchDeeper,
    searching,
    visibleItems,
    ungroupedVisible,
    isEmpty,
    load,
    search,
    showDeleted,
    restore,
  }
})
