<script setup lang="ts">
// System prompts: the search with the group filter on top, under it the group cards, in a card the
// prompt rows. The filter panel is the shared one above every list, a group is a card of its own with
// the rows inside, dragging by the handle.
//
// The edit and confirmation dialogs are one per page and live here, not in the cards: there are many
// cards, and keeping a copy of the dialog in each is pointless.
import { computed, onActivated, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconFolderPlus, IconRefresh } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import FilterPanel, { type AppliedFilter } from '@/components/FilterPanel.vue'
import SearchField from '@/components/SearchField.vue'
import SectionError from '@/components/SectionError.vue'
import { errorText } from '@/api/errorText'

import PromptGroupCard from '../components/PromptGroupCard.vue'
import PromptGroupDialog from '../components/PromptGroupDialog.vue'
import SystemPromptDialog from '../components/SystemPromptDialog.vue'
import { byDisplayOrder } from '../prompts'
import { useSystemPromptsStore } from '../stores/system-prompts.store'
import type { PromptGroup, SystemPrompt } from '../api'

defineOptions({ inheritAttrs: false })

const { t } = useI18n()
const store = useSystemPromptsStore()

// Routed screens live under the shared <KeepAlive>: onActivated fires on the first show too, so the
// load is only here — onMounted would make a second one.
onActivated(() => { void store.load() })

const groupItems = computed(() =>
  [...store.groups].sort(byDisplayOrder).map((g) => ({ title: g.title, value: g.id })),
)

const applied = computed<AppliedFilter[]>(() => {
  const chips: AppliedFilter[] = []
  const query = store.query.trim()
  if (query) chips.push({ key: 'query', label: query })
  const group = store.groups.find((g) => g.id === store.groupFilter)
  if (group) chips.push({ key: 'group', label: group.title })
  return chips
})

function removeFilter(key: string) {
  if (key === 'query') store.query = ''
  if (key === 'group') store.groupFilter = null
}

// ── Groups ──────────────────────────────────────────────────────────────────────

const groupFormOpen = ref(false)
const editingGroup = ref<PromptGroup | null>(null)

function createGroup() {
  editingGroup.value = null
  groupFormOpen.value = true
}

function editGroup(group: PromptGroup) {
  editingGroup.value = group
  groupFormOpen.value = true
}

/** A card's step counts by the FULL row of groups: under a group filter there are no neighbours on
 * screen. */
function canShift(group: PromptGroup, direction: -1 | 1): boolean {
  const order = [...store.groups].sort(byDisplayOrder)
  const at = order.findIndex((g) => g.id === group.id) + direction
  return at >= 0 && at < order.length
}

// ── Prompts ─────────────────────────────────────────────────────────────────────

const promptFormOpen = ref(false)
const editingPrompt = ref<SystemPrompt | null>(null)
const promptGroupId = ref<number | null>(null)

function addPrompt(group: PromptGroup) {
  editingPrompt.value = null
  promptGroupId.value = group.id
  promptFormOpen.value = true
}

function editPrompt(prompt: SystemPrompt) {
  editingPrompt.value = prompt
  promptGroupId.value = prompt.group_id
  promptFormOpen.value = true
}

// ── Deletion — one confirmation dialog for both subjects ────────────────────────
// A refusal (a non-empty group) stays in the dialog: the person sees the reason where they pressed
// «Delete».

type Removal = { kind: 'group'; group: PromptGroup } | { kind: 'prompt'; prompt: SystemPrompt }

const removal = ref<Removal | null>(null)
const removeOpen = ref(false)
const removeBusy = ref(false)
const removeError = ref<string | null>(null)

const removeTitle = computed(() =>
  removal.value?.kind === 'group'
    ? t('llm_providers.prompts.delete.group_title')
    : t('llm_providers.prompts.delete.prompt_title'),
)

// Chats take a prompt by its code, and the deletion leaves their next turn without the prompt — refused:
// the dialog says how many it touches while there is still time to change one's mind.
const removeText = computed(() => {
  const target = removal.value
  if (!target) return ''
  if (target.kind === 'group') return t('llm_providers.prompts.delete.group_text', { name: target.group.title })
  const { title: name, code, chat_count: chats } = target.prompt
  const text = t('llm_providers.prompts.delete.prompt_text', { name, code })
  return chats > 0 ? `${text} ${t('llm_providers.prompts.delete.prompt_chats', chats)}` : text
})

function askRemove(target: Removal) {
  removal.value = target
  removeError.value = null
  removeOpen.value = true
}

