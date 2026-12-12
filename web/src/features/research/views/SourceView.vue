<script setup lang="ts">
// A source's page, inside the shared detail frame: what the review made of the page — its status,
// score and words — and the material. The page's own life (its fetch attempts, a refetch by route)
// is web search's page, one link away.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconExternalLink, IconWorldWww } from '@tabler/icons-vue'

import DetailHead from '@/layout/components/DetailHead.vue'
import { useDetailRail } from '@/layout/detailRail'
import SectionError from '@/components/SectionError.vue'
import { type NavSection } from '@/components/SectionNav.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import type { HeadingAnchor } from '@/components/markdown/renderer/render'
import { fmtDateTime, fmtRelative } from '@/shared/utils/date'

import BodySection from '../components/BodySection.vue'
import TrashBanner from '../components/TrashBanner.vue'
import { useDetailReload } from '../composables/useDetailReload'
import { useDetailTitle } from '../composables/useDetailTitle'
import { useLiveReload } from '../composables/useLiveReload'
import { useSourceDetailStore } from '../stores/source-detail.store'
import { SOURCE_STATUS_COLOR, useFetchErrorLabels } from '../labels'

const { t, locale } = useI18n()
const { fetchErrorText } = useFetchErrorLabels()
const store = useSourceDetailStore()
const { reload } = useDetailReload(store.load)
// A page that came without a title is known by its address, as in the page's heading.
useDetailTitle(() => store.source, (source) => source.title || source.url)

// A source lies deepest of all, but one level up from it is one area — the one whose search found
// it. Further up leads that area's own button: a press takes one level off.
const parentPath = computed(() =>
  store.source ? `/research/areas/${store.source.area_code}` : '/research/researches',
)

const parentLabel = computed(() =>
  store.source ? t('research.back.area') : t('research.back.researches'),
)

const SECTION = {
  top: 'source-top',
  body: 'source-body',
} as const

const documentHeadings = ref<HeadingAnchor[]>([])

watch(() => store.source?.body, (body) => {
  if (!body) documentHeadings.value = []
})

const NAV_HEADING_MAX_LEVEL = 2

const sectionShown = computed(() => ({
  brief: !store.searching || store.briefMatches,
  body: !store.searching || store.bodyMatches,
}))

const navSections = computed<NavSection[]>(() => [
  ...(sectionShown.value.brief
    ? [{ id: SECTION.top, label: t('research.source.detail.brief') }]
    : []),
  ...(sectionShown.value.body
    ? [{ id: SECTION.body, label: t('research.source.detail.body') }]
    : []),
  ...(sectionShown.value.body
    ? documentHeadings.value
        .filter((heading) => heading.level <= NAV_HEADING_MAX_LEVEL && heading.text)
        .map((heading) => ({ id: heading.id, label: heading.text, depth: 1 }))
    : []),
])

// The exact date answers "when", the relative one "how long ago"; either alone makes one work out
// the other.
const updatedAt = computed(() => {
  const value = store.source?.updated_at
  if (!value) return ''
  const relative = fmtRelative(value)
  return relative ? `${fmtDateTime(value)} (${relative})` : fmtDateTime(value)
})

// A score without "is that a lot?" makes one recall the scale, so its band stands beside it — the
// band the table filters sources by.
const relevanceBand = computed(() => {
  const relevance = store.source?.relevance
  if (relevance == null) return 'unrated'
  if (relevance >= 8) return 'high'
  if (relevance >= 4) return 'medium'
  return 'low'
})

// The review — what a source is opened for the second time: what it was good for (`summary`) and
// what is wrong with it (`note`). The agent writes it, so here it is only read.
const review = computed(() => {
  const source = store.source
  if (!source) return []
  return [
    { label: t('research.source.detail.summary'), text: source.summary },
    { label: t('research.source.detail.note'), text: source.note },
  ].filter((field) => field.text)
})

const failure = computed(() =>
  store.source?.status === 'error' ? fetchErrorText(store.source.error) : '',
)

useLiveReload(
  ['research.source', 'research.area'],
  {
    own: () => [store.source?.code],
    parents: () => [store.source?.area_code],
  },
  reload,
)

// The rail is drawn by the shared frame — the page only fills it.
useDetailRail(() => ({
  parent: parentPath.value,
  label: parentLabel.value,
  code: store.source?.code ?? '',
  appearance: true,
  sections: store.source ? navSections.value : [],
  search: store.source
    ? {
        label: t('research.source.detail.search'),
        value: store.search,
        update: (query: string) => { store.search = query },
        summary: store.searching
          ? t('research.source.detail.found', { n: store.matchCount.toLocaleString(locale.value) })
          : '',
      }
    : undefined,
}))
</script>

