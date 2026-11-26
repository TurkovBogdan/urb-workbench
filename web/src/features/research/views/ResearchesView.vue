<script setup lang="ts">
// The registry of researches: the filter panel over the list (`ResearchesList`), which is drawn as a
// table or as tiles laid out by group.
import { computed, onActivated, onDeactivated, ref, watch, type ComponentPublicInstance } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  IconFolders,
  IconRefresh,
  IconSortAscending,
  IconSortDescending,
  IconTable,
  IconTrash,
} from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import FilterPanel, { type AppliedFilter } from '@/components/FilterPanel.vue'
import SearchField from '@/components/SearchField.vue'
import SectionError from '@/components/SectionError.vue'
import { useChangeSubscription } from '@/composables/useChangeSubscription'
import { useFindShortcut } from '@/composables/useFindShortcut'

import GroupSelect from '../components/GroupSelect.vue'
import ResearchesList from '../components/ResearchesList.vue'
import { registryScopes, registryScopesModel } from '../search'
import { useGroupCatalogStore } from '../stores/group-catalog.store'
import { useResearchesStore, type ListView } from '../stores/researches.store'
import { RESEARCH_SORT_FIELDS, UNGROUPED_CODE, type ResearchSortBy } from '../api'

const { t } = useI18n()
const store = useResearchesStore()
// The catalogue is needed not for picking (`GroupSelect` holds that) but for the applied filter's
// chip: it carries the picked group's name.
const groupCatalog = useGroupCatalogStore()

const sortOptions = computed(() =>
  RESEARCH_SORT_FIELDS.map((field) => ({ title: t(`research.sort.by.${field}`), value: field })),
)

const viewOptions = computed<{ code: ListView; icon: typeof IconTable; label: string }[]>(() => [
  { code: 'table', icon: IconTable, label: t('research.list_view.table') },
  { code: 'grouped', icon: IconFolders, label: t('research.list_view.grouped') },
])

// Tiles have no headers to name the order with — they need the sort picker. The table names it
// with the header of the column it sorts by, and a second control for the same thing would drift.
const sortByFilters = computed(() => store.view === 'grouped')

// null — every group; UNGROUPED_CODE — only the ungrouped.
const groupFilterTitle = computed(() => {
  if (store.groupFilter === null) return t('research.group.select.all')
  if (store.groupFilter === UNGROUPED_CODE) return t('research.group.ungrouped.title')
  return groupCatalog.items.find((group) => group.code === store.groupFilter)?.title ?? ''
})

// The three layers of the haystack are buttons in the query field; the title and description are in
// it always, hence no fourth button. The field's label names what is searched.
const searchScopes = computed(() => registryScopes((scope) => t(`research.search.scope.${scope}`)))
const activeScopes = registryScopesModel(
  () => ({
    inBody: store.inBody,
    inAreasAndNotes: store.inAreasAndNotes,
    inSources: store.inSources,
  }),
  (next) => store.searchScopes(next),
)
const searchLabel = computed(() =>
  [
    t('research.research.filter.query_scope_base'),
    ...activeScopes.value.map((scope) => t(`research.search.haystack.${scope}`)),
  ].join(', '),
)

// The query waits for a pause in typing. A text back to what the store holds cancels the pending one
// — typed and erased within the pause, it is no search.
const SEARCH_DEBOUNCE_MS = 350
const queryInput = ref(store.query)
let queryTimer: ReturnType<typeof setTimeout> | null = null

watch(queryInput, (v) => {
  if (queryTimer) clearTimeout(queryTimer)
  if ((v ?? '') === store.query) return
  queryTimer = setTimeout(() => {
    store.query = v ?? ''
    store.resetPage()
    store.load()
  }, SEARCH_DEBOUNCE_MS)
})

watch(() => store.query, (v) => {
  if (v !== queryInput.value) queryInput.value = v
})

function reload() {
  store.resetPage()
  store.load()
}

function selectGroup(code: string | null) {
  store.groupFilter = code
  reload()
}

function selectSortBy(field: ResearchSortBy) {
  store.sortBy = field
  reload()
}

function toggleSortDir() {
  store.sortDir = store.sortDir === 'desc' ? 'asc' : 'desc'
  reload()
}

// ── The applied filters ───────────────────────────────────────────────────────
const CHIP_QUERY = 'query'
const CHIP_GROUP = 'group'
const CHIP_DELETED = 'deleted'
const EXTRA_DELETED = 'deleted'

/** A pressed button — shown. The trash costs a new request: the ordinary answer has no deleted. */
const extras = computed({
  get: () => (store.includeDeleted ? [EXTRA_DELETED] : []),
  set: (keys: string[]) => {
    const deleted = keys.includes(EXTRA_DELETED)
    if (deleted !== store.includeDeleted) void store.showDeleted(deleted)
  },
})

// "Deleted" gets a chip while shown: the line under the controls is where one looks to learn what
// the list shows, and a pressed button alone is easy to miss.
const applied = computed<AppliedFilter[]>(() => {
  const out: AppliedFilter[] = []
  if (store.query) out.push({ key: CHIP_QUERY, label: store.query })
  if (store.groupFilter !== null) out.push({ key: CHIP_GROUP, label: groupFilterTitle.value })
  if (store.includeDeleted) out.push({ key: CHIP_DELETED, label: t('research.filter.deleted') })
  return out
})

