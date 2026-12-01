<script setup lang="ts">
import { computed, onActivated, onDeactivated, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconReload } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import SectionError from '@/components/SectionError.vue'
import SectionHeader from '@/components/SectionHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { fmtDateTime, fmtRelative } from '@/shared/utils/date'

import PagesRefetchDialog from '../components/PagesRefetchDialog.vue'
import { useSearchDetailStore } from '../stores/search-detail.store'
import { useSearchesStore } from '../stores/searches.store'
import { STATUS_COLOR, useFetchErrorLabels } from '../labels'
import { pagePath } from '../paths'
import type { ResultRow } from '../api'

const { t, locale } = useI18n()
const { fetchErrorText } = useFetchErrorLabels()
const route = useRoute()
const router = useRouter()
const store = useSearchDetailStore()
// The names of the engines live with the list's launch form; a page opened by a link loads them too.
const searches = useSearchesStore()

const finished = computed(() => store.search?.status === 'done' || store.search?.status === 'error')
const refetchOpen = ref(false)
// What «fetch again what did not come» would take: a page waiting for a retry or closed in error.
const hasUnfetched = computed(() =>
  store.results.some((result) => result.page_status === 'pending' || result.page_status === 'error'),
)

function failureShown(result: ResultRow): boolean {
  return !!result.page_last_error && (result.page_status === 'error' || !!result.page_retry_at)
}

function reloadRun() {
  if (store.search) void store.load(store.search.code)
}

function engineLabel(code: string): string {
  return searches.engines?.search.find((option) => option.code === code)?.label ?? code
}

function routeLabel(code: string | null): string {
  if (!code) return t('web_search.search.field.fetch_by_settings')
  return searches.engines?.fetch.find((option) => option.code === code)?.label ?? code
}

function resultTitle(result: ResultRow): string {
  return result.page_title || result.page_url
}

// Every score keeps two places, so the scores down the results line up; the separator is the
// interface language's.
function scoreText(score: number): string {
  return score.toLocaleString(locale.value, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const paramsText = computed(() => {
  const params = store.search?.params
  return params && Object.keys(params).length ? JSON.stringify(params, null, 2) : null
})

function openPage(code: string) {
  router.push(pagePath(code))
}

/** Our own route name: it tells OUR parameter from another route's (see the watch below). */
const ROUTE_NAME = 'web-search-search'

// The page lives in KeepAlive: `onActivated` loads the run on the first display and on every
// return — with no change feed, coming back is how a finished run shows its results.
let active = false

onActivated(() => {
  active = true
  void store.load(String(route.params.code ?? ''))
  if (!searches.engines) searches.loadEngines()
})

onDeactivated(() => { active = false })

// From run to run while the page is on screen there is no activation. A page that has been left
// keeps its `watch`, and the code of the page opened from a result lands here — a `WEB_PAGE@` the
// runs API refuses as a foreign prefix: so the route name is checked as well.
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
      :title="t('web_search.search.detail.title')"
      :loading="store.loading"
      back-to="/web-search/searches"
    >
      <template #actions>
        <VBtn variant="text" :disabled="!hasUnfetched" @click="refetchOpen = true">
          <template #prepend><IconReload :size="16" /></template>
          {{ t('web_search.action.refetch_unfetched') }}
        </VBtn>
      </template>
    </PageHeader>

    <PagesRefetchDialog v-if="store.search" v-model="refetchOpen" :code="store.search.code" @done="reloadRun" />

    <SectionError v-if="store.error" :error="store.error" />

    <template v-if="store.search">
      <VCard variant="outlined" rounded="lg" class="mb-3">
        <VCardText>
          <div class="request-text">{{ store.search.query }}</div>
          <div class="meta-row">
            <StatusBadge :color="STATUS_COLOR[store.search.status]" :pulse="store.search.status === 'processing'">
              {{ t(`web_search.status.${store.search.status}`) }}
            </StatusBadge>
            <span class="meta-item">
              {{ t('web_search.search.field.search_engine') }}: <b>{{ engineLabel(store.search.search_engine) }}</b>
            </span>
            <span class="meta-item">
              {{ t('web_search.search.field.fetch_route') }}: <b>{{ routeLabel(store.search.fetch_route) }}</b>
            </span>
            <span class="meta-item">
              {{ t('web_search.search.field.created_at') }}: {{ fmtDateTime(store.search.created_at) }}
            </span>
            <span v-if="finished" class="meta-item">
              {{ t('web_search.search.field.finished_at') }}: {{ fmtDateTime(store.search.status_at) }}
            </span>
          </div>
          <VAlert
            v-if="store.search.status === 'error' && store.search.error_text"
            type="error"
            variant="tonal"
            density="compact"
            class="mt-3"
          >
            <span v-if="store.search.error_status" class="error-status">HTTP {{ store.search.error_status }}</span>
            {{ store.search.error_text }}
          </VAlert>
          <pre v-if="paramsText" class="params">{{ paramsText }}</pre>
        </VCardText>
      </VCard>

      <SectionHeader :title="t('web_search.search.detail.results')" :count="store.results.length" />

      <VCard v-if="store.results.length" variant="outlined" rounded="lg">
        <VList lines="two" class="result-list">
          <template v-for="(result, i) in store.results" :key="result.page_code">
            <VDivider v-if="i > 0" />
            <VListItem class="result-item" @click="openPage(result.page_code)">
              <template #prepend>
                <span class="rank">{{ result.rank }}</span>
              </template>
              <VListItemTitle class="result-title">{{ resultTitle(result) }}</VListItemTitle>
              <VListItemSubtitle class="result-url">{{ result.page_url }}</VListItemSubtitle>
              <div v-if="result.summary" class="result-snippet">{{ result.summary }}</div>
              <div v-if="failureShown(result)" class="result-reason">
                {{ fetchErrorText(result.page_last_error) }}
                <template v-if="result.page_retry_at">
                  · {{ t('web_search.page.list.retry_in', { when: fmtRelative(result.page_retry_at) }) }}
                </template>
              </div>
              <template #append>
                <div class="result-append">
                  <StatusBadge :color="STATUS_COLOR[result.page_status]">
                    {{ t(`web_search.status.${result.page_status}`) }}
                  </StatusBadge>
                  <span v-if="result.score != null" class="score">{{ scoreText(result.score) }}</span>
                </div>
              </template>
            </VListItem>
          </template>
        </VList>
      </VCard>

      <VCard v-else variant="outlined" rounded="lg">
        <VCardText class="text-medium-emphasis">{{ t('web_search.search.detail.no_results') }}</VCardText>
      </VCard>
    </template>
  </PageLayout>
</template>

<style scoped>
.request-text {
  font-size: 16px;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 12px;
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

.error-status {
  font-weight: 600;
  margin-right: 6px;
}

.params {
  margin-top: 14px;
  padding: 10px 12px;
  background: var(--surface-hi);
  border: 1px solid var(--border-soft);
  border-radius: 6px;
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text-muted);
  overflow-x: auto;
}

.result-item {
  cursor: pointer;
}

.rank {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--surface-hi);
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  margin-right: 6px;
}

.result-title {
  font-weight: 500;
}

.result-url {
  color: var(--accent);
  font-size: 12px;
}

.result-snippet {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.result-reason {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-faint);
}

.result-append {
  display: flex;
  align-items: center;
  gap: 10px;
}

.score {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text-faint);
}
</style>
