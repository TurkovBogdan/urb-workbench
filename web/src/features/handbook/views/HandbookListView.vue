<script setup lang="ts">
// The handbook section — every handbook, and how each stands in the current workspace.
//
// TEST IMPLEMENTATION (TASK@8EAB179834): the first working cut to try the scheme on; the look and
// the words are still to be settled.
//
// Handbooks are global: created, renamed and deleted here regardless of the workspace. Mounting is
// the workspace's: the switch in a row puts the handbook into the current workspace's canvas — the
// one the agent reads as its development rules — and the editor shows exactly that canvas. A
// handbook not mounted here is edited here (its name and line), not in the editor: write in what
// you work in.
import { computed, onActivated, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  IconBook2,
  IconDotsVertical,
  IconFileExport,
  IconFileImport,
  IconPencil,
  IconPlus,
  IconRefresh,
  IconRestore,
  IconTrash,
} from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import type { ActionMenuItem } from '@/components/ActionMenu.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import EntityRowList, { type EntityRowLabels } from '@/components/EntityRowList.vue'
import SectionError from '@/components/SectionError.vue'
import { startDownload } from '@/components/files/download'
import { errorText } from '@/api/errorText'
import { pushToast } from '@/composables/useToasts'
import { useChangeSubscription } from '@/composables/useChangeSubscription'

import { handbookExportUrl } from '../api'
import HandbookEntryDialog from '../components/HandbookEntryDialog.vue'
import HandbookFilters from '../components/HandbookFilters.vue'
import HandbookImportDialog from '../components/HandbookImportDialog.vue'
import HandbookRowSettings from '../components/HandbookRowSettings.vue'
import { handbookNodePath, displayPath } from '../paths'
import { useHandbookListStore, type HandbookListItem } from '../stores/handbook-list.store'

const { t } = useI18n()
const router = useRouter()
const store = useHandbookListStore()

onActivated(store.load)
// A handbook created or mounted elsewhere — another tab, or the person's own MCP-driven agent.
useChangeSubscription({
  entities: ['handbook.handbook', 'handbook.mount'],
  match: () => true,
  onChange: () => { void store.load() },
  onResync: () => { void store.load() },
  reloadsOnReturn: true,
})
// Another workspace picked in the sidebar: the mounts are its, the handbooks stay.
watch(() => store.workspace, () => { void store.load() })
watch(() => store.showDeleted, () => { void store.load() })

// The row's own words. `updatedAt` and `purge` are not drawn: the middle is the handbook's
// settings, and a deleted handbook is only restored here — it is never purged from the list.
const labels = computed<EntityRowLabels>(() => ({
  drag: t('handbook.list.drag'),
  deleted: t('handbook.list.deleted'),
  actions: t('handbook.list.actions'),
  updatedAt: '',
  edit: t('handbook.list.edit'),
  delete: t('handbook.list.delete'),
  restore: t('handbook.list.restore'),
  purge: '',
}))

// The archive is the whole handbook — its bin too — so a deleted one is exported as well. The
// browser takes it itself, the server names the file. No key letter until the interface's author
// names one.
function exportItem(item: HandbookListItem): ActionMenuItem {
  return { key: 'export', icon: IconFileExport, label: t('handbook.transfer.export'), run: () => startDownload(handbookExportUrl(item.code), '') }
}

function menu(item: HandbookListItem): ActionMenuItem[] {
  if (item.deleted_at) {
    return [
      { key: 'restore', icon: IconRestore, label: t('handbook.list.restore'), run: () => act(() => store.restore(item.code)) },
      exportItem(item),
    ]
  }
  return [
    { key: 'open', icon: IconBook2, label: t('handbook.list.open'), hotkey: 'O', run: () => openEditor(item) },
    { key: 'edit', icon: IconPencil, label: t('handbook.list.edit'), hotkey: 'E', run: () => edit(item) },
    exportItem(item),
    { key: 'delete', icon: IconTrash, label: t('handbook.list.delete'), danger: true, hotkey: 'D', divider: true, run: () => askRemove(item) },
  ]
}

// ── Import from an archive ────────────────────────────────────────────────────
const importOpen = ref(false)

// A mounted handbook opens in the materials at once; one mounted nowhere stays in this list.
function onImported(report: { code: string; mounted: boolean }) {
  if (report.mounted) {
    goTo(report.code)
    return
  }
  void store.load()
}

// Not available here: a grey, recessed plate — drawn by this page, below.
const rowClass = (item: HandbookListItem) => ({ 'handbook-row--off': !item.mounted })

const formOpen = ref(false)
const editing = ref<HandbookListItem | null>(null)
const removing = ref<HandbookListItem | null>(null)
const removeOpen = ref(false)

function create() {
  editing.value = null
  formOpen.value = true
}

function edit(item: HandbookListItem) {
  editing.value = item
  formOpen.value = true
}

function askRemove(item: HandbookListItem) {
  removing.value = item
  removeOpen.value = true
}

async function act(run: () => Promise<void>) {
  try {
    await run()
  } catch (e) {
    pushToast(errorText(e), 'error')
  }
}

async function confirmRemove() {
  const item = removing.value
  removeOpen.value = false
  if (item) await act(() => store.remove(item.code))
}

const mountAsk = ref<HandbookListItem | null>(null)
const mountAskOpen = ref(false)

function goTo(code: string) {
  void router.push(handbookNodePath(code))
}

// The editor shows the current workspace's canvas, so a handbook not mounted here is offered to be
// mounted first — one click instead of a refusal on the next page.
function openEditor(item: HandbookListItem) {
  if (item.mounted) {
    goTo(item.code)
    return
  }
  if (!store.workspace) {
    pushToast(t('handbook.list.no_workspace'), 'error')
    return
  }
  mountAsk.value = item
  mountAskOpen.value = true
}