async function confirmRemove() {
  const target = removal.value
  if (!target) return
  removeBusy.value = true
  removeError.value = null
  try {
    if (target.kind === 'group') await store.removeGroup(target.group.id)
    else await store.removePrompt(target.prompt.id)
    removeOpen.value = false
  } catch (e) {
    removeError.value = errorText(e)
  } finally {
    removeBusy.value = false
  }
}
</script>

<template>
  <PageLayout>
    <PageHeader :title="t('llm_providers.prompts.page.title')" :description="t('llm_providers.prompts.page.description')">
      <template #actions>
        <VBtn variant="text" :disabled="store.loading" @click="store.load()">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': store.loading }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
        <VBtn color="primary" variant="flat" @click="createGroup">
          <template #prepend><IconFolderPlus :size="16" /></template>
          {{ t('llm_providers.prompts.action.add_group') }}
        </VBtn>
      </template>
    </PageHeader>

    <FilterPanel :applied="applied" class="mb-3" @remove="removeFilter" @clear="store.clearFilters()">
      <SearchField
        v-model="store.query"
        :placeholder="t('llm_providers.prompts.filter.query')"
        density="compact"
        class="filter-search"
      />
      <VSelect
        v-model="store.groupFilter"
        :items="groupItems"
        :label="t('llm_providers.prompts.filter.group')"
        variant="outlined"
        density="compact"
        hide-details
        clearable
        :chips="false"
        class="filter-select"
      />
    </FilterPanel>

    <div class="prompt-list">
      <VProgressLinear v-if="store.loading && store.loaded" indeterminate height="2" class="prompt-list__progress" />

      <!-- A read refusal stands in the content's place, under the filters, not above the page: the
           screen's order does not change with whether the answer came. -->
      <VCard v-if="store.error" variant="outlined" rounded="lg">
        <SectionError :error="store.error" />
      </VCard>

      <VCard v-else-if="!store.loaded && store.loading" variant="outlined" rounded="lg">
        <div class="prompt-list__state"><VProgressCircular indeterminate size="24" width="3" /></div>
      </VCard>

      <VCard v-else-if="store.loaded && !store.groups.length" variant="outlined" rounded="lg">
        <div class="prompt-list__state">
          <p class="prompt-list__state-title">{{ t('llm_providers.prompts.empty.title') }}</p>
          <p class="prompt-list__state-hint">{{ t('llm_providers.prompts.empty.hint') }}</p>
          <VBtn color="primary" variant="flat" size="small" @click="createGroup">
            <template #prepend><IconFolderPlus :size="16" /></template>
            {{ t('llm_providers.prompts.action.add_group') }}
          </VBtn>
        </div>
      </VCard>

      <VCard v-else-if="store.nothingFound" variant="outlined" rounded="lg">
        <div class="prompt-list__state">
          <p class="prompt-list__state-title">{{ t('llm_providers.prompts.empty.nothing_found') }}</p>
          <VBtn variant="text" size="small" @click="store.clearFilters()">
            {{ t('llm_providers.action.reset_all') }}
          </VBtn>
        </div>
      </VCard>

      <PromptGroupCard
        v-for="section in store.error ? [] : store.sections"
        :key="section.group.id"
        :section="section"
        :reorderable="store.reorderable"
        :can-up="canShift(section.group, -1)"
        :can-down="canShift(section.group, 1)"
        @edit-group="editGroup"
        @remove-group="askRemove({ kind: 'group', group: $event })"
        @shift-group="store.moveGroup(section.group.id, $event)"
        @add-prompt="addPrompt"
        @edit-prompt="editPrompt"
        @remove-prompt="askRemove({ kind: 'prompt', prompt: $event })"
      />
    </div>

    <PromptGroupDialog v-model="groupFormOpen" :group="editingGroup" @saved="store.load()" />

    <SystemPromptDialog
      v-model="promptFormOpen"
      :prompt="editingPrompt"
      :group-id="promptGroupId"
      :groups="store.groups"
      @saved="store.load()"
    />

    <ConfirmDialog
      v-model="removeOpen"
      :title="removeTitle"
      :confirm-label="t('llm_providers.action.delete')"
      :loading="removeBusy"
      @confirm="confirmRemove"
    >
      <p class="remove-text">{{ removeText }}</p>
      <VAlert v-if="removeError" type="error" variant="tonal" density="compact" class="mt-3">
        {{ removeError }}
      </VAlert>
    </ConfirmDialog>
  </PageLayout>
</template>

<style scoped>
.prompt-list {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.prompt-list__progress {
  position: absolute;
  top: -6px;
  z-index: 1;
}

.prompt-list__state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 32px 16px;
  text-align: center;
}

.prompt-list__state-title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
}

.prompt-list__state-hint {
  margin: 0 0 6px;
  font-size: 13px;
  color: var(--text-muted);
}

.remove-text {
  margin: 0;
}
</style>