function drop(key: string) {
  if (key === CHIP_QUERY) queryInput.value = ''
  else if (key === CHIP_GROUP) selectGroup(null)
  else if (key === CHIP_DELETED) extras.value = []
}

function clearAll() {
  queryInput.value = ''
  store.clearFilters()
  store.load()
}

const filters = ref<ComponentPublicInstance | null>(null)
useFindShortcut(filters)

// The store is shared with a group's page, so the registry takes the group's context off itself
// every time — otherwise, back from a group, the list would stay narrowed. The group picked in the
// panel (`groupFilter`), on the contrary, outlives leaving the page, as the query does.
onActivated(() => {
  if (store.groupCode !== null) {
    store.groupCode = null
    store.resetPage()
  }
  store.load()
  // A query typed but not applied when the page was left went with its timer: the field shows what
  // the list is narrowed by.
  queryInput.value = store.query
})

onDeactivated(() => {
  if (queryTimer) clearTimeout(queryTimer)
})

// ── Live updates ──────────────────────────────────────────────────────────────
// The registry re-reads itself when the agent writes: a research, and what its counters count —
// areas, queries, sources; a group's change renames the marks and refreshes the picker's catalogue.
useChangeSubscription({
  entities: ['research.research', 'research.group', 'research.area', 'research.query', 'research.source'],
  match: () => true,
  onChange: (changes) => {
    if (changes.some((change) => change.entity === 'research.group')) {
      groupCatalog.invalidate()
      void groupCatalog.ensure()
    }
    void store.load()
  },
  onResync: () => {
    groupCatalog.invalidate()
    void groupCatalog.ensure()
    void store.load()
  },
  reloadsOnReturn: true,
})
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="t('research.research.list.title')"
      :description="t('research.research.list.description')"
    >
      <template #actions>
        <VBtn variant="text" :disabled="store.loading" @click="store.load()">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': store.loading }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
      </template>
    </PageHeader>

    <FilterPanel
      ref="filters"
      :applied="applied"
      class="researches-filters mb-3"
      @remove="drop"
      @clear="clearAll"
    >
      <SearchField
        v-model="queryInput"
        v-model:active-scopes="activeScopes"
        :scopes="searchScopes"
        :label="searchLabel"
        :loading="store.loading"
        density="compact"
        class="filter-search"
      />

      <GroupSelect
        :model-value="store.groupFilter"
        with-all
        with-ungrouped
        density="compact"
        class="filter-select"
        @update:model-value="selectGroup"
      />

      <!-- The field and the direction are one control (`.field-group`): a direction without the
           field it sorts by means nothing. -->
      <div v-if="sortByFilters" class="field-group researches-filters__sort">
        <VSelect
          :model-value="store.sortBy"
          :items="sortOptions"
          :label="t('research.sort.label')"
          variant="outlined"
          density="compact"
          hide-details
          :chips="false"
          @update:model-value="selectSortBy"
        />
        <VBtn
          variant="outlined"
          density="compact"
          icon
          class="field-group__btn"
          :aria-label="t(`research.sort.${store.sortDir}`)"
          @click="toggleSortDir"
        >
          <IconSortAscending v-if="store.sortDir === 'asc'" :size="16" />
          <IconSortDescending v-else :size="16" />
          <VTooltip activator="parent" location="top">
            {{ t(`research.sort.${store.sortDir}`) }}
          </VTooltip>
        </VBtn>
      </div>

      <!-- The layout and the trash stand last: they do not narrow the list by its content but
           change what is shown and how. `mandatory` — a layout is always there. -->
      <div class="filter-toggles researches-filters__toggles">
        <VBtnToggle
          v-model="store.view"
          mandatory
          density="compact"
          variant="outlined"
          divided
        >
          <VBtn v-for="view in viewOptions" :key="view.code" :value="view.code" icon size="small">
            <component :is="view.icon" :size="18" />
            <VTooltip activator="parent" location="top">{{ view.label }}</VTooltip>
          </VBtn>
        </VBtnToggle>

        <!-- A one-button group, not a switch: "Deleted" looks the same on the neighbouring lists. -->
        <VBtnToggle
          v-model="extras"
          multiple
          variant="outlined"
          divided
          density="compact"
          color="primary"
        >
          <VBtn :value="EXTRA_DELETED" size="small">
            <template #prepend><IconTrash :size="16" :stroke-width="1.7" /></template>
            {{ t('research.filter.deleted') }}
            <VTooltip activator="parent" location="top">{{ t('research.filter.show_deleted') }}</VTooltip>
          </VBtn>
        </VBtnToggle>
      </div>
    </FilterPanel>

    <SectionError v-if="store.error" :error="store.error" />

    <ResearchesList v-else />
  </PageLayout>
</template>

<style scoped>
/* Field widths come from `FilterPanel`; here only what is inside the fields. */
.researches-filters :deep(.v-field__input) { font-size: 13px; }

/* The width is held by the field; the direction button grew onto it on the right. */
.researches-filters__sort {
  flex: none;
}

.researches-filters__sort .v-select {
  width: 190px;
}

.researches-filters__toggles {
  display: flex;
  align-items: center;
  gap: 8px;
}

.researches-filters__toggles :deep(.v-btn) { font-size: 12px; }
</style>
