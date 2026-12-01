<script setup lang="ts">
import { computed, onActivated, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconPlus, IconRefresh, IconSearch } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import SectionError from '@/components/SectionError.vue'
import AppDialog from '@/components/AppDialog.vue'
import TablePaginationBar from '@/components/TablePaginationBar.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { errorText } from '@/api/errorText'
import { fmtDateTime, fmtRelative } from '@/shared/utils/date'

import { useSearchesStore } from '../stores/searches.store'
import { STATUSES, STATUS_COLOR } from '../labels'
import { searchPath } from '../paths'
import type { EngineOption, RunStatus, SearchRow } from '../api'

const { t } = useI18n()
const router = useRouter()
const store = useSearchesStore()

const SEARCH_DEBOUNCE_MS = 350
const queryInput = ref(store.query)
let queryTimer: ReturnType<typeof setTimeout> | null = null

watch(queryInput, (v) => {
  if ((v ?? '') === store.query) return
  if (queryTimer) clearTimeout(queryTimer)
  queryTimer = setTimeout(() => {
    store.query = v ?? ''
    store.resetPage()
    store.load()
  }, SEARCH_DEBOUNCE_MS)
})

watch(() => store.query, (v) => {
  if (v !== queryInput.value) queryInput.value = v
})

const statusItems = computed(() =>
  STATUSES.map((s) => ({ value: s, title: t(`web_search.status.${s}`) })),
)

// The engines come from the backend with their passport names; until they arrive the code stands in.
const engineLabels = computed(() =>
  Object.fromEntries((store.engines?.search ?? []).map((option) => [option.code, option.label])),
)
const searchEngineItems = computed(() =>
  (store.engines?.search ?? []).map((option) => ({ value: option.code, title: option.label })),
)

function engineLabel(code: string): string {
  return engineLabels.value[code] ?? code
}

function onFilterChange() {
  store.resetPage()
  store.load()
}

function clearAll() {
  queryInput.value = ''
  store.clearFilters()
  store.load()
}

interface SortItem { key: string; order: 'asc' | 'desc' }

function onUpdateSortBy(value: SortItem[]) {
  const first = value[0]
  if (!first) return
  store.sortBy = first.key
  store.sortDir = first.order
  store.resetPage()
  store.load()
}

const tableSortBy = computed(() => [{ key: store.sortBy, order: store.sortDir }])

// ── launching a search (fire-and-forget) ─────────────────────────────────────
const dialog = ref(false)
const createError = ref<string | null>(null)
const createForm = ref({ query: '', pages: 0, searchEngine: '', fetchRoute: '' })

function optionItem(option: EngineOption) {
  return {
    value: option.code,
    title: option.ready ? option.label : `${option.label} — ${t('web_search.search.create.not_ready')}`,
    props: { disabled: !option.ready },
  }
}

const searchEngineOptions = computed(() => (store.engines?.search ?? []).map(optionItem))
// An empty route — the pages go by the module settings (the primary route, the fallback and their
// zones); a route named here replaces them whole.
const fetchRouteOptions = computed(() => [
  { value: '', title: t('web_search.search.field.fetch_by_settings'), props: { disabled: false } },
  ...(store.engines?.fetch ?? []).map(optionItem),
])
// The backend takes 1…`pages_max` links; past that, or with the field emptied, it refuses with a
// bare «validation failed» that does not say which field — the form holds the button back instead.
const pagesMax = computed(() => store.engines?.pages_max ?? 0)
const pagesValid = computed(() => {
  const pages = createForm.value.pages
  return Number.isInteger(pages) && pages >= 1 && pages <= pagesMax.value
})
const canSubmit = computed(() => createForm.value.query.trim().length > 0 && pagesValid.value)

