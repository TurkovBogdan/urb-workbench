<script setup lang="ts">
// A query's page, inside the shared detail frame: the search an area ran and the sources it found.
// The run itself — its engine, ranks and pages — is web search's page, one link away.
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconExternalLink, IconSearch } from '@tabler/icons-vue'

import DetailHead from '@/layout/components/DetailHead.vue'
import { useDetailRail } from '@/layout/detailRail'
import SectionError from '@/components/SectionError.vue'
import SectionHeader from '@/components/SectionHeader.vue'
import StatusBadge from '@/components/StatusBadge.vue'

import TrashBanner from '../components/TrashBanner.vue'
import { useDetailReload } from '../composables/useDetailReload'
import { useDetailTitle } from '../composables/useDetailTitle'
import { useLiveReload } from '../composables/useLiveReload'
import { useQueryDetailStore } from '../stores/query-detail.store'
import { SOURCE_STATUS_COLOR } from '../labels'

const { t } = useI18n()
const router = useRouter()
const store = useQueryDetailStore()
const { reload } = useDetailReload(store.load)
// A query's name is the query itself, as in the page's heading.
useDetailTitle(() => store.query, (query) => query.query)

// A query belongs to an area: one level up is the area. Above it lies the research, but its own
// button leads there — the way up is walked one level per press.
const parentPath = computed(() =>
  store.query ? `/research/areas/${store.query.area_code}` : '/research/researches',
)

const parentLabel = computed(() =>
  store.query ? t('research.back.area') : t('research.back.researches'),
)

function openSource(code: string) {
  router.push(`/research/sources/${code}`)
}

// Deleted for good: the address leads nowhere any more, and going back in history would return here.
function onPurged() {
  void router.replace(parentPath.value)
}

useLiveReload(
  ['research.query', 'research.source', 'research.area'],
  {
    own: () => (store.query ? [store.query.code, ...store.documents.map((doc) => doc.code)] : []),
    parents: () => [store.query?.area_code],
  },
  reload,
)

// The rail is drawn by the shared frame — the page only fills it. Neither a search nor a table of
// contents: the page has one section, and there is nothing to search in a list of links.
useDetailRail(() => ({
  parent: parentPath.value,
  label: parentLabel.value,
  code: store.query?.code ?? '',
}))
</script>

<template>
  <div>
    <SectionError v-if="store.error" :error="store.error" />

    <template v-else-if="store.query">
      <!-- A query's name is the query itself: it has no other, and in a card it would read as an
           attachment rather than the page's heading. -->
      <DetailHead :code="store.query.code" :loading="store.loading" @refresh="reload">
        <template #above>
          <RouterLink :to="parentPath" class="parent-link">{{ store.query.area_title }}</RouterLink>
        </template>
        <h1 class="query-text">{{ store.query.query }}</h1>

        <template v-if="store.query.search_code" #actions>
          <VBtn variant="text" :to="`/web-search/searches/${store.query.search_code}`">
            <template #prepend><IconSearch :size="16" /></template>
            {{ t('research.query.detail.open_run') }}
          </VBtn>
        </template>
      </DetailHead>

      <TrashBanner
        v-if="store.deleted"
        :text="t('research.query.trash.note')"
        :purge-text="t('research.query.purge.text', { query: store.query.query })"
        entity="query"
        :code="store.query.code"
        @restored="reload"
        @purged="onPurged"
      />

      <SectionHeader :title="t('research.query.detail.sources')" :count="store.documents.length" />

      <VCard v-if="store.documents.length" variant="outlined" rounded="lg">
        <VList lines="two" class="doc-list">
          <template v-for="(d, i) in store.documents" :key="d.code">
            <VDivider v-if="i > 0" />
            <VListItem
              class="doc-item"
              :class="{ 'doc-item--dim': d.status !== 'kept' }"
              @click="openSource(d.code)"
            >
              <VListItemTitle class="doc-title">{{ d.title || d.url }}</VListItemTitle>
              <VListItemSubtitle class="doc-url">{{ d.url }}</VListItemSubtitle>
              <div v-if="d.summary" class="doc-summary">{{ d.summary }}</div>
              <template #append>
                <div class="doc-append">
                  <StatusBadge :color="SOURCE_STATUS_COLOR[d.status]">
                    {{ t(`research.source.status.${d.status}`) }}
                  </StatusBadge>
                  <span v-if="d.relevance != null" class="relevance">{{ d.relevance }}</span>
                  <VBtn
                    v-if="d.url"
                    :href="d.url"
                    target="_blank"
                    rel="noopener noreferrer"
                    icon
                    variant="text"
                    size="small"
                    :title="t('research.source.detail.open_source')"
                    @click.stop
                  >
                    <IconExternalLink :size="16" />
                  </VBtn>
                </div>
              </template>
            </VListItem>
          </template>
        </VList>
      </VCard>

      <VCard v-else variant="outlined" rounded="lg">
        <VCardText class="empty text-medium-emphasis">
          {{ t('research.query.detail.no_sources') }}
        </VCardText>
      </VCard>
    </template>
  </div>
</template>

<style scoped>
.parent-link {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  font-size: 12px;
  color: var(--text-muted);
  text-decoration: none;
  transition: color 0.14s ease;
}

.parent-link:hover {
  color: var(--text);
}

.query-text {
  font-size: 18px;
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1.3;
  text-wrap: pretty;
}

.doc-item {
  cursor: pointer;
  transition: background 0.12s ease;
}

.doc-item:hover {
  background: var(--surface-hi);
}

/* A source not kept is muted: the query's worth is in what it brought that was kept. */
.doc-item--dim {
  opacity: 0.65;
}

.doc-title {
  font-weight: 500;
}

.doc-url {
  color: var(--text-faint);
  font-size: 12px;
  word-break: break-all;
}

.doc-summary {
  margin-top: 4px;
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.5;
}

.doc-append {
  display: flex;
  align-items: center;
  gap: 10px;
  align-self: center;
}

.relevance {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text-faint);
}

.empty {
  padding: 16px 0;
  text-align: center;
}
</style>
