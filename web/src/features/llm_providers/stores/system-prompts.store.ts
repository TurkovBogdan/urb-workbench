import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'

import {
  deletePromptGroup,
  deleteSystemPrompt,
  listPromptGroups,
  listSystemPrompts,
  movePromptGroup,
  reorderSystemPrompt,
  type PromptGroup,
  type SystemPrompt,
} from '../api'
import { byDisplayOrder } from '../prompts'

// The system prompts screen: groups as cards, prompts as rows inside them.
//
// Everything loads at once — groups and prompts number in tens — and the search and the group filter
// work on what is already received: the answer to every keystroke is instant and needs no request.
//
// REORDERING. The store changes at once, the request goes after, the list is reread when the queue is
// empty and nobody is dragging a row. At once — because the library rolls the move back in the DOM
// before `onEnd`, and without this the row would stand at its old place for half a second. By a
// queue — because two quick drops would otherwise go in parallel, and the backend could apply them in
// reverse order. The reread at the end is a reconciliation: if the backend agrees, nothing changes on
// screen; if it refused (a stale list), the backend wins. The client's toast already told of the
// refusal.

/** The row renumbering step — the same as the backend's (`constants.py::SORT_STEP`). */
const SORT_STEP = 5

export interface PromptSection {
  group: PromptGroup
  prompts: SystemPrompt[]
}

function matches(prompt: SystemPrompt, query: string): boolean {
  return [prompt.code, prompt.title, prompt.description, prompt.text]
    .some((value) => value.toLowerCase().includes(query))
}