async function mountAndOpen() {
  const item = mountAsk.value
  mountAskOpen.value = false
  if (!item) return
  try {
    await store.setMounted(item.code, true)
    goTo(item.code)
  } catch (e) {
    pushToast(errorText(e), 'error')
  }
}

// A new handbook is mounted at once and opened: it is created to be filled, and filling happens in
// the editor, on the canvas of the workspace you are in.
async function onCreated(row: { code: string }) {
  if (!editing.value && store.workspace) {
    await act(() => store.setMounted(row.code, true))
    goTo(row.code)
    return
  }
  await store.load()
}
</script>

<template>
  <PageLayout>
    <PageHeader :title="t('handbook.list.title')" :description="t('handbook.list.description')">
      <template #actions>
        <VBtn variant="text" :disabled="store.loading" @click="store.load">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': store.loading }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
        <VBtn color="primary" variant="flat" @click="create">
          <template #prepend><IconPlus :size="16" /></template>
          {{ t('handbook.list.add') }}
        </VBtn>

        <!-- The rare actions of the section — bringing a handbook in from an archive. -->
        <VMenu location="bottom end" :offset="4">
          <template #activator="{ props: menuProps }">
            <VBtn v-bind="menuProps" icon variant="text" :title="t('handbook.transfer.section_menu')">
              <IconDotsVertical :size="18" />
            </VBtn>
          </template>
          <VList density="compact">
            <VListItem :prepend-icon="IconFileImport" @click="importOpen = true">
              <VListItemTitle>{{ t('handbook.transfer.import') }}</VListItemTitle>
            </VListItem>
          </VList>
        </VMenu>
      </template>
    </PageHeader>

    <!-- Search and filters stay in view while scrolling — the task list's sticky toolbar. -->
    <div class="handbook-filters">
      <HandbookFilters />
    </div>

    <SectionError v-if="store.error" :error="store.error" />

    <div v-else-if="!store.loading && !store.items.length" class="handbook-empty">
      <p>{{ t('handbook.list.empty') }}</p>
      <VBtn color="primary" variant="flat" @click="create">{{ t('handbook.list.add') }}</VBtn>
    </div>

    <!-- Handbooks exist but the filters left none: the way out is clearing them, not creating. -->
    <div v-else-if="!store.loading && !store.visible.length" class="handbook-empty">
      <p>{{ t('handbook.list.nothing_found') }}</p>
    </div>

    <!-- The groups' and workspaces' row: a click opens the edit dialog, as there; the materials are
         reached from the menu. The middle holds the settings in this workspace. -->
    <EntityRowList
      v-else
      :items="store.visible"
      :reorderable="store.reorderable"
      :labels="labels"
      :menu="menu"
      :row-class="rowClass"
      :fallback-icon="IconBook2"
      @edit="edit"
      @move="(code, index) => act(() => store.move(code, index))"
    >
      <template #title-extra="{ item }">
        <span class="handbook-row__segment">{{ displayPath(item.segment) }}</span>
      </template>
      <template #columns="{ item }">
        <HandbookRowSettings
          :item="item"
          :can-mount="Boolean(store.workspace)"
          @mount="(on) => act(() => store.setMounted(item.code, on))"
          @lock="(value) => act(() => store.setLock(item.code, value))"
        />
      </template>
    </EntityRowList>

    <HandbookEntryDialog v-model="formOpen" :handbook="editing" @saved="onCreated" />
    <HandbookImportDialog v-model="importOpen" :workspace="store.workspace" @imported="onImported" />
    <ConfirmDialog
      v-model="mountAskOpen"
      :title="t('handbook.list.mount_title')"
      :text="t('handbook.list.mount_text', { title: mountAsk?.title ?? '' })"
      :confirm-label="t('handbook.list.mount_confirm')"
      tone="primary"
      @confirm="mountAndOpen"
    />
    <ConfirmDialog
      v-model="removeOpen"
      :title="t('handbook.list.delete_title')"
      :text="t('handbook.list.delete_text', { title: removing?.title ?? '' })"
      :confirm-label="t('handbook.list.delete')"
      @confirm="confirmRemove"
    />
  </PageLayout>
</template>

<style scoped>
/* The task list's sticky toolbar (`TasksView.vue` explains every line): the wrapper sticks to the
   scroller's very edge and paints the strip above the card in the page colour, the gap below fades
   out over the rows. On a phone the panel wraps tall, and stays put instead. */
.handbook-filters {
  position: sticky;
  top: calc(-1 * var(--page-layout-pad, 24px));
  z-index: 2;
  margin-top: -16px;
  padding-block: 16px 12px;
  background: linear-gradient(to bottom, var(--bg) calc(100% - 12px), transparent);
}

@media (max-width: 959px) {
  .handbook-filters { top: calc(-1 * var(--page-layout-pad, 16px)); }
}

@media (max-width: 600px) {
  .handbook-filters { position: static; }
}

/* Plain soft text, not a badge: the code is a secondary name beside the title. */
.handbook-row__segment {
  flex: none;
  font-size: 12px;
  color: var(--text-faint);
}

/* Not available here: a grey, recessed plate — still fully readable, just set aside from this
   workspace's canvas. Opaque on purpose: a see-through row reads as disabled, and its controls
   are not. The badge goes grey with it. */
:deep(.entity-row.handbook-row--off) {
  background: var(--surface-sunken);
  border-color: var(--border-sunken);
}

:deep(.handbook-row--off .entity-row__icon) {
  color: var(--text-faint);
  background: var(--surface);
}

:deep(.handbook-row--off .v-divider) { border-color: var(--border-sunken); }

.handbook-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  min-height: 200px;
  justify-content: center;
  color: var(--text-muted);
}
</style>
