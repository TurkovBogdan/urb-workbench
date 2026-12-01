import { ref } from 'vue'
import { defineStore } from 'pinia'

import { listGroups, type GroupRow } from '../api'

/**
 * The catalogue of live groups: code, title and look — all a place needs to PICK a group.
 *
 * Apart from `groups.store`, because the roles differ: that one holds the groups page (order,
 * search, counters, the trash) and lives its life, while the catalogue outlives pages and serves
 * every place a group is picked in — the registry's filter, the group dialog, the deletion dialog.
 *
 * The set arrives from two sides: `adopt` — the groups page has just loaded them (no second
 * request), `ensure` — a place needs them and nobody loaded them. `loaded` tells "not asked yet"
 * from "asked, and there are none": otherwise an empty catalogue would be asked again on every
 * dialog opened.
 */
export const useGroupCatalogStore = defineStore('research-group-catalog', () => {
  const items = ref<GroupRow[]>([])
  const loading = ref(false)
  const loaded = ref(false)

  // One request for everyone: two dialogs opened in a row wait for a shared one.
  let inflight: Promise<void> | null = null

  function adopt(groups: GroupRow[]): void {
    items.value = groups.filter((group) => !group.deleted_at)
    loaded.value = true
  }

  async function ensure(): Promise<void> {
    if (loaded.value) return
    if (inflight) return inflight
    loading.value = true
    inflight = (async () => {
      try {
        // A quiet refusal: the catalogue loads in the background under someone else's field, and a
        // toast about it would not be tied to what the person is doing. An empty list is more
        // honest than a made-up one.
        adopt(await listGroups({}, { report: false }))
      } catch {
        items.value = []
      } finally {
        loading.value = false
        inflight = null
      }
    })()
    return inflight
  }

  /** The set is stale (a group was created, renamed or deleted elsewhere): the next `ensure` reads it. */
  function invalidate(): void {
    loaded.value = false
  }

  return { items, loading, loaded, adopt, ensure, invalidate }
})