// The form opens with the backend's choices and limits, so a click that beats the visit's own
// request asks for them first. A failed request is reported by the client's toast, and with
// nothing to choose from the dialog stays closed.
async function openCreate() {
  if (!store.engines) await store.loadEngines().catch(() => undefined)
  const engines = store.engines
  if (!engines) return
  createError.value = null
  createForm.value = {
    query: '',
    pages: engines.pages_default,
    searchEngine: engines.search_default,
    fetchRoute: '',
  }
  dialog.value = true
}

async function submitCreate() {
  if (!canSubmit.value) return
  createError.value = null
  try {
    await store.create({
      query: createForm.value.query.trim(),
      search_engine: createForm.value.searchEngine || null,
      fetch_route: createForm.value.fetchRoute || null,
      max_results: createForm.value.pages,
    })
    dialog.value = false
  } catch (e) {
    createError.value = errorText(e)
  }
}

function openSearch(_: unknown, row: { item: SearchRow }) {
  router.push(searchPath(row.item.code))
}

function onPageChange(p: number) {
  store.page = p
  store.load()
}

function onPageSizeChange(size: number) {
  store.pageSize = size
  store.resetPage()
  store.load()
}

const headers = computed(() => [
  { title: t('web_search.search.col.query'), key: 'query', sortable: true },
  { title: t('web_search.search.col.search_engine'), key: 'search_engine', sortable: true, width: 160 },
  { title: t('web_search.search.col.status'), key: 'status', sortable: true, width: 140 },
  { title: t('web_search.search.col.created_at'), key: 'created_at', sortable: true, width: 190 },
])

