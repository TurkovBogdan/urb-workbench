<script setup lang="ts">
// A handbook row as a drop target: let a page go on it and the page goes to the end of the
// handbook's top level.
//
// Needed because a handbook with no pages — or a folded one — renders no row of pages at all, so
// there would be nothing to drop into, though carrying a page into another handbook is exactly this
// gesture. Every handbook always has its row, so the row takes the drop. The same idea as the group
// header of the task list (`features/tasks/components/GroupDropZone.vue`).
//
// Its own sortable rather than part of the tree: the row ACCEPTS but never gives (`pull: false`)
// and has no order inside (`sort: false`). Where the page goes is decided by markup — `data-drop`,
// `data-parent` and `data-after`, the last top-level page — and resolved by the gesture's source
// (`drag.ts::anchorAfterDrop`), like any other drop.
import { ref } from 'vue'
import { useDraggable } from 'vue-draggable-plus'

const props = defineProps<{
  /** The handbook this row stands for. */
  handbook: string
  /** Code of the handbook's last top-level page; `null` — it has none. */
  after: string | null
  /** Whether the dragged page may land here — the tree's rules, asked before the drop is offered. */
  accepts: (parent: string, code: string) => boolean
}>()

const zone = ref<HTMLElement | null>(null)

// The library needs an array on a receiver to take the page out of its markup on drop; the array
// itself means nothing and is emptied after every drop.
const sink = ref<string[]>([])

useDraggable(zone, sink, {
  group: {
    name: 'handbook-pages',
    pull: false,
    put: (_to, _from, dragged) => {
      const code = (dragged as HTMLElement).dataset.code
      return !!code && props.accepts(props.handbook, code)
    },
  },
  sort: false,
  draggable: '.handbook-tree__item--page',
  onAdd: () => { sink.value = [] },
})
</script>

<template>
  <div
    ref="zone"
    class="handbook-drop"
    data-drop="end"
    :data-parent="props.handbook"
    :data-after="props.after ?? ''"
  >
    <slot />
  </div>
</template>

<!-- Not `scoped`: the rules target a tree item of another component, and `:has` cannot go through
     `:deep`. The name `handbook-drop` is unique in the app. -->
<style>
/* A page that slid into the row during the gesture is hidden and takes no space — otherwise the row
   grows under the cursor and the target runs away from the hand. Out of flow and invisible, NOT
   `display: none`: SortableJS measures it, and a zero rectangle sticks the page in the first row
   the cursor passed (the same trap as the task list's group header). */
.handbook-drop {
  position: relative;
  border-radius: 6px;
  transition: background-color 350ms cubic-bezier(0.15, 1, 0.3, 1);
}

.handbook-drop > .handbook-tree__item--page {
  position: absolute;
  inset: 0 0 auto 0;
  visibility: hidden;
  pointer-events: none;
}

/* "Let go and it goes into this handbook": the row lights up in the handbook's own color (its tree
   item carries the vars), the app accent for a handbook without one. */
.handbook-drop:has(> .handbook-tree__item--page) {
  background: var(--gc-fill, var(--accent-soft));
  box-shadow: inset 0 0 0 1px var(--gc-ink, var(--accent));
}
</style>
