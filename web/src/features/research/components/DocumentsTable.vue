<script setup lang="ts">
// Sources — a card with its own filters and a table. The rows come as a prop: the page's store owns
// them (the page's search looks through them too), and here are the display and the table's own
// filters. The data is bounded (a few hundred at most), so filtering, sorting and pages are the
// client's — instant, with no request per move.
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  IconExternalLink,
  IconFileText,
  IconRefresh,
  IconSearch,
  IconWorldWww,
} from '@tabler/icons-vue'

import ActionMenu, { type ActionMenuItem } from '@/components/ActionMenu.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import TablePaginationBar from '@/components/TablePaginationBar.vue'
import { DEFAULT_PAGE_SIZE } from '@/constants/pagination'
import { fmtDateTime } from '@/shared/utils/date'

import { type SourceDocumentRow, type SourceStatus } from '../api'
import { SOURCE_STATUS_COLOR, useFetchErrorLabels } from '../labels'

const props = defineProps<{
  items: SourceDocumentRow[]
  loading?: boolean
  /** The code of the row whose material is being fetched. */
  refetchingCode?: string | null
  /** The section's owner is in the trash: the backend refuses a refetch. */
  readonly?: boolean
}>()

// The action itself is the page's: it has its own store of sources to read again.
const emit = defineEmits<{ refetchOne: [code: string] }>()

const { t } = useI18n()
const router = useRouter()
const { fetchErrorText } = useFetchErrorLabels()

// Relevance in bands rather than ten values: of a score one asks "is it worth reading", not "is it
// exactly eight". A band of its own — not rated (`relevance = null`).
type RelevanceBand = 'high' | 'medium' | 'low' | 'unrated'

const RELEVANCE_BANDS: Record<RelevanceBand, (relevance: number | null) => boolean> = {
  high: (relevance) => relevance !== null && relevance >= 8,
  medium: (relevance) => relevance !== null && relevance >= 4 && relevance <= 7,
  low: (relevance) => relevance !== null && relevance <= 3,
  unrated: (relevance) => relevance === null,
}

const STATUSES: SourceStatus[] = ['kept', 'filtered', 'pending', 'error']

const query = ref('')
const status = ref<SourceStatus | null>(null)
const relevanceBand = ref<RelevanceBand | null>(null)
const page = ref(1)
const pageSize = ref(DEFAULT_PAGE_SIZE)

function clearFilters() {
  query.value = ''
  status.value = null
  relevanceBand.value = null
  page.value = 1
}

const counts = computed(() => {
  const map: Record<string, number> = {}
  for (const doc of props.items) map[doc.status] = (map[doc.status] ?? 0) + 1
  return map
})

// Only the statuses that occur: an empty item promises a selection that is not there.
const statusItems = computed(() =>
  STATUSES.filter((s) => (counts.value[s] ?? 0) > 0).map((s) => ({
    title: `${t(`research.source.status.${s}`)} · ${counts.value[s]}`,
    value: s,
  })),
)

const relevanceItems = computed(() =>
  (Object.keys(RELEVANCE_BANDS) as RelevanceBand[]).map((band) => ({
    title: t(`research.doc.relevance.${band}`),
    value: band,
  })),
)

// The table's search looks at what the row shows — the title and the address. A hit in a hidden
// text would read as a broken filter. (The page's search, on the contrary, looks into the review:
// there the question is "where is X", not "narrow the list".)
function matchesRow(doc: SourceDocumentRow, needle: string): boolean {
  return `${doc.title ?? ''} ${doc.url ?? ''}`.toLowerCase().includes(needle)
}

const filtered = computed(() => {
  const needle = query.value.trim().toLowerCase()
  const band = relevanceBand.value
  return props.items.filter((doc) => {
    if (status.value && doc.status !== status.value) return false
    if (band && !RELEVANCE_BANDS[band](doc.relevance)) return false
    return !needle || matchesRow(doc, needle)
  })
})

const hasActiveFilters = computed(
  () => !!query.value || status.value !== null || relevanceBand.value !== null,
)

const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)))

// A selection that collapsed must not leave the person on a page that no longer exists.
watch(filtered, () => {
  if (page.value > pageCount.value) page.value = 1
})