onActivated(() => {
  store.load()
  store.loadEngines()
})
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="t('web_search.search.list.title')"
      :description="t('web_search.search.list.description')"
    >
      <template #actions>
        <VBtn color="primary" variant="flat" @click="openCreate">
          <template #prepend><IconPlus :size="16" /></template>
          {{ t('web_search.action.create') }}
        </VBtn>
        <VBtn variant="text" :disabled="store.loading" @click="store.load()">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': store.loading }" /></template>
          {{ t('web_search.action.refresh') }}
        </VBtn>
      </template>
    </PageHeader>

    <VCard variant="outlined" rounded="lg" class="filter-panel mb-3">
      <div class="filter-grid">
        <VTextField
          v-model="queryInput"
          :label="t('web_search.search.filter.query')"
          :prepend-inner-icon="IconSearch"
          variant="outlined"
          density="comfortable"
          hide-details
          clearable
        />
        <VSelect
          v-model="store.searchEngine"
          :items="searchEngineItems"
          :label="t('web_search.search.filter.search_engine')"
          variant="outlined"
          density="comfortable"
          hide-details
          clearable
          :chips="false"
          @update:model-value="onFilterChange"
        />
        <VSelect
          v-model="store.status"
          :items="statusItems"
          :label="t('web_search.search.filter.status')"
          variant="outlined"
          density="comfortable"
          hide-details
          clearable
          :chips="false"
          @update:model-value="onFilterChange"
        />
      </div>

      <div v-if="store.hasActiveFilters" class="filter-chips">
        <VChip v-if="store.query" size="small" closable @click:close="queryInput = ''">
          {{ store.query }}
        </VChip>
        <VChip
          v-if="store.searchEngine"
          size="small"
          closable
          @click:close="store.searchEngine = null; onFilterChange()"
        >
          {{ engineLabel(store.searchEngine) }}
        </VChip>
        <VChip
          v-if="store.status"
          size="small"
          closable
          @click:close="store.status = null; onFilterChange()"
        >
          {{ t(`web_search.status.${store.status as RunStatus}`) }}
        </VChip>
        <VBtn variant="text" size="small" @click="clearAll">
          {{ t('web_search.action.clear_filters') }}
        </VBtn>
      </div>
    </VCard>

    <SectionError v-if="store.error" :error="store.error" />

    <VCard v-else variant="outlined" rounded="lg">
      <VDataTable
        :headers="headers"
        :items="store.items"
        :loading="store.loading"
        :items-per-page="store.pageSize"
        :sort-by="tableSortBy"
        must-sort
        item-value="code"
        density="comfortable"
        hover
        hide-default-footer
        :no-data-text="t('web_search.search.list.empty')"
        @click:row="openSearch"
        @update:sort-by="onUpdateSortBy"
      >
        <template #[`item.query`]="{ item }">
          <span class="request-cell">{{ item.query }}</span>
        </template>
        <template #[`item.search_engine`]="{ item }">
          <span class="muted-cell">{{ engineLabel(item.search_engine) }}</span>
        </template>
        <template #[`item.status`]="{ item }">
          <StatusBadge :color="STATUS_COLOR[item.status]" :pulse="item.status === 'processing'">
            {{ t(`web_search.status.${item.status}`) }}
          </StatusBadge>
        </template>
        <template #[`item.created_at`]="{ item }">
          <div class="date-cell">{{ fmtDateTime(item.created_at) }}</div>
          <div class="date-rel">{{ fmtRelative(item.created_at) }}</div>
        </template>
      </VDataTable>

      <TablePaginationBar
        :page="store.page"
        :page-size="store.pageSize"
        :total="store.total"
        :page-count="store.pageCount"
        @update:page="onPageChange"
        @update:page-size="onPageSizeChange"
      />
    </VCard>

    <!-- A refusal of the launch lives IN the dialog, not in a toast: the person looks here, and the
         dialog stays open with the query typed. The client keeps quiet about it (report: false). -->
    <AppDialog v-model="dialog" :title="t('web_search.search.create.title')">
      <VAlert v-if="createError" type="error" variant="tonal" density="compact" class="mb-3">
        {{ createError }}
      </VAlert>
      <VTextarea
        v-model="createForm.query"
        :label="t('web_search.search.create.query')"
        :placeholder="t('web_search.search.create.query_ph')"
        variant="outlined"
        density="comfortable"
        rows="2"
        auto-grow
        autofocus
        hide-details
        @keydown.enter.exact.prevent="submitCreate"
      />
      <div class="create-grid">
        <VSelect
          v-model="createForm.searchEngine"
          :items="searchEngineOptions"
          :label="t('web_search.search.field.search_engine')"
          variant="outlined"
          density="comfortable"
          hide-details
          :chips="false"
        />
        <VSelect
          v-model="createForm.fetchRoute"
          :items="fetchRouteOptions"
          :label="t('web_search.search.field.fetch_route')"
          variant="outlined"
          density="comfortable"
          hide-details
          :chips="false"
        />
        <VTextField
          v-model.number="createForm.pages"
          type="number"
          :min="1"
          :max="pagesMax"
          :error="!pagesValid"
          :label="t('web_search.search.create.pages')"
          variant="outlined"
          density="comfortable"
          hide-details
        />
      </div>

      <template #actions>
        <VBtn variant="text" @click="dialog = false">
          {{ t('web_search.search.create.cancel') }}
        </VBtn>
        <VBtn
          color="primary"
          variant="flat"
          :disabled="!canSubmit"
          :loading="store.creating"
          @click="submitCreate"
        >
          {{ t('web_search.search.create.submit') }}
        </VBtn>
      </template>
    </AppDialog>
  </PageLayout>
</template>

<style scoped>
.filter-panel {
  padding: 12px;
}

.filter-grid {
  display: grid;
  grid-template-columns: 1fr minmax(0, 200px) minmax(0, 200px);
  gap: 12px;
  align-items: center;
}

.filter-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
}

.request-cell {
  font-weight: 500;
}

.muted-cell {
  color: var(--text-muted);
}

.create-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 12px;
}

.create-grid > :last-child {
  grid-column: 1 / -1;
  max-width: 160px;
}

.date-cell {
  white-space: nowrap;
  color: var(--text-muted);
}

.date-rel {
  white-space: nowrap;
  font-size: 12px;
  color: var(--text-faint);
}

@media (max-width: 720px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
