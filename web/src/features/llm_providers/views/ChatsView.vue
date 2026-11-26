<script setup lang="ts">
// Chats — the table of every chat. The search by title, the order and the pages are on the backend
// (`GET /sessions`). A row opens the chat's page; the model and its settings change there.
//
// The filters live in the page's state: the page lies under the shared KeepAlive, and coming back
// from a chat's page returns to the same selection.
import { computed, onActivated, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { useDisplay } from 'vuetify'
import { IconMessagePlus, IconMessages, IconRefresh } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import FilterPanel, { type AppliedFilter } from '@/components/FilterPanel.vue'
import SearchField from '@/components/SearchField.vue'
import SectionError from '@/components/SectionError.vue'
import TablePaginationBar from '@/components/TablePaginationBar.vue'
import { fmtDateTime } from '@/shared/utils/date'

import NewChatDialog from '../components/NewChatDialog.vue'
import { listChatSessions, type ChatListItem, type ChatSession } from '../api'
import { CHAT_SORT_KEYS, type ChatSortKey } from '../constants'

defineOptions({ inheritAttrs: false })

const { t } = useI18n()
const router = useRouter()
const { width } = useDisplay()

// Narrower than this the columns do not fit: a row becomes a card.
const TABLE_MIN_WIDTH = 900
const stacked = computed(() => width.value < TABLE_MIN_WIDTH)
// Narrower than this the creation date goes: when something happened in the chat matters more.
const FULL_TABLE_MIN_WIDTH = 1200
const compact = computed(() => !stacked.value && width.value < FULL_TABLE_MIN_WIDTH)

const PAGE_SIZES = [25, 50, 100]

const items = ref<ChatListItem[]>([])
const total = ref(0)
const loading = ref(true)
const refreshing = ref(false)
const error = ref<unknown>(null)
const createOpen = ref(false)

const search = ref('')
const searchActive = ref('')
let searchTimer: ReturnType<typeof setTimeout> | null = null

const page = ref(1)
const pageSize = ref(PAGE_SIZES[1])
const sortBy = ref<ChatSortKey>('last_activity_at')
const sortDir = ref<'asc' | 'desc'>('desc')

let requestSeq = 0

const applied = computed<AppliedFilter[]>(() =>
  searchActive.value ? [{ key: 'search', label: searchActive.value }] : [],
)
const hasFilters = computed(() => applied.value.length > 0)
const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))

const headers = computed(() => [
  { title: t('llm_providers.chats.col.title'), key: 'title' },
  { title: t('llm_providers.chats.col.model'), key: 'model', width: 240, sortable: false },
  { title: t('llm_providers.chats.col.turns'), key: 'turns', width: 110, sortable: false },
  { title: t('llm_providers.chats.col.last_activity'), key: 'last_activity_at', width: 160 },
  ...(compact.value ? [] : [{ title: t('llm_providers.chats.col.created'), key: 'created_at', width: 160 }]),
])

const tableSortBy = computed(() => [{ key: sortBy.value, order: sortDir.value }])

function isSortKey(key: string): key is ChatSortKey {
  return (CHAT_SORT_KEYS as readonly string[]).includes(key)
}

function onUpdateSortBy(value: { key: string; order?: boolean | 'asc' | 'desc' }[]) {
  const first = value[0]
  if (!first || !isSortKey(first.key)) return
  sortBy.value = first.key
  sortDir.value = first.order === 'desc' ? 'desc' : 'asc'
  page.value = 1
}

watch(search, (value) => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    searchActive.value = (value ?? '').trim()
    page.value = 1
  }, 300)
})

watch([searchActive, page, pageSize, sortBy, sortDir], () => void load())

function clearSearch() {
  if (searchTimer) clearTimeout(searchTimer)
  search.value = ''
  searchActive.value = ''
}

function removeFilter(key: string) {
  if (key === 'search') clearSearch()
  page.value = 1
}

function clearAll() {
  clearSearch()
  page.value = 1
}

