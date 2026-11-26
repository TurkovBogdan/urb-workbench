<script setup lang="ts">
// A group card's header as a drop target.
//
// Needed because a folded card has no rows, and a prompt would have nothing to be dropped into. Every
// card always has a header, so the header takes the drop: it TAKES but does not give (`pull: false`),
// and has no order inside (`sort: false`). The prompt goes to the end of the group's row — under the
// one named in `data-after`; the gesture's source reads the drop (`drag.ts`).
//
// On a drop the library puts the row INSIDE the header and later takes it back out itself. While the
// row is there it is hidden by style and the header is highlighted — that is the «release and it goes
// here» feedback.
import { ref } from 'vue'
import { useDraggable } from 'vue-draggable-plus'

const props = defineProps<{
  groupId: number
  /** The id of the group's last prompt; `null` — the group is empty. */
  after: number | null
}>()

const zone = ref<HTMLElement | null>(null)

// The library must be given an array for a receiver, to take the row out of its markup on a drop.
// Nobody needs it itself — it is emptied after every drop.
const sink = ref<number[]>([])

useDraggable(zone, sink, {
  group: { name: 'system-prompts', pull: false, put: true },
  sort: false,
  draggable: '.prompt-drag',
  onAdd: () => { sink.value = [] },
})
</script>

<template>
  <div
    ref="zone"
    class="prompt-group-drop"
    data-drop="end"
    :data-group="props.groupId"
    :data-after="props.after ?? ''"
  >
    <slot />
  </div>
</template>

<!-- Not `scoped`: the rules speak of ANOTHER component's row (`.prompt-drag` of the prompt rows), and
     the scope attribute would not match on it. The name `prompt-group-drop` is unique in the app. -->
<style>
.prompt-group-drop {
  position: relative;
}

/* A row that rode into the header for the gesture is not shown and takes no space — otherwise the
   header would grow under the pointer. Exactly so, NOT `display: none`: an element hidden that way has
   a zero rectangle, and SortableJS would get stuck in the first header the pointer passed over. */
.prompt-group-drop > .prompt-drag {
  position: absolute;
  inset: 0 0 auto 0;
  visibility: hidden;
  pointer-events: none;
}

.prompt-group-drop:has(> .prompt-drag) {
  background: var(--accent-soft);
  box-shadow: inset 0 0 0 1px var(--accent);
  border-radius: inherit;
}
</style>
