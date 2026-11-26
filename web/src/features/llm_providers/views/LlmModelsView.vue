<script setup lang="ts">
// The registry of language models: what the providers have, what each can do and what it costs —
// without a trip to their documentation. A row cannot be added by hand here (the sync adds it), and
// the sync button answers with its outcome at once — a provider's catalogue arrives in a second, and
// there is no reason to wait for the run on the «Jobs» screen.
import { computed, onActivated, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconCheck, IconEyeOff, IconMinus, IconRefresh, IconX } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import FilterPanel, { type AppliedFilter } from '@/components/FilterPanel.vue'
import SearchField from '@/components/SearchField.vue'
import TablePaginationBar from '@/components/TablePaginationBar.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import SectionError from '@/components/SectionError.vue'
import { errorText } from '@/api/errorText'
import { pushToast } from '@/composables/useToasts'
import { fmtDate } from '@/shared/utils/date'

import LlmModelDialog from '../components/LlmModelDialog.vue'
import {
  deleteModel,
  listModels,
  listProviders,
  syncModels,
  type LlmModel,
  type LlmProvider,
} from '../api'

defineOptions({ inheritAttrs: false })

const { t } = useI18n()

const items = ref<LlmModel[]>([])
const providers = ref<LlmProvider[]>([])
const loading = ref(true)
const syncing = ref(false)
const error = ref<unknown>(null)

const search = ref('')
const filterProvider = ref<string | null>(null)
const filterEnabled = ref<boolean | null>(null)
const filterKind = ref<'chat' | 'other' | null>(null)

const page = ref(1)
const pageSize = ref(50)

const editOpen = ref(false)
const editing = ref<LlmModel | null>(null)
const deleteOpen = ref(false)
const deleting = ref<LlmModel | null>(null)
const deleteBusy = ref(false)

const providerItems = computed(() =>
  [...new Set(items.value.map(m => m.provider))].sort().map(p => ({ title: p, value: p })),
)
const enabledItems = computed(() => [
  { title: t('llm_providers.filter.state_on'), value: true },
  { title: t('llm_providers.filter.state_off'), value: false },
])
const kindItems = computed(() => [
  { title: t('llm_providers.filter.kind_chat'), value: 'chat' },
  { title: t('llm_providers.filter.kind_other'), value: 'other' },
])

const query = computed(() => search.value.trim().toLowerCase())

const filtered = computed(() =>
  items.value
    .filter(m => !filterProvider.value || m.provider === filterProvider.value)
    .filter(m => filterEnabled.value === null || m.enabled === filterEnabled.value)
    .filter(m => {
      if (filterKind.value === 'chat') return m.supports_chat === true
      if (filterKind.value === 'other') return m.supports_chat !== true
      return true
    })
    .filter(m => !query.value || m.code.toLowerCase().includes(query.value))
    .sort((a, b) => a.provider.localeCompare(b.provider) || a.model.localeCompare(b.model)),
)

const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / pageSize.value)))
const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filtered.value.slice(start, start + pageSize.value)
})

const applied = computed<AppliedFilter[]>(() => {
  const chips: AppliedFilter[] = []
  if (query.value) chips.push({ key: 'search', label: search.value.trim() })
  if (filterProvider.value) chips.push({ key: 'provider', label: filterProvider.value })
  if (filterEnabled.value !== null) {
    chips.push({ key: 'state', label: t(filterEnabled.value ? 'llm_providers.filter.state_on' : 'llm_providers.filter.state_off') })
  }
  if (filterKind.value) {
    chips.push({ key: 'kind', label: t(filterKind.value === 'chat' ? 'llm_providers.filter.kind_chat' : 'llm_providers.filter.kind_other') })
  }
  return chips
})

const providersWithoutAccess = computed(() => providers.value.filter(p => !p.access_ready))

function onFilterChange() {
  page.value = 1
}

function removeFilter(key: string) {
  if (key === 'search') search.value = ''
  if (key === 'provider') filterProvider.value = null
  if (key === 'state') filterEnabled.value = null
  if (key === 'kind') filterKind.value = null
  page.value = 1
}

function clearAll() {
  search.value = ''
  filterProvider.value = null
  filterEnabled.value = null
  filterKind.value = null
  page.value = 1
}

