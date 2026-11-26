<script setup lang="ts">
import { computed, onActivated, onDeactivated, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconChevronDown, IconExternalLink, IconReload } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import SectionError from '@/components/SectionError.vue'
import SectionHeader from '@/components/SectionHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import MarkdownRenderer from '@/components/markdown/renderer/MarkdownRenderer.vue'
import { fmtDateTime, fmtTime } from '@/shared/utils/date'

import { usePageDetailStore } from '../stores/page-detail.store'
import { useQueriesStore } from '../stores/queries.store'
import { STATUS_COLOR, useFetchErrorLabels } from '../labels'
import type { FetchRow } from '../api'

const { t } = useI18n()
const { fetchErrorText } = useFetchErrorLabels()
const route = useRoute()
const store = usePageDetailStore()
// The fetch routes live with the list's launch form; a page opened by a link loads them too.
const queries = useQueriesStore()

const fetchRoutes = computed(() => queries.engines?.fetch ?? [])
// A page another run is fetching right now is that run's: the backend would refuse it as busy.
const refetchBlocked = computed(() => !store.page || store.page.status === 'processing')

function attemptRoute(fetch: FetchRow): string {
  return fetch.fetch_access_id === null ? fetch.fetch_engine : `${fetch.fetch_engine} · ${fetch.fetch_access_id}`
}

/** Our own route name: it tells OUR parameter from another route's (see the watch below). */
const ROUTE_NAME = 'content-search-page'

// The page lives in KeepAlive: `onActivated` loads it on the first display and on every return.
let active = false

onActivated(() => {
  active = true
  void store.load(String(route.params.code ?? ''))
  if (!queries.engines) queries.loadEngines()
})

onDeactivated(() => { active = false })