async function load({ quiet = false }: { quiet?: boolean } = {}) {
  const seq = ++requestSeq
  if (!quiet) loading.value = true
  try {
    const answer = await listChatSessions(
      {
        q: searchActive.value || null,
        page: page.value,
        page_size: pageSize.value,
        sort_by: sortBy.value,
        sort_dir: sortDir.value,
      },
      { report: false },
    )
    if (seq !== requestSeq) return
    items.value = answer.items
    total.value = answer.total
    error.value = null
  } catch (e) {
    if (seq !== requestSeq) return
    error.value = e
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

async function refresh() {
  if (refreshing.value) return
  refreshing.value = true
  try {
    await load({ quiet: true })
  } finally {
    refreshing.value = false
  }
}

function openChat(id: number) {
  void router.push({ name: 'llm-chat', params: { id } })
}

onActivated(() => {
  void load({ quiet: items.value.length > 0 })
})

function onRowClick(_event: Event, row: { item: ChatListItem }) {
  openChat(row.item.id)
}

function onCreated(session: ChatSession) {
  openChat(session.id)
}
</script>

<template>
  <PageLayout>
    <PageHeader :title="t('llm_providers.chats.page.title')" :description="t('llm_providers.chats.page.description')">
      <template #actions>
        <VBtn variant="text" :disabled="refreshing" data-action="refresh" @click="refresh">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': refreshing || loading }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
        <VBtn color="primary" variant="flat" :prepend-icon="IconMessagePlus" data-action="new-chat" @click="createOpen = true">
          {{ t('llm_providers.chats.action.new') }}
        </VBtn>
      </template>
    </PageHeader>

    <FilterPanel :applied="applied" class="mb-3" @remove="removeFilter" @clear="clearAll">
      <SearchField
        v-model="search"
        :placeholder="t('llm_providers.chats.filter.search')"
        density="compact"
        class="filter-search"
        data-filter="search"
      />
    </FilterPanel>

    <VCard v-if="error" variant="outlined" rounded="lg">
      <SectionError :error="error" />
    </VCard>

    <VCard v-else variant="outlined" rounded="lg" class="chats-card">
      <VDataTableServer
        :headers="headers"
        :items="items"
        :items-length="total"
        :items-per-page="pageSize"
        :page="page"
        :sort-by="tableSortBy"
        must-sort
        :loading="loading"
        :mobile="stacked"
        density="compact"
        hover
        hide-default-footer
        item-value="id"
        class="chats-table"
        :class="stacked ? 'chats-table--stacked' : 'chats-table--fixed'"
        @update:sort-by="onUpdateSortBy"
        @click:row="onRowClick"
      >
        <template #loading>
          <VSkeletonLoader type="table-row@6" class="table-skeleton" />
        </template>

        <template #no-data>
          <div class="chats-empty">
            <IconMessages :size="28" class="chats-empty__icon" />
            <div class="chats-empty__title">
              {{ hasFilters ? t('llm_providers.chats.list.empty_filtered') : t('llm_providers.chats.list.empty') }}
            </div>
            <VBtn v-if="!hasFilters" variant="tonal" size="small" @click="createOpen = true">
              {{ t('llm_providers.chats.action.new') }}
            </VBtn>
          </div>
        </template>

        <template #item.title="{ item }">
          <div class="two-lines" :data-chat="item.id">
            <div class="line line--main" :title="item.title ?? ''">
              {{ item.title || t('llm_providers.chats.list.untitled') }}
            </div>
            <div class="line line--sub num">#{{ item.id }}</div>
          </div>
        </template>

        <template #item.model="{ item }">
          <div class="two-lines">
            <div class="line" :title="item.meta.model ?? ''">{{ item.meta.model ?? t('llm_providers.chats.feed.no_model') }}</div>
            <div class="line line--sub">{{ item.meta.provider ?? '' }}&nbsp;</div>
          </div>
        </template>

        <template #item.turns="{ item }">
          <div class="two-lines">
            <div class="line num">{{ item.turns }}</div>
            <div class="line line--sub" :class="{ 'line--warn': item.failed > 0 }">
              <template v-if="item.failed > 0">{{ t('llm_providers.chats.list.failed', item.failed) }}</template>&nbsp;
            </div>
          </div>
        </template>

        <template #item.last_activity_at="{ item }">
          <span class="num cell-num">{{ fmtDateTime(item.last_activity_at) }}</span>
        </template>

        <template #item.created_at="{ item }">
          <span class="num cell-num cell-num--muted">{{ fmtDateTime(item.created_at) }}</span>
        </template>
      </VDataTableServer>

      <TablePaginationBar
        v-if="total > 0"
        :page="page"
        :page-size="pageSize"
        :total="total"
        :page-count="pageCount"
        :page-sizes="PAGE_SIZES"
        @update:page="page = $event"
        @update:page-size="pageSize = $event; page = 1"
      />
    </VCard>

    <NewChatDialog v-model="createOpen" @created="onCreated" />
  </PageLayout>
</template>

<style scoped>
.num {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

.chats-card {
  overflow: hidden;
}

.chats-table :deep(tbody tr) {
  cursor: pointer;
}

.chats-table--fixed :deep(table) {
  table-layout: fixed;
}

.chats-table--fixed :deep(tbody td) {
  height: 52px;
}

.chats-table--stacked :deep(table),
.chats-table--stacked :deep(thead),
.chats-table--stacked :deep(thead tr),
.chats-table--stacked :deep(thead th),
.chats-table--stacked :deep(tbody),
.chats-table--stacked :deep(tbody tr) {
  display: block;
  width: 100%;
}

.chats-table--stacked :deep(tbody .v-data-table__td) {
  display: grid;
  align-items: center;
  width: 100%;
  min-height: 44px;
  grid-template-columns: 140px minmax(0, 1fr);
}

.chats-table--stacked :deep(tbody tr:not(:last-child)) {
  border-bottom: 2px solid var(--border);
}

.chats-table--stacked :deep(.v-data-table__td-value) {
  min-width: 0;
  display: flex;
  justify-content: flex-end;
}

.table-skeleton {
  background: transparent;
}

.two-lines {
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-width: 0;
}

.line {
  height: 18px;
  line-height: 18px;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 13px;
}

.line--main {
  font-weight: 500;
  font-size: 14px;
}

.line--sub {
  font-size: 12px;
  color: var(--text-faint);
}

.line--warn {
  color: rgb(var(--v-theme-warning));
}

.cell-num {
  font-size: 12px;
  color: var(--text);
  white-space: nowrap;
}

.cell-num--muted {
  color: var(--text-muted);
}

.chats-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 32px 16px;
}

.chats-empty__icon {
  color: var(--text-faint);
}

.chats-empty__title {
  font-size: 14px;
  color: var(--text-muted);
}
</style>