// As many columns as fit without horizontal scrolling on a laptop screen: the provider and the
// release date go as a caption under the name, the three prices as one column, and editing opens by a
// click on the row instead of a column of buttons.
const headers = computed(() => [
  { title: t('llm_providers.col.model'), key: 'model', minWidth: 220 },
  { title: t('llm_providers.col.input'), key: 'input', width: 116, sortable: false },
  // Sorting by «yes / no / unknown» orders nothing, and the room for its arrow in the header is exactly
  // the pixels that were missing to fit the screen.
  { title: t('llm_providers.col.function'), key: 'supports_function', width: 72, align: 'center' as const, sortable: false },
  { title: t('llm_providers.col.structured'), key: 'supports_structured', width: 60, align: 'center' as const, sortable: false },
  { title: t('llm_providers.col.reasoning'), key: 'supports_reasoning', width: 100, align: 'center' as const, sortable: false },
  { title: t('llm_providers.col.context'), key: 'context_window', width: 76, align: 'end' as const },
  { title: t('llm_providers.col.prices'), key: 'prices', width: 170, align: 'end' as const, sortable: false },
])

type BoolColumn = 'supports_function' | 'supports_structured' | 'supports_reasoning'
const BOOL_COLUMNS: BoolColumn[] = ['supports_function', 'supports_structured', 'supports_reasoning']
const MODALITIES = ['text', 'image', 'audio', 'video'] as const

function inputs(m: LlmModel): string {
  const known = MODALITIES.filter(kind => m[`input_${kind}`] === true)
  return known.length ? known.map(kind => t(`llm_providers.modality.${kind}`)).join(', ') : '—'
}

function formatPrice(value: number | null): string {
  if (value === null) return '—'
  return value.toFixed(2)
}

function prices(m: LlmModel): string {
  return [m.price_input, m.cached_price_input, m.price_output].map(formatPrice).join(' · ')
}

function formatContext(value: number | null): string {
  if (value === null) return '—'
  return value >= 1_000_000 ? `${value / 1_000_000}M` : `${Math.round(value / 1000)}k`
}

async function load() {
  loading.value = true
  error.value = null
  try {
    const [models, known] = await Promise.all([listModels(), listProviders()])
    items.value = models
    providers.value = known
  } catch (e) {
    error.value = e
  } finally {
    loading.value = false
  }
}

// Routed screens live under the shared <KeepAlive>: onActivated fires on the first show too, so the
// load is only here — onMounted would make a second one.
onActivated(load)

async function sync() {
  syncing.value = true
  try {
    const report = await syncModels()
    for (const failure of report.errors) {
      pushToast(t('llm_providers.sync.failed', { error: failure }), 'error')
    }
    if (report.providers_synced > 0) {
      pushToast(
        t('llm_providers.sync.done', {
          total: report.models_total,
          added: report.models_added,
          updated: report.models_updated,
        }),
        'success',
      )
    }
    await load()
  } catch (e) {
    pushToast(errorText(e), 'error')
  } finally {
    syncing.value = false
  }
}

function openEdit(m: LlmModel) {
  editing.value = m
  editOpen.value = true
}

function onRowClick(_event: Event, row: { item: LlmModel }) {
  openEdit(row.item)
}

function onSaved(row: LlmModel) {
  items.value = items.value.map(m => (m.code === row.code ? row : m))
}

function openDelete(m: LlmModel) {
  editOpen.value = false
  deleting.value = m
  deleteOpen.value = true
}

async function confirmDelete() {
  if (!deleting.value) return
  deleteBusy.value = true
  try {
    await deleteModel(deleting.value.code)
    const code = deleting.value.code
    items.value = items.value.filter(m => m.code !== code)
    deleteOpen.value = false
  } catch (e) {
    pushToast(errorText(e), 'error')
  } finally {
    deleteBusy.value = false
  }
}
</script>

