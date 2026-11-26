<script setup lang="ts">
// A system prompt's row: the handle, the title, the code, the description, the menu.
//
// On the left the handle it is dragged by, on the right «⋯» that opens the menu. The handle ONLY
// drags: a click on it is swallowed so as not to open the edit dialog — a click on the row or a menu
// item opens it.
//
// One line of 36px: prompts are looked for by eye from top to bottom by title, and rows of different
// heights would have to be examined. The code and the description are quieter than the title; the
// prompt's text is not shown in the row at all.
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconArrowDown, IconArrowUp, IconDotsVertical, IconPencil, IconTrash } from '@tabler/icons-vue'

import DragHandle from '@/components/DragHandle.vue'

import type { SystemPrompt } from '../api'

const props = defineProps<{
  prompt: SystemPrompt
  /** The order can be changed now: show the handle and the reorder items. */
  reorderable: boolean
  canUp: boolean
  canDown: boolean
}>()

const emit = defineEmits<{
  edit: [prompt: SystemPrompt]
  remove: [prompt: SystemPrompt]
  /** A step along the row without a mouse — the alternative to the gesture (WCAG 2.2 SC 2.5.7, 2.1.1). */
  step: [direction: -1 | 1]
}>()

const { t } = useI18n()

// «⋯» stays visible while the menu is open — otherwise the button would vanish from under the pointer.
const menuOpen = ref(false)
</script>

<template>
  <div
    class="prompt-row drag-row"
    role="button"
    tabindex="0"
    @click="emit('edit', props.prompt)"
    @keydown.enter="emit('edit', props.prompt)"
  >
    <DragHandle
      v-if="props.reorderable"
      :label="t('llm_providers.prompts.row.drag')"
      @click.stop
    />
    <span v-else class="prompt-row__handle-gap" />

    <span class="prompt-row__title" :title="props.prompt.title">{{ props.prompt.title }}</span>
    <span class="prompt-row__code" :title="props.prompt.code">{{ props.prompt.code }}</span>
    <span class="prompt-row__description" :title="props.prompt.description">
      {{ props.prompt.description }}
    </span>

    <span
      class="prompt-row__menu"
      :class="{ 'prompt-row__menu--open': menuOpen }"
      @click.stop
      @keydown.enter.stop
    >
      <VMenu v-model="menuOpen" location="bottom end" :offset="4">
        <template #activator="{ props: menu }">
          <VBtn
            v-bind="menu"
            icon
            variant="text"
            :aria-label="t('llm_providers.prompts.row.actions')"
            :title="t('llm_providers.prompts.row.actions')"
          >
            <IconDotsVertical :size="16" :stroke-width="1.6" />
          </VBtn>
        </template>

        <VList density="compact">
          <template v-if="props.reorderable">
            <VListItem :prepend-icon="IconArrowUp" :disabled="!props.canUp" @click="emit('step', -1)">
              <VListItemTitle>{{ t('llm_providers.prompts.row.move_up') }}</VListItemTitle>
            </VListItem>
            <VListItem :prepend-icon="IconArrowDown" :disabled="!props.canDown" @click="emit('step', 1)">
              <VListItemTitle>{{ t('llm_providers.prompts.row.move_down') }}</VListItemTitle>
            </VListItem>
            <VDivider class="my-1" />
          </template>
          <VListItem :prepend-icon="IconPencil" @click="emit('edit', props.prompt)">
            <VListItemTitle>{{ t('llm_providers.prompts.row.edit') }}</VListItemTitle>
          </VListItem>
          <VListItem :prepend-icon="IconTrash" class="prompt-menu-danger" @click="emit('remove', props.prompt)">
            <VListItemTitle>{{ t('llm_providers.prompts.row.delete') }}</VListItemTitle>
          </VListItem>
        </VList>
      </VMenu>
    </span>
  </div>
</template>

<style scoped>
.prompt-row {
  /* The handle, «⋯» and four gaps between the row's five parts. */
  --prompt-row-fixed: calc(20px + 28px + 4 * 10px);
  display: flex;
  align-items: center;
  gap: 10px;
  height: 36px;
  padding: 0 8px 0 6px;
  cursor: pointer;
}

.prompt-row:hover,
.prompt-row:focus-visible { background: var(--surface-hi); outline: none; }

.prompt-row__handle-gap {
  width: 20px;
  flex: none;
}

/* Only the description gives up space — it is a caption. The title and the code do not shrink but
   stop each at its own ceiling, and together with the handle and «⋯» the ceilings give exactly the
   row's width: a code of up to 64 characters no longer pushes «⋯» past the card's edge. Shrinking by
   weights does not work — even a pixel taken from a short code cut it to two letters. */
.prompt-row__title {
  flex: 0 0 auto;
  max-width: 40%;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 13px;
  color: var(--text);
}

.prompt-row__code {
  flex: 0 0 auto;
  max-width: calc(60% - var(--prompt-row-fixed));
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text-muted);
}

.prompt-row__description {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 12px;
  color: var(--text-faint);
}

.prompt-row__menu {
  display: inline-flex;
  flex: none;
  width: 28px;
  opacity: 0;
  transition: opacity 0.12s ease;
}

.prompt-row:hover .prompt-row__menu,
.prompt-row:focus-within .prompt-row__menu,
.prompt-row__menu--open { opacity: 1; }

.prompt-row__menu :deep(.v-btn) {
  width: 28px;
  min-width: 28px;
  height: 28px;
}

.prompt-menu-danger :deep(.v-list-item-title),
.prompt-menu-danger :deep(.v-list-item__prepend) { color: var(--error); }
</style>
