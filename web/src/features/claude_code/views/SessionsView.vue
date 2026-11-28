<script setup lang="ts">
// Agent sessions — every Claude Code session of the installation, the most recently active first.
// A row opens the session; its settings change there.
import { computed, onActivated, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { IconPlus, IconRefresh, IconTerminal2 } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import SectionError from '@/components/SectionError.vue'
import { fmtDateTime } from '@/shared/utils/date'

import NewSessionDialog from '../components/NewSessionDialog.vue'
import { listAgentSessions, type AgentSession, type AgentSessionListItem } from '../api'

defineOptions({ inheritAttrs: false })

const { t } = useI18n()
const router = useRouter()

const items = ref<AgentSessionListItem[]>([])
const loading = ref(true)
const refreshing = ref(false)
const error = ref<unknown>(null)
const createOpen = ref(false)

const headers = computed(() => [
  { title: t('claude_code.sessions.col.title'), key: 'title' },
  { title: t('claude_code.sessions.col.cwd'), key: 'cwd' },
  { title: t('claude_code.sessions.col.model'), key: 'model', width: 150 },
  { title: t('claude_code.sessions.col.status'), key: 'status', width: 140 },
  { title: t('claude_code.sessions.col.turns'), key: 'turns', width: 90 },
  { title: t('claude_code.sessions.col.activity'), key: 'last_activity_at', width: 160 },
])

async function load({ quiet = false }: { quiet?: boolean } = {}) {
  if (!quiet) loading.value = true
  try {
    items.value = await listAgentSessions({ report: false })
    error.value = null
  } catch (e) {
    error.value = e
  } finally {
    loading.value = false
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

function open(id: number) {
  void router.push({ name: 'agents-session', params: { id } })
}

function onRowClick(_event: Event, row: { item: AgentSessionListItem }) {
  open(row.item.id)
}

function onCreated(session: AgentSession) {
  open(session.id)
}

function statusColor(item: AgentSessionListItem): string | undefined {
  if (item.status === 'error') return 'error'
  if (item.status === 'waiting') return 'warning'
  if (item.status === 'running') return 'primary'
  return undefined
}

onActivated(() => {
  void load({ quiet: items.value.length > 0 })
})
</script>

<template>
  <PageLayout>
    <PageHeader :title="t('claude_code.sessions.page.title')" :description="t('claude_code.sessions.page.description')">
      <template #actions>
        <VBtn variant="text" :disabled="refreshing" data-action="refresh" @click="refresh">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': refreshing || loading }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
        <VBtn color="primary" variant="flat" :prepend-icon="IconPlus" data-action="new-session" @click="createOpen = true">
          {{ t('claude_code.sessions.action.new') }}
        </VBtn>
      </template>
    </PageHeader>

    <VCard v-if="error" variant="outlined" rounded="lg">
      <SectionError :error="error" />
    </VCard>

    <VCard v-else variant="outlined" rounded="lg" class="sessions-card">
      <VDataTable
        :headers="headers"
        :items="items"
        :loading="loading"
        density="compact"
        hover
        hide-default-footer
        :items-per-page="-1"
        item-value="id"
        class="sessions-table"
        @click:row="onRowClick"
      >
        <template #loading>
          <VSkeletonLoader type="table-row@4" class="sessions-skeleton" />
        </template>

        <template #no-data>
          <div class="sessions-empty">
            <IconTerminal2 :size="28" class="sessions-empty__icon" />
            <div class="sessions-empty__title">{{ t('claude_code.sessions.list.empty') }}</div>
            <VBtn variant="tonal" size="small" @click="createOpen = true">
              {{ t('claude_code.sessions.action.new') }}
            </VBtn>
          </div>
        </template>

        <template #item.title="{ item }">
          <div class="two-lines" :data-session="item.id">
            <div class="line line--main">{{ item.title || t('claude_code.sessions.list.untitled') }}</div>
            <div class="line line--sub num">#{{ item.id }}</div>
          </div>
        </template>

        <template #item.cwd="{ item }">
          <span class="line num" :title="item.cwd">{{ item.cwd }}</span>
        </template>

        <template #item.model="{ item }">
          <span class="line">{{ item.model || t('claude_code.session.default_model') }}</span>
        </template>

        <template #item.status="{ item }">
          <VChip size="small" variant="tonal" :color="statusColor(item)">
            {{ t(`claude_code.status.${item.status}`) }}
          </VChip>
        </template>

        <template #item.turns="{ item }">
          <span class="num">{{ item.turns }}</span>
        </template>

        <template #item.last_activity_at="{ item }">
          <span class="num cell-num">{{ fmtDateTime(item.last_activity_at) }}</span>
        </template>
      </VDataTable>
    </VCard>

    <NewSessionDialog v-model="createOpen" @created="onCreated" />
  </PageLayout>
</template>

<style scoped>
.num {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
}

.sessions-card {
  overflow: hidden;
}

.sessions-table :deep(tbody tr) {
  cursor: pointer;
}

.sessions-skeleton {
  background: transparent;
}

.two-lines {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.line {
  display: block;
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

.cell-num {
  font-size: 12px;
  white-space: nowrap;
}

.sessions-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 32px 16px;
}

.sessions-empty__icon {
  color: var(--text-faint);
}

.sessions-empty__title {
  font-size: 14px;
  color: var(--text-muted);
}
</style>
