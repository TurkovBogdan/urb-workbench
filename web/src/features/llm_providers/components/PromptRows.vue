<script setup lang="ts">
// The row of prompts of one card and dragging between cards.
//
// A component of its own because sortable is set up ON A CONTAINER, and there are as many containers
// as cards: the composable lives in setup, and for a variable number of cards it cannot be called
// otherwise.
//
// The gesture runs on Pointer Events (`forceFallback`), not native HTML5 DnD: that one sends no events
// from a finger, gives no control over the preview and blocks scrolling during the gesture. A row is
// taken only by its HANDLE — otherwise the gesture would take the click and text selection away from
// the row.
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useDraggable } from 'vue-draggable-plus'

import PromptRow from './PromptRow.vue'
import { anchorAfterDrop } from '../drag'
import { useSystemPromptsStore, type PromptSection } from '../stores/system-prompts.store'
import type { SystemPrompt } from '../api'

/** The neighbours' reordering animation — the library's stock FLIP. */
const ANIMATION_MS = 150

const props = defineProps<{
  section: PromptSection
  reorderable: boolean
}>()

const emit = defineEmits<{
  edit: [prompt: SystemPrompt]
  remove: [prompt: SystemPrompt]
  /** A prompt moved: under which one it went and, if it changed cards, into which group. */
  move: [payload: { id: number; after: number | null; group?: number }]
}>()

const { t } = useI18n()
const store = useSystemPromptsStore()

const container = ref<HTMLElement | null>(null)

// The array the library itself moves. We draw not it but `section.prompts` from the store — that is
// the source of truth; this array is sortable's own bookkeeping.
const ids = ref<number[]>([])

watch(
  () => props.section.prompts,
  (prompts) => { ids.value = prompts.map((p) => p.id) },
  { immediate: true },
)

const sortable = useDraggable(container, ids, {
  // A shared name for all the cards — this is what moves a prompt into another group.
  group: { name: 'system-prompts', pull: true, put: true },
  handle: '.drag-handle',
  draggable: '.prompt-drag',
  animation: ANIMATION_MS,
  forceFallback: true,
  fallbackOnBody: true,
  // The capture threshold: a short movement on the handle stays a click, not the start of a drag.
  fallbackTolerance: 4,
  ghostClass: 'prompt-drag--ghost',
  chosenClass: 'prompt-drag--chosen',
  dragClass: 'prompt-drag--drag',
  fallbackClass: 'prompt-drag--preview',
  scroll: true,
  scrollSensitivity: 80,
  onStart: () => { store.dragging = true },
  onEnd: (event) => {
    store.dragging = false
    const id = Number((event.item as HTMLElement).dataset.id)
    if (!id) return
    const to = event.to as HTMLElement
    const sameContainer = to === event.from
    // Picked up and put back in the same place — not worth a request: «under the neighbour above»
    // for an untouched row would mean a reordering nobody asked for.
    if (sameContainer && event.oldIndex === event.newIndex) return
    const targetGroup = Number(to.dataset.group)
    // Dropped on its OWN card's header: it is already in this group, the gesture means nothing.
    if (to.dataset.drop === 'end' && targetGroup === props.section.group.id) return
    emit('move', {
      id,
      after: anchorAfterDrop(to, id, event.newIndex),
      ...(targetGroup !== props.section.group.id ? { group: targetGroup } : {}),
    })
  },
})

watch(
  () => props.reorderable,
  (on) => { if (on) sortable.resume(); else sortable.pause() },
  { immediate: true },
)

// ── The same move without a mouse ──────────────────────────────────────────────
// «Up» — go under the one standing two above (or first); «Down» — under the neighbour below.

function neighbourFor(id: number, direction: -1 | 1): number | null | undefined {
  const order = props.section.prompts.map((p) => p.id)
  const at = order.indexOf(id)
  const target = at + direction
  if (at === -1 || target < 0 || target >= order.length) return undefined
  return direction === -1 ? (target > 0 ? order[target - 1] : null) : order[target]
}

function step(id: number, direction: -1 | 1) {
  const after = neighbourFor(id, direction)
  if (after !== undefined) emit('move', { id, after })
}
</script>

<template>
  <div
    ref="container"
    class="prompt-rows"
    :class="{ 'prompt-rows--empty': !section.prompts.length }"
    :data-group="section.group.id"
  >
    <!-- The empty card's caption lies INSIDE the container: an empty container would collapse to
         zero, and there would be nothing to hit with a dragged prompt. Only `.prompt-drag` is
         draggable, so the caption takes no part in the gesture. -->
    <p v-if="!section.prompts.length" class="prompt-rows__hint">
      {{ t('llm_providers.prompts.group.empty') }}
    </p>

    <div
      v-for="prompt in section.prompts"
      :key="prompt.id"
      class="prompt-drag"
      :data-id="prompt.id"
    >
      <PromptRow
        :prompt="prompt"
        :reorderable="props.reorderable"
        :can-up="neighbourFor(prompt.id, -1) !== undefined"
        :can-down="neighbourFor(prompt.id, 1) !== undefined"
        @edit="emit('edit', $event)"
        @remove="emit('remove', $event)"
        @step="step(prompt.id, $event)"
      />
    </div>
  </div>
</template>

<style scoped>
.prompt-rows--empty {
  display: flex;
  align-items: center;
  min-height: 44px;
}

.prompt-rows__hint {
  margin: 0;
  padding: 0 12px;
  font-size: 12px;
  line-height: 16px;
  color: var(--text-faint);
}

.prompt-drag + .prompt-drag { border-top: 1px solid var(--border-soft); }

/* The place it was taken from and will land in: muted and tinted with the theme's accent token. */
:deep(.prompt-drag--ghost) {
  opacity: 0.4;
  background: var(--accent-soft);
}

:deep(.prompt-drag--ghost) .prompt-row { background: transparent; }

:deep(.prompt-drag--chosen) .prompt-row:hover { background: transparent; }
</style>

<!-- The preview under the pointer — not `scoped`: `fallbackOnBody` moves it into `<body>`, outside the
     component's root, and a scoped selector (`[data-v-…] .prompt-drag--preview`) does not find it — the
     preview stayed transparent, without a background and a shadow. The class name is unique in the
     app, nothing leaks. -->
<style>
/* «Taken in hand»: raised by a shadow and slightly shrunk. In motion only `transform` and `opacity`
   change — properties that do not recompute the layout on every frame. */
.prompt-drag--preview {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.28);
  opacity: 0.95;
  transform: scale(0.99);
  cursor: grabbing;
}
</style>
