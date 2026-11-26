<script setup lang="ts">
import { computed, onActivated, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconRefresh, IconReload, IconSearch } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import ActionMenu, { type ActionMenuItem } from '@/components/ActionMenu.vue'
import SectionError from '@/components/SectionError.vue'
import TablePaginationBar from '@/components/TablePaginationBar.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { fmtDateTime, fmtRelative } from '@/shared/utils/date'

import { usePagesStore } from '../stores/pages.store'
import { STATUSES, STATUS_COLOR, useFetchErrorLabels } from '../labels'
import type { PageRow, RunStatus } from '../api'

const { t } = useI18n()
const { fetchErrorText } = useFetchErrorLabels()
const router = useRouter()
const store = usePagesStore()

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
  STATUSES.map((s) => ({ value: s, title: t(`content_search.status.${s}`) })),
)

function onFilterChange() {
  store.resetPage()
  store.load()
}

function filterByHost(host: string) {
  store.host = host
  onFilterChange()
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

function openPage(_: unknown, row: { item: PageRow }) {
  router.push(`/content-search/pages/${encodeURIComponent(row.item.code)}`)
}

// A page another run is fetching right now is that run's: the backend would refuse it as busy.
function rowMenu(page: PageRow): ActionMenuItem[] {
  return [
    {
      key: 'refetch',
      icon: IconReload,
      label: t('content_search.action.refetch'),
      disabled: page.status === 'processing' || store.refetching.has(page.code),
      run: () => store.refetch(page.code),
    },
  ]
}

function failureShown(page: PageRow): boolean {
  return !!page.last_error && (page.status === 'error' || !!page.retry_at)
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

// The page itself takes what the fixed columns leave: at a laptop's width a wider rest squeezed
// its title and address into a column of a few letters.
const headers = computed(() => [
  { title: t('content_search.page.col.url'), key: 'url', sortable: true },
  { title: t('content_search.page.col.host'), key: 'host', sortable: true, width: 180 },
  { title: t('content_search.page.col.status'), key: 'status', sortable: true, width: 150 },
  { title: t('content_search.page.col.created_at'), key: 'created_at', sortable: true, width: 160 },
  { title: t('content_search.page.col.fetched_at'), key: 'fetched_at', sortable: true, width: 160 },
  { title: '', key: 'actions', sortable: false, width: 56 },
])

onActivated(() => store.load())
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="t('content_search.page.list.title')"
      :description="t('content_search.page.list.description')"
    >
      <template #actions>
        <VBtn variant="text" :disabled="store.loading" @click="store.load()">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': store.loading }" /></template>
          {{ t('content_search.action.refresh') }}
        </VBtn>
      </template>
    </PageHeader>

    <VCard variant="outlined" rounded="lg" class="filter-panel mb-3">
      <div class="filter-grid">
        <VTextField
          v-model="queryInput"
          :label="t('content_search.page.filter.query')"
          :prepend-inner-icon="IconSearch"
          variant="outlined"
          density="comfortable"
          hide-details
          clearable
        />
        <VSelect
          v-model="store.status"
          :items="statusItems"
          :label="t('content_search.page.filter.status')"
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
          v-if="store.status"
          size="small"
          closable
          @click:close="store.status = null; onFilterChange()"
        >
          {{ t(`content_search.status.${store.status as RunStatus}`) }}
        </VChip>
        <VChip
          v-if="store.host"
          size="small"
          closable
          @click:close="store.host = null; onFilterChange()"
        >
          {{ store.host }}
        </VChip>
        <VBtn variant="text" size="small" @click="clearAll">
          {{ t('content_search.action.clear_filters') }}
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
        :no-data-text="t('content_search.page.list.empty')"
        @click:row="openPage"
        @update:sort-by="onUpdateSortBy"
      >
        <template #[`item.url`]="{ item }">
          <div class="url-cell">{{ item.title || item.url }}</div>
          <div v-if="item.title" class="url-sub">{{ item.url }}</div>
        </template>
        <template #[`item.host`]="{ item }">
          <button type="button" class="host-cell" @click.stop="filterByHost(item.host)">{{ item.host }}</button>
        </template>
        <template #[`item.status`]="{ item }">
          <StatusBadge
            :color="STATUS_COLOR[item.status]"
            :pulse="item.status === 'processing' || store.refetching.has(item.code)"
          >
            {{ t(`content_search.status.${item.status}`) }}
          </StatusBadge>
          <div v-if="failureShown(item)" class="reason">
            {{ fetchErrorText(item.last_error) }}
          </div>
          <div v-if="item.retry_at" class="reason">
            {{ t('content_search.page.list.retry_in', { when: fmtRelative(item.retry_at) }) }}
          </div>
        </template>
        <template #[`item.created_at`]="{ item }">
          <div class="date-cell">{{ fmtDateTime(item.created_at) }}</div>
          <div class="date-rel">{{ fmtRelative(item.created_at) }}</div>
        </template>
        <template #[`item.fetched_at`]="{ item }">
          <template v-if="item.fetched_at">
            <div class="date-cell">{{ fmtDateTime(item.fetched_at) }}</div>
            <div class="date-rel">{{ fmtRelative(item.fetched_at) }}</div>
          </template>
          <span v-else class="date-cell">—</span>
        </template>
        <template #[`item.actions`]="{ item }">
          <ActionMenu :items="rowMenu(item)" :code="item.code" :label="t('content_search.page.list.row_menu')" />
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
  </PageLayout>
</template>

<style scoped>
.filter-panel {
  padding: 12px;
}

.filter-grid {
  display: grid;
  grid-template-columns: 1fr minmax(0, 200px);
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

/* A title breaks between words, and inside one only when it is longer than the column; an address
   has no spaces to break at, so it breaks anywhere. */
.url-cell {
  font-weight: 500;
  overflow-wrap: anywhere;
}

.url-sub {
  font-size: 12px;
  color: var(--text-faint);
  word-break: break-all;
}

.host-cell {
  color: var(--text-muted);
  background: none;
  border: 0;
  padding: 0;
  cursor: pointer;
  text-align: left;
}

.host-cell:hover {
  color: var(--accent);
}

.reason {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-faint);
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