// A page that has been left keeps its `watch`, and a run's `SEARCH@` would land here on the way
// back to the run — so only our route's parameter, and only while the page is on screen.
watch(
  () => route.params.code,
  (code) => {
    if (!active || route.name !== ROUTE_NAME || typeof code !== 'string' || !code) return
    void store.load(code)
  },
)
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="t('content_search.page.detail.title')"
      :loading="store.loading"
      back-to="/content-search/pages"
    >
      <template #actions>
        <VMenu location="bottom end" :offset="4" :disabled="refetchBlocked || store.refetching">
          <template #activator="{ props: menu }">
            <VBtn v-bind="menu" variant="text" :loading="store.refetching" :disabled="refetchBlocked">
              <template #prepend><IconReload :size="16" /></template>
              {{ t('content_search.action.refetch') }}
              <template #append><IconChevronDown :size="14" /></template>
            </VBtn>
          </template>
          <VList density="compact">
            <VListSubheader>{{ t('content_search.page.refetch.route') }}</VListSubheader>
            <VListItem @click="store.refetch(null)">
              <VListItemTitle>{{ t('content_search.page.refetch.by_settings') }}</VListItemTitle>
            </VListItem>
            <VListItem
              v-for="option in fetchRoutes"
              :key="option.code"
              :disabled="!option.ready"
              @click="store.refetch(option.code)"
            >
              <VListItemTitle>{{ option.label }}</VListItemTitle>
            </VListItem>
          </VList>
        </VMenu>
      </template>
    </PageHeader>

    <SectionError v-if="store.error" :error="store.error" />

    <template v-if="store.page">
      <VCard variant="outlined" rounded="lg" class="mb-3">
        <VCardText>
          <div v-if="store.page.title" class="page-title">{{ store.page.title }}</div>
          <div class="url-row">
            <a :href="store.page.url" target="_blank" rel="noopener noreferrer" class="url-link">
              {{ store.page.url }}
              <IconExternalLink :size="14" />
            </a>
          </div>
          <div class="meta-row">
            <StatusBadge :color="STATUS_COLOR[store.page.status]" :pulse="store.page.status === 'processing'">
              {{ t(`content_search.status.${store.page.status}`) }}
            </StatusBadge>
            <span class="meta-item">{{ store.page.host }}</span>
            <span v-if="store.page.fetched_at" class="meta-item">
              {{ t('content_search.page.field.fetched_at') }}: {{ fmtDateTime(store.page.fetched_at) }}
            </span>
            <span v-if="store.page.body_size !== null" class="meta-item">
              {{ t('content_search.page.field.size', { n: store.page.body_size.toLocaleString() }) }}
            </span>
            <span v-if="store.page.revision > 1" class="meta-item">
              {{ t('content_search.page.field.revision', { n: store.page.revision }) }}
            </span>
            <span v-if="store.page.retry_at" class="meta-item">
              {{ t('content_search.page.field.retry_at', { time: fmtTime(store.page.retry_at) }) }}
            </span>
          </div>
        </VCardText>
      </VCard>

      <VCard variant="outlined" rounded="lg" class="mb-3">
        <VCardText>
          <MarkdownRenderer v-if="store.page.body" heavy :text="store.page.body" />
          <div v-else class="no-content text-medium-emphasis">
            {{ t('content_search.page.detail.no_content') }}
          </div>
        </VCardText>
      </VCard>

      <SectionHeader :title="t('content_search.page.detail.fetches')" :count="store.page.fetches.length" />

      <VCard variant="outlined" rounded="lg">
        <VList v-if="store.page.fetches.length" lines="two">
          <template v-for="(fetch, i) in store.page.fetches" :key="fetch.id">
            <VDivider v-if="i > 0" />
            <VListItem>
              <VListItemTitle class="attempt-title">
                <span class="attempt-route">{{ attemptRoute(fetch) }}</span>
                <span v-if="fetch.retry" class="attempt-round">
                  {{ t('content_search.page.detail.retry_round', { n: fetch.retry }) }}
                </span>
                <StatusBadge v-if="!fetch.finished_at" color="accent" pulse>
                  {{ t('content_search.page.detail.in_progress') }}
                </StatusBadge>
                <StatusBadge v-else-if="fetch.error" color="error">
                  {{ fetchErrorText(fetch.error) }}
                </StatusBadge>
                <StatusBadge v-else color="success">
                  {{ t('content_search.page.detail.fetched') }}
                </StatusBadge>
              </VListItemTitle>
              <VListItemSubtitle class="attempt-time">
                {{ fmtDateTime(fetch.created_at) }}
              </VListItemSubtitle>
              <div v-if="fetch.error_text" class="attempt-reason">
                <span v-if="fetch.error_status" class="attempt-status">HTTP {{ fetch.error_status }}</span>
                {{ fetch.error_text }}
              </div>
            </VListItem>
          </template>
        </VList>
        <VCardText v-else class="text-medium-emphasis">{{ t('content_search.page.detail.no_fetches') }}</VCardText>
      </VCard>
    </template>
  </PageLayout>
</template>

<style scoped>
.page-title {
  font-size: 18px;
  font-weight: 600;
  margin-bottom: 8px;
}

.url-row {
  margin-bottom: 12px;
}

.url-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 15px;
  font-weight: 600;
  color: var(--accent);
  word-break: break-all;
}

.meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}

.meta-item {
  font-size: 13px;
  color: var(--text-muted);
  white-space: nowrap;
}

.no-content {
  padding: 24px 0;
  text-align: center;
}

.attempt-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.attempt-route {
  font-family: var(--font-mono);
  font-size: 13px;
}

.attempt-round {
  padding: 1px 8px;
  border-radius: 10px;
  background: var(--surface-hi);
  font-size: 12px;
  color: var(--text-muted);
}

.attempt-time {
  font-size: 12px;
}

.attempt-reason {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-muted);
  word-break: break-word;
}

.attempt-status {
  font-weight: 600;
  margin-right: 6px;
}
</style>