<template>
  <div>
    <SectionError v-if="store.error" :error="store.error" />

    <template v-else-if="store.source">
      <DetailHead
        :id="SECTION.top"
        :code="store.source.code"
        :loading="store.loading"
        @refresh="reload"
      >
        <!-- Above the name — the area whose search found the source: the same place and the same
             answer "where am I" as the group over a research's name. -->
        <template #above>
          <RouterLink :to="parentPath" class="parent-link">
            {{ store.source.area_title }}
          </RouterLink>
        </template>

        <!-- Neither the name nor the review is edited: the source was not written here but found — a
             line of a search's results. Only a refetch of its material changes it (the table's row
             menu), so there is no editing in place anywhere here. -->
        <h1 class="src-title">{{ store.source.title || store.source.url }}</h1>

        <!-- Going to the site, or to the page web search keeps of it, is an action on the
             object: it stands in the header's row of actions, not in the card under it. -->
        <template #actions>
          <VBtn
            v-if="store.source.page_code"
            variant="text"
            :to="`/web-search/pages/${store.source.page_code}`"
          >
            <template #prepend><IconWorldWww :size="16" /></template>
            {{ t('research.source.detail.open_page') }}
          </VBtn>
          <VBtn
            v-if="store.source.url"
            variant="text"
            :href="store.source.url"
            target="_blank"
            rel="noopener noreferrer"
          >
            <template #prepend><IconExternalLink :size="16" /></template>
            {{ t('research.source.detail.open_source') }}
          </VBtn>
        </template>
      </DetailHead>

      <TrashBanner v-if="store.deleted" :text="t('research.source.trash.note')" />

      <!-- The first card answers questions about the source as a find: what was done with it (the
           status), how much it was needed (the score), where it came from and when — and only then
           the review in words. -->
      <VCard v-if="sectionShown.brief" variant="outlined" rounded="lg" class="brief-card">
        <VCardText class="src-card">
          <dl class="facts">
            <div class="fact">
              <dt class="fact__label">{{ t('research.doc.col.status') }}</dt>
              <dd class="fact__value">
                <StatusBadge :color="SOURCE_STATUS_COLOR[store.source.status]">
                  {{ t(`research.source.status.${store.source.status}`) }}
                </StatusBadge>
                <span v-if="failure" class="fact__hint">{{ failure }}</span>
              </dd>
            </div>

            <div class="fact">
              <dt class="fact__label">{{ t('research.source.detail.relevance') }}</dt>
              <dd class="fact__value">
                <span v-if="store.source.relevance != null" class="relevance">
                  {{ store.source.relevance }}
                </span>
                <span class="fact__hint">{{ t(`research.doc.relevance.${relevanceBand}`) }}</span>
              </dd>
            </div>

            <div class="fact fact--wide">
              <dt class="fact__label">{{ t('research.source.detail.url') }}</dt>
              <dd class="fact__value">
                <a
                  v-if="store.source.url"
                  :href="store.source.url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="src-url"
                >{{ store.source.url }}</a>
                <span v-else class="fact__hint">{{ t('research.source.detail.no_url') }}</span>
              </dd>
            </div>

            <div class="fact">
              <dt class="fact__label">{{ t('research.field.updated_at') }}</dt>
              <dd class="fact__value fact__value--muted">{{ updatedAt }}</dd>
            </div>
          </dl>

          <dl v-if="review.length" class="review">
            <template v-for="field in review" :key="field.label">
              <dt class="review__label">{{ field.label }}</dt>
              <dd class="review__text">{{ field.text }}</dd>
            </template>
          </dl>
        </VCardText>
      </VCard>

      <TransitionGroup name="fragment" tag="div">
        <section v-if="sectionShown.body" :key="SECTION.body" :id="SECTION.body">
          <BodySection
            :title="t('research.source.detail.body')"
            :text="store.source.body ?? ''"
            :empty="t('research.source.detail.no_body')"
            @headings="documentHeadings = $event"
          />
        </section>
      </TransitionGroup>
    </template>
  </div>
</template>

<style scoped>
.brief-card {
  margin-bottom: 16px;
}

/* The size of the other detail pages' names. Not edited in place, hence no pencil beside it. */
.src-title {
  font-size: 18px;
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1.3;
  text-wrap: pretty;
}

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

/* As much air as the text's card: the source's card is read together with it. */
.src-card {
  padding: 28px 16px;
}

/* Short answers in a two-column grid: they are read down the column of captions, not along a line
   where fields of different length drift from source to source. The address takes a row whole. */
.facts {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 24px;
}

@media (max-width: 719px) {
  .facts {
    grid-template-columns: minmax(0, 1fr);
  }
}

.fact {
  min-width: 0;
}

.fact--wide {
  grid-column: 1 / -1;
}

.fact__label {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text-faint);
  margin-bottom: 4px;
}

.fact__value {
  margin: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  font-size: 13px;
  color: var(--text);
}

.fact__value--muted {
  color: var(--text-muted);
}

/* The band beside the score — an explanation of the number, so quieter than it. */
.fact__hint {
  font-size: 12px;
  color: var(--text-faint);
}

.relevance {
  font-family: var(--font-mono);
  font-size: 14px;
  color: var(--text);
}

.src-url {
  min-width: 0;
  color: var(--text-muted);
  text-decoration: none;
  word-break: break-all;
}

.src-url:hover {
  color: rgb(var(--v-theme-primary));
}

/* The review is ruled off the short answers: there the find's properties, here words about it. */
.review {
  margin: 20px 0 0;
  padding-top: 20px;
  border-top: 1px solid var(--border);
}

.review__label {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text-faint);
  margin-bottom: 4px;
}

/* The reading zone's type, as the material under the card has: the review is read in paragraphs. */
.review__text {
  margin: 0 0 20px;
  max-width: var(--reading-measure, 92ch);
  font-family: var(--font-reading);
  font-size: var(--reading-size, 14px);
  font-weight: var(--reading-weight, 300);
  line-height: 1.7;
  color: var(--text);
  white-space: pre-wrap;
  text-wrap: pretty;
}

.review__text:last-child {
  margin-bottom: 0;
}

.fragment-enter-active {
  transition: opacity 0.22s ease, transform 0.22s ease;
}

.fragment-leave-active {
  transition: opacity 0.13s ease, transform 0.13s ease;
}

.fragment-move {
  transition: transform 0.22s ease;
}

.fragment-enter-from,
.fragment-leave-to {
  opacity: 0;
  transform: translateY(6px);
}

@media (prefers-reduced-motion: reduce) {
  .fragment-enter-active,
  .fragment-leave-active,
  .fragment-move {
    transition: none;
  }
}
</style>