<template>
  <PageLayout>
    <PageHeader :title="t('llm_providers.page.title')" :description="t('llm_providers.page.description')">
      <template #actions>
        <VBtn variant="text" :disabled="loading" @click="load">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': loading }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
        <VBtn
          color="primary"
          variant="flat"
          :loading="syncing"
          :disabled="loading"
          data-action="sync"
          @click="sync"
        >
          <template #prepend><IconRefresh :size="16" /></template>
          {{ t('llm_providers.action.sync') }}
        </VBtn>
      </template>
    </PageHeader>

    <VAlert
      v-for="provider in providersWithoutAccess"
      :key="provider.name"
      type="warning"
      variant="tonal"
      class="mb-3"
    >
      {{ t('llm_providers.provider_access.missing', { name: provider.name }) }}
      <template #append>
        <VBtn variant="text" size="small" to="/integrations">
          {{ t('core_connectors.nav') }}
        </VBtn>
      </template>
    </VAlert>

    <FilterPanel :applied="applied" class="mb-3" @remove="removeFilter" @clear="clearAll">
      <SearchField
        v-model="search"
        :placeholder="t('llm_providers.filter.search')"
        density="compact"
        class="filter-search"
        @update:model-value="onFilterChange"
      />
      <VSelect
        v-model="filterProvider"
        :items="providerItems"
        :label="t('llm_providers.filter.provider')"
        variant="outlined"
        density="compact"
        hide-details
        clearable
        :chips="false"
        class="filter-select"
        @update:model-value="onFilterChange"
      />
      <VSelect
        v-model="filterEnabled"
        :items="enabledItems"
        :label="t('llm_providers.filter.state')"
        variant="outlined"
        density="compact"
        hide-details
        clearable
        :chips="false"
        class="filter-select"
        @update:model-value="onFilterChange"
      />
      <VSelect
        v-model="filterKind"
        :items="kindItems"
        :label="t('llm_providers.filter.kind')"
        variant="outlined"
        density="compact"
        hide-details
        clearable
        :chips="false"
        class="filter-select"
        @update:model-value="onFilterChange"
      />
    </FilterPanel>

    <!-- A read refusal stands in the table's place, under the filters: the screen's order does not
         depend on the answer. -->
    <VCard v-if="error" variant="outlined" rounded="lg">
      <SectionError :error="error" />
    </VCard>

    <VCard v-else variant="outlined" rounded="lg" class="models-card">
      <VDataTable
        :headers="headers"
        :items="paged"
        :items-per-page="-1"
        :loading="loading"
        density="comfortable"
        hide-default-footer
        hover
        item-value="code"
        class="models-table"
        :no-data-text="items.length ? t('llm_providers.empty_filtered') : t('llm_providers.empty')"
        @click:row="onRowClick"
      >
        <template #item.model="{ item }">
          <div class="model-cell">
            <div class="model-name font-weight-medium" :class="{ 'is-off': !item.enabled }">
              {{ item.model }}
              <VTooltip v-if="!item.enabled" :text="t('llm_providers.disabled_hint')" location="top">
                <template #activator="{ props: tip }">
                  <IconEyeOff v-bind="tip" :size="14" class="ml-1 off-icon" />
                </template>
              </VTooltip>
            </div>
            <div class="model-meta">
              {{ item.provider }}<template v-if="item.published_at"> · {{ fmtDate(item.published_at) }}</template>
            </div>
          </div>
        </template>

        <template #item.input="{ item }">
          <!-- Wraps instead of holding the row: video models have three modalities, and on one line
               they pushed the table past the screen's edge. The row is two-storey anyway because of
               the caption under the model's name. -->
          <span class="text-caption">{{ inputs(item) }}</span>
        </template>

        <template v-for="column in BOOL_COLUMNS" :key="column" #[`item.${column}`]="{ item }">
          <IconCheck v-if="item[column] === true" :size="15" class="bool-yes" />
          <IconX v-else-if="item[column] === false" :size="14" class="bool-no" />
          <IconMinus v-else :size="13" class="bool-null" />
        </template>

        <template #item.context_window="{ item }">
          <span class="mono">{{ formatContext(item.context_window) }}</span>
        </template>

        <template #item.prices="{ item }">
          <span class="mono nowrap">{{ prices(item) }}</span>
        </template>
      </VDataTable>

      <TablePaginationBar
        v-if="filtered.length > 0"
        :page="page"
        :page-size="pageSize"
        :total="filtered.length"
        :page-count="pageCount"
        :page-sizes="[50, 100, 200]"
        @update:page="page = $event"
        @update:page-size="pageSize = $event; page = 1"
      />
    </VCard>

    <LlmModelDialog v-model="editOpen" :model="editing" @saved="onSaved" @delete="openDelete" />

    <ConfirmDialog
      v-model="deleteOpen"
      :title="t('llm_providers.delete.title')"
      :text="t('llm_providers.delete.text', { code: deleting?.code ?? '' })"
      :confirm-label="t('llm_providers.action.delete')"
      :loading="deleteBusy"
      @confirm="confirmDelete"
    />
  </PageLayout>
</template>

<style scoped>
.models-card {
  overflow: hidden;
}

.model-name,
.nowrap {
  white-space: nowrap;
}

.models-table :deep(tbody tr) {
  cursor: pointer;
}

.model-cell {
  padding: 6px 0;
  line-height: 1.3;
}

.model-meta {
  font-size: 12px;
  color: var(--text-muted);
}

.mono {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text-muted);
}

.is-off {
  color: var(--text-muted);
}

.off-icon {
  color: var(--text-faint);
  vertical-align: -2px;
}

.bool-yes { color: var(--success); display: block; margin: 0 auto; }
.bool-no { color: var(--text-faint); display: block; margin: 0 auto; }
.bool-null { color: var(--border); display: block; margin: 0 auto; }
</style>
