<script setup lang="ts">
// A system prompt group's card: a header with the sign, the name and the menu, under it the row of
// prompts.
//
// The anatomy is that of a group card: `VCardItem` with the sign in `#prepend`, the name as the title
// and the description as the subtitle; right after the name a counter button that folds the card;
// «⋯» on the right. The header is also a drop target: a folded card has no row, and a prompt dropped
// on the header goes to the end of the group.
//
// Groups are reordered by the menu items «up/down», without a gesture.
import { useI18n } from 'vue-i18n'
import {
  IconArrowDown,
  IconArrowUp,
  IconDotsVertical,
  IconMessage2,
  IconPencil,
  IconPlus,
  IconTrash,
} from '@tabler/icons-vue'

import CounterButton from '@/components/CounterButton.vue'
import IconSwatch from '@/components/IconSwatch.vue'

import PromptGroupDropZone from './PromptGroupDropZone.vue'
import PromptRows from './PromptRows.vue'
import { useSystemPromptsStore, type PromptSection } from '../stores/system-prompts.store'
import type { PromptGroup, SystemPrompt } from '../api'

const props = defineProps<{
  section: PromptSection
  reorderable: boolean
  canUp: boolean
  canDown: boolean
}>()

const emit = defineEmits<{
  editGroup: [group: PromptGroup]
  removeGroup: [group: PromptGroup]
  shiftGroup: [direction: -1 | 1]
  addPrompt: [group: PromptGroup]
  editPrompt: [prompt: SystemPrompt]
  removePrompt: [prompt: SystemPrompt]
}>()

const { t } = useI18n()
const store = useSystemPromptsStore()

function move(payload: { id: number; after: number | null; group?: number }) {
  void store.reorder(payload.id, payload.after, payload.group)
}
</script>

<template>
  <VCard variant="outlined" rounded="lg" class="prompt-group">
    <PromptGroupDropZone :group-id="section.group.id" :after="store.lastOf(section.group.id)">
      <VCardItem class="prompt-group__head">
        <template #prepend>
          <IconSwatch :icon="section.group.icon" :color="section.group.color" :width="28" />
        </template>

        <VCardTitle class="prompt-group__title">
          <span class="prompt-group__name">{{ section.group.title }}</span>
          <CounterButton
            class="prompt-group__fold"
            :icon="IconMessage2"
            :count="section.prompts.length"
            :folded="store.isFolded(section.group.id)"
            :label="t(store.isFolded(section.group.id) ? 'llm_providers.prompts.group.expand' : 'llm_providers.prompts.group.collapse')"
            @toggle="store.toggleFolded(section.group.id)"
          />
        </VCardTitle>
        <VCardSubtitle v-if="section.group.description">{{ section.group.description }}</VCardSubtitle>

        <template #append>
          <VBtn
            variant="text"
            size="small"
            class="prompt-group__add"
            @click="emit('addPrompt', section.group)"
          >
            <template #prepend><IconPlus :size="16" /></template>
            {{ t('llm_providers.prompts.group.add_prompt') }}
          </VBtn>
          <VMenu location="bottom end">
            <template #activator="{ props: menu }">
              <VBtn
                v-bind="menu"
                variant="text"
                size="x-small"
                icon
                class="prompt-group__more"
                :aria-label="t('llm_providers.prompts.group.actions')"
              >
                <IconDotsVertical :size="16" :stroke-width="1.7" />
              </VBtn>
            </template>

            <VList density="compact">
              <VListItem :prepend-icon="IconPencil" @click="emit('editGroup', section.group)">
                <VListItemTitle>{{ t('llm_providers.prompts.group.edit') }}</VListItemTitle>
              </VListItem>
              <VListItem :prepend-icon="IconArrowUp" :disabled="!props.canUp" @click="emit('shiftGroup', -1)">
                <VListItemTitle>{{ t('llm_providers.prompts.group.move_up') }}</VListItemTitle>
              </VListItem>
              <VListItem :prepend-icon="IconArrowDown" :disabled="!props.canDown" @click="emit('shiftGroup', 1)">
                <VListItemTitle>{{ t('llm_providers.prompts.group.move_down') }}</VListItemTitle>
              </VListItem>
              <VDivider class="my-1" />
              <VListItem :prepend-icon="IconTrash" class="prompt-menu-danger" @click="emit('removeGroup', section.group)">
                <VListItemTitle>{{ t('llm_providers.prompts.group.delete') }}</VListItemTitle>
              </VListItem>
            </VList>
          </VMenu>
        </template>
      </VCardItem>
    </PromptGroupDropZone>

    <template v-if="!store.isFolded(section.group.id)">
      <VDivider />
      <PromptRows
        :section="section"
        :reorderable="props.reorderable"
        @edit="emit('editPrompt', $event)"
        @remove="emit('removePrompt', $event)"
        @move="move"
      />
    </template>
  </VCard>
</template>

<style scoped>
.prompt-group__head {
  padding: 10px 12px;
}

.prompt-group__title {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 18px;
  color: var(--text);
}

.prompt-group__name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.prompt-group__fold { margin-inline-start: -4px; }

.prompt-group:hover .prompt-group__head { --counter-button-color: var(--text-muted); }

.prompt-group__head :deep(.v-card-item__append) {
  display: flex;
  align-items: center;
  gap: 4px;
}

.prompt-group__head :deep(.v-card-subtitle) {
  padding: 0;
  margin-top: 2px;
  font-size: 12px;
  line-height: 16px;
  color: var(--text-muted);
  opacity: 1;
}

.prompt-group__add {
  color: var(--text-muted);
}

.prompt-group__more {
  color: var(--text-faint);
  opacity: 0.7;
  transition: opacity 120ms ease, color 120ms ease;
}

.prompt-group:hover .prompt-group__more {
  opacity: 1;
  color: var(--text-muted);
}

.prompt-menu-danger :deep(.v-list-item-title),
.prompt-menu-danger :deep(.v-list-item__prepend) { color: var(--error); }
</style>