// A computed list: the captions follow a language switch.
const headers = computed(() => [
  { title: '', key: 'actions', sortable: false, width: 56 },
  {
    title: t('research.doc.col.title'),
    key: 'title',
    // Sorted by the text shown: without a title the cell shows the address.
    value: (item: SourceDocumentRow) => item.title || item.url || '',
    // Below this the clamped title stops being readable; the table scrolls instead.
    minWidth: 160,
  },
  { title: t('research.doc.col.status'), key: 'status', width: 136 },
  { title: t('research.doc.col.relevance'), key: 'relevance', width: 136, align: 'end' as const },
  { title: t('research.doc.col.updated_at'), key: 'updated_at', width: 136 },
])

const sourcePath = (code: string) => `/research/sources/${code}`

function openSource(_: unknown, row: { item: SourceDocumentRow }) {
  router.push(sourcePath(row.item.code))
}

function onPageSizeChange(size: number) {
  pageSize.value = size
  page.value = 1
}

function openInNewTab(path: string) {
  window.open(router.resolve(path).href, '_blank', 'noopener')
}

// ── Row menu ──────────────────────────────────────────────────────────────────
// Opens from the "⋯" and on a right click anywhere on the row. The list keeps only whose is open, to
// mark that row.
const openMenu = ref<string | null>(null)
const menus = new Map<string, InstanceType<typeof ActionMenu>>()

function bindMenu(code: string, menu: unknown) {
  if (menu) menus.set(code, menu as InstanceType<typeof ActionMenu>)
  else menus.delete(code)
}

function setMenu(code: string, open: boolean) {
  if (open) openMenu.value = code
  else if (openMenu.value === code) openMenu.value = null
}

function onRowContextMenu(event: MouseEvent, row: { item: SourceDocumentRow }) {
  menus.get(row.item.code)?.openAt(event)
}

// A refetch works in any status: the material is fetched anew, so the old review is taken off and
// the source goes back to the queue. E opens, as a row's opening does everywhere; T — a new tab.
function menuItems(doc: SourceDocumentRow): ActionMenuItem[] {
  const items: ActionMenuItem[] = [
    { key: 'open', icon: IconFileText, label: t('research.doc.action.open_card'), hotkey: 'E', run: () => router.push(sourcePath(doc.code)) },
    { key: 'open-tab', icon: IconExternalLink, label: t('research.action.open_new_tab'), hotkey: 'T', run: () => openInNewTab(sourcePath(doc.code)) },
    {
      key: 'open-source',
      icon: IconExternalLink,
      label: t('research.doc.action.open_source'),
      disabled: !doc.url,
      divider: true,
      run: () => { if (doc.url) window.open(doc.url, '_blank', 'noopener') },
    },
  ]
  if (doc.page_code) {
    const pageCode = doc.page_code
    items.push({
      key: 'open-page',
      icon: IconWorldWww,
      label: t('research.doc.action.open_page'),
      run: () => router.push(`/content-search/pages/${pageCode}`),
    })
  }
  items.push({
    key: 'refetch',
    icon: IconRefresh,
    label: t('research.doc.action.refetch_one'),
    disabled: props.readonly || props.refetchingCode === doc.code,
    divider: true,
    run: () => emit('refetchOne', doc.code),
  })
  return items
}

function rowProps({ item }: { item: SourceDocumentRow }) {
  return { class: { 'doc-row--menu': openMenu.value === item.code } }
}
</script>