export const useSystemPromptsStore = defineStore('llm_providers-system-prompts', () => {
  const groups = ref<PromptGroup[]>([])
  const prompts = ref<SystemPrompt[]>([])
  const loading = ref(false)
  const loaded = ref(false)
  const error = ref<unknown>(null)

  const query = ref('')
  const groupFilter = ref<number | null>(null)

  /** A gesture is on: while a row is held, a reread does not swap the list under the hand. */
  const dragging = ref(false)

  /** Folded cards; the default is unfolded. Kept until leaving the screen and back. */
  const folded = ref<Set<number>>(new Set())

  const normalizedQuery = computed(() => query.value.trim().toLowerCase())
  const hasActiveFilters = computed(() => !!normalizedQuery.value || groupFilter.value !== null)

  /**
   * The order changes only without a search. What is found is a selection, not a layout: not all of a
   * group's neighbours are on screen, and «put under the visible neighbour» would mean other than what
   * the person sees. The group filter does not break the order — the group is shown whole.
   */
  const reorderable = computed(() => !normalizedQuery.value)

  const sections = computed<PromptSection[]>(() => {
    const q = normalizedQuery.value
    return [...groups.value]
      .sort(byDisplayOrder)
      .filter((group) => groupFilter.value === null || group.id === groupFilter.value)
      .map((group) => ({
        group,
        prompts: prompts.value
          .filter((prompt) => prompt.group_id === group.id && (!q || matches(prompt, q)))
          .sort(byDisplayOrder),
      }))
      // Under a search an empty card is noise: it found nothing and gives no target for a gesture.
      .filter((section) => !q || section.prompts.length > 0)
  })

  const nothingFound = computed(
    () => loaded.value && hasActiveFilters.value && sections.value.length === 0,
  )

  async function load() {
    loading.value = true
    error.value = null
    try {
      const [nextGroups, nextPrompts] = await Promise.all([listPromptGroups(), listSystemPrompts()])
      groups.value = nextGroups
      prompts.value = nextPrompts
      loaded.value = true
      if (groupFilter.value !== null && !nextGroups.some((g) => g.id === groupFilter.value)) {
        groupFilter.value = null
      }
    } catch (e) {
      // A failed reread of a list already shown keeps it on screen: the client's toast told of the
      // refusal, and an error in the list's place would take it away for no reason, if only for the
      // time of a backend restart.
      if (!loaded.value) error.value = e
    } finally {
      loading.value = false
    }
  }

  function clearFilters() {
    query.value = ''
    groupFilter.value = null
  }

  function isFolded(groupId: number): boolean {
    return folded.value.has(groupId)
  }

  function toggleFolded(groupId: number) {
    const next = new Set(folded.value)
    if (next.has(groupId)) next.delete(groupId)
    else next.add(groupId)
    folded.value = next
  }

  /** The group's last prompt — where one dropped on the card's header goes. */
  function lastOf(groupId: number): number | null {
    const row = prompts.value.filter((p) => p.group_id === groupId).sort(byDisplayOrder)
    return row.length ? row[row.length - 1].id : null
  }

  // ── Reordering prompts ───────────────────────────────────────────────────────

  /** The same row rule as the backend's: insert under the neighbour, renumber the row top-down. */
  function applyMove(id: number, afterId: number | null, groupId: number | undefined) {
    const moved = prompts.value.find((p) => p.id === id)
    if (!moved) return
    const target = groupId ?? moved.group_id
    const row = prompts.value
      .filter((p) => p.id !== id && p.group_id === target)
      .sort(byDisplayOrder)
    const at = afterId === null ? 0 : row.findIndex((p) => p.id === afterId) + 1
    // A neighbour not from this row — the list is stale: the place is not invented, the backend answers.
    if (afterId !== null && at === 0) return
    row.splice(at, 0, { ...moved, group_id: target })
    const top = (row.length - 1) * SORT_STEP
    const renumbered = new Map(row.map((p, index) => [p.id, { ...p, sort: top - index * SORT_STEP }]))
    prompts.value = prompts.value.map((p) => renumbered.get(p.id) ?? p)
  }

  let moveChain: Promise<void> = Promise.resolve()
  let movesInFlight = 0
  let reloadAfterDrag = false

  // The queue may have emptied while the person drags the next row: a reread would swap the list
  // under the gesture's hand. It waits for the gesture's end, and if the drop queued a new request,
  // it rereads the end of the queue instead.
  async function reloadUnlessDragging() {
    if (dragging.value) {
      reloadAfterDrag = true
      return
    }
    await load()
  }

  watch(dragging, (now) => {
    if (now || !reloadAfterDrag) return
    reloadAfterDrag = false
    if (movesInFlight === 0) void load()
  })

  function reorder(id: number, afterId: number | null, groupId?: number): Promise<void> {
    applyMove(id, afterId, groupId)
    movesInFlight += 1
    moveChain = moveChain
      .then(() => reorderSystemPrompt(id, {
        after_id: afterId,
        ...(groupId !== undefined ? { group_id: groupId } : {}),
      }))
      .then(() => undefined, () => undefined)
      .then(async () => {
        movesInFlight -= 1
        if (movesInFlight === 0) await reloadUnlessDragging()
      })
    return moveChain
  }

  // ── Other actions ────────────────────────────────────────────────────────────

  async function moveGroup(id: number, direction: -1 | 1) {
    try {
      await movePromptGroup(id, direction)
    } catch {
      // the client's toast told of the refusal; the answer to it is a fresh list
    }
    await load()
  }

  /** Deletion with the refusal in place: the confirmation dialog shows the reason itself. */
  async function removeGroup(id: number) {
    await deletePromptGroup(id, { report: false })
    await load()
  }

  async function removePrompt(id: number) {
    await deleteSystemPrompt(id, { report: false })
    await load()
  }

  return {
    groups,
    prompts,
    loading,
    loaded,
    error,
    query,
    groupFilter,
    dragging,
    hasActiveFilters,
    reorderable,
    sections,
    nothingFound,
    load,
    clearFilters,
    isFolded,
    toggleFolded,
    lastOf,
    reorder,
    moveGroup,
    removeGroup,
    removePrompt,
  }
})