<template>
  <VCard variant="outlined" rounded="lg">
    <div class="doc-filters">
      <VTextField
        v-model="query"
        :label="t('research.doc.filter.query')"
        :prepend-inner-icon="IconSearch"
        variant="outlined"
        density="comfortable"
        hide-details
        clearable
      />
      <VSelect
        v-model="status"
        :items="statusItems"
        :label="t('research.doc.filter.status')"
        variant="outlined"
        density="comfortable"
        hide-details
        clearable
        :chips="false"
      />
      <VSelect
        v-model="relevanceBand"
        :items="relevanceItems"
        :label="t('research.doc.filter.relevance')"
        variant="outlined"
        density="comfortable"
        hide-details
        clearable
        :chips="false"
      />
    </div>

    <div v-if="hasActiveFilters" class="doc-filters__chips">
      <VChip v-if="query" size="small" closable @click:close="query = ''">{{ query }}</VChip>
      <VChip v-if="status" size="small" closable @click:close="status = null">
        {{ t(`research.source.status.${status}`) }}
      </VChip>
      <VChip v-if="relevanceBand" size="small" closable @click:close="relevanceBand = null">
        {{ t(`research.doc.relevance.${relevanceBand}`) }}
      </VChip>
      <VBtn variant="text" size="small" @click="clearFilters">
        {{ t('common.filter.reset') }}
      </VBtn>
    </div>

    <VDivider />

    <VDataTable
      v-model:page="page"
      :headers="headers"
      :items="filtered"
      :loading="loading"
      :items-per-page="pageSize"
      :row-props="rowProps"
      item-value="code"
      density="comfortable"
      hover
      hide-default-footer
      :no-data-text="t('research.doc.empty')"
      @click:row="openSource"
      @contextmenu:row="onRowContextMenu"
    >
      <template #[`item.actions`]="{ item }">
        <ActionMenu
          :ref="(menu) => bindMenu(item.code, menu)"
          class="doc-actions"
          :open="openMenu === item.code"
          :items="menuItems(item)"
          :code="item.code"
          :label="t('research.doc.action.actions')"
          @update:open="setMenu(item.code, $event)"
        />
      </template>

      <template #[`item.title`]="{ item }">
        <div class="doc-title">{{ item.title || item.url }}</div>
        <div v-if="item.url" class="doc-url">{{ item.url }}</div>
      </template>
      <!-- Why it did not come stands under the status: the badge says that, the line says why. -->
      <template #[`item.status`]="{ item }">
        <StatusBadge :color="SOURCE_STATUS_COLOR[item.status]">
          {{ t(`research.source.status.${item.status}`) }}
        </StatusBadge>
        <div v-if="item.status === 'error' && item.error" class="doc-reason">
          {{ fetchErrorText(item.error) }}
        </div>
      </template>
      <template #[`item.relevance`]="{ item }">
        <span class="doc-relevance">{{ item.relevance ?? '—' }}</span>
      </template>
      <template #[`item.updated_at`]="{ item }">
        <span class="doc-date">{{ fmtDateTime(item.updated_at) }}</span>
      </template>
    </VDataTable>

    <TablePaginationBar
      :page="page"
      :page-size="pageSize"
      :total="filtered.length"
      :page-count="pageCount"
      @update:page="page = $event"
      @update:page-size="onPageSizeChange"
    />
  </VCard>
</template>

<style scoped>
.doc-filters {
  display: grid;
  grid-template-columns: 1fr 200px 200px;
  gap: 12px;
  padding: 12px;
}

@media (max-width: 899px) {
  .doc-filters {
    grid-template-columns: 1fr;
  }
}

.doc-filters__chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 0 12px 12px;
}

.doc-actions {
  color: var(--text-faint);
}

/* While its menu is open the row keeps a mark: the pointer has gone to the items, and only this
   mark says which row the actions will hit. The rows are the table's, hence `:deep`. */
:deep(.doc-row--menu > td) {
  background: var(--surface-hi);
}

/* A zero intrinsic width keeps a long title or address from widening its column: the text takes
   the width the fixed columns leave and is clamped there instead of breaking letter by letter. */
.doc-title,
.doc-url {
  width: 0;
  min-width: 100%;
  overflow: hidden;
}

.doc-title {
  font-weight: 500;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.doc-url {
  font-size: 12px;
  color: var(--text-faint);
  white-space: nowrap;
  text-overflow: ellipsis;
}

/* «Не разобран» is two words: unbroken, the badge stays one line high like its neighbours. */
:deep(.status-badge) {
  white-space: nowrap;
}

.doc-reason {
  margin-top: 2px;
  font-size: 12px;
  color: var(--text-faint);
}

.doc-relevance {
  font-family: var(--font-mono);
  color: var(--text-muted);
}

.doc-date {
  white-space: nowrap;
  color: var(--text-muted);
}
</style>
