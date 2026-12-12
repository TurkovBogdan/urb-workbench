<script setup lang="ts">
// An area's page, inside the shared detail frame: its description, the brief the agent filled in,
// its result (the body), its queries and sources.
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconChevronRight } from '@tabler/icons-vue'

import DetailHead from '@/layout/components/DetailHead.vue'
import { useDetailRail } from '@/layout/detailRail'
import SectionError from '@/components/SectionError.vue'
import SectionHeader from '@/components/SectionHeader.vue'
import { type NavSection } from '@/components/SectionNav.vue'
import type { HeadingAnchor } from '@/components/markdown/renderer/render'

import BodySection from '../components/BodySection.vue'
import DescriptionCard from '../components/DescriptionCard.vue'
import SourcesSection from '../components/SourcesSection.vue'
import TitleEditor from '../components/TitleEditor.vue'
import TrashBanner from '../components/TrashBanner.vue'
import { useDetailReload } from '../composables/useDetailReload'
import { useDetailTitle } from '../composables/useDetailTitle'
import { useLiveReload } from '../composables/useLiveReload'
import { useAreaDetailStore } from '../stores/area-detail.store'

const { t, locale } = useI18n()
const router = useRouter()
const store = useAreaDetailStore()

const go = (path: string) => router.push(path)

// One level up from an area is its research. Until the area arrives there is nowhere to go but the
// registry: its research's code comes with it.
const parentPath = computed(() =>
  store.area ? `/research/researches/${store.area.research_code}` : '/research/researches',
)

const parentLabel = computed(() =>
  store.area ? t('research.back.research') : t('research.back.researches'),
)

// The sections' anchors: one source for the `id` on the section and for the link in the rail. The
// first is on the header: going to the first item means "back to the top".
const SECTION = {
  top: 'area-top',
  task: 'area-task',
  body: 'area-body',
  queries: 'area-queries',
  documents: 'area-documents',
} as const

const documentHeadings = ref<HeadingAnchor[]>([])

watch(() => store.area?.body, (body) => {
  if (!body) documentHeadings.value = []
})

const NAV_HEADING_MAX_LEVEL = 2

// The area's brief: what is looked for, where the bounds are, what is expected. The agent writes it,
// so here it is only read — unlike the description above it.
const task = computed(() => {
  const area = store.area
  if (!area) return []
  return [
    { label: t('research.area.detail.objective'), text: area.objective },
    { label: t('research.area.detail.scope'), text: area.scope },
    { label: t('research.area.detail.expectations'), text: area.expectations },
  ].filter((field) => field.text)
})

// A section hides only under a search: without one, an empty card honestly says there is nothing,
// under a query it would lie.
const sectionShown = computed(() => ({
  brief: !store.searching || store.briefMatches,
  task: (!store.searching || store.taskMatches) && task.value.length > 0,
  body: !store.searching || store.bodyMatches,
  queries: !store.searching || store.filteredQueries.length > 0,
  documents: !store.searching || store.filteredSources.length > 0,
}))

const navSections = computed<NavSection[]>(() => [
  ...(sectionShown.value.brief
    ? [{ id: SECTION.top, label: t('research.area.detail.brief') }]
    : []),
  ...(sectionShown.value.task
    ? [{ id: SECTION.task, label: t('research.area.detail.task') }]
    : []),
  ...(sectionShown.value.body
    ? [{ id: SECTION.body, label: t('research.area.detail.body') }]
    : []),
  ...(sectionShown.value.body
    ? documentHeadings.value
        .filter((heading) => heading.level <= NAV_HEADING_MAX_LEVEL && heading.text)
        .map((heading) => ({ id: heading.id, label: heading.text, depth: 1 }))
    : []),
  ...(sectionShown.value.queries
    ? [{ id: SECTION.queries, label: t('research.area.detail.queries'), count: store.filteredQueries.length }]
    : []),
  ...(sectionShown.value.documents
    ? [{ id: SECTION.documents, label: t('research.doc.section'), count: store.filteredSources.length }]
    : []),
])

// The description is edited in place: the editor holds the draft, the store saves; the successful
// answer closes the edit.
const editingDescription = ref(false)

async function saveDescription(description: string) {
  if (await store.saveDescription(description)) editingDescription.value = false
}

watch(() => store.area?.code, () => { editingDescription.value = false })

const { reload } = useDetailReload(store.load)
useDetailTitle(() => store.area, (area) => area.title)

// Deleted for good: the address leads nowhere any more, and going back in history would return here.
function onPurged() {
  void router.replace(parentPath.value)
}

useLiveReload(
  ['research.area', 'research.query', 'research.source', 'research.research'],
  {
    own: () => {
      const area = store.area
      if (!area) return []
      return [
        area.code,
        ...store.queries.map((query) => query.code),
        ...store.sources.map((source) => source.code),
      ]
    },
    parents: () => [store.area?.research_code],
  },
  reload,
)

// The rail is drawn by the shared frame — the page only fills it.
useDetailRail(() => ({
  parent: parentPath.value,
  label: parentLabel.value,
  code: store.area?.code ?? '',
  appearance: true,
  sections: store.area ? navSections.value : [],
  search: store.area
    ? {
        label: t('research.area.detail.search'),
        value: store.search,
        update: (query: string) => { store.search = query },
        summary: store.searching
          ? t('research.area.detail.found', { n: store.matchCount.toLocaleString(locale.value) })
          : '',
      }
    : undefined,
}))
</script>

<template>
  <div>
    <SectionError v-if="store.error" :error="store.error" />

    <template v-else-if="store.area">
      <DetailHead
        :id="SECTION.top"
        :code="store.area.code"
        :loading="store.loading"
        @refresh="reload"
      >
        <!-- Above the name — the research the area belongs to: the place a group takes over a
             research's name, and the same answer to "where am I". -->
        <template #above>
          <RouterLink :to="parentPath" class="parent-link">
            {{ store.area.research_title }}
          </RouterLink>
        </template>
        <TitleEditor
          variant="title"
          :heading="1"
          :title="store.area.title"
          :label="t('research.area.detail.title_label')"
          :saving="store.renaming"
          :readonly="store.deleted"
          @save="store.rename"
        />
      </DetailHead>

      <TrashBanner
        v-if="store.deleted"
        :text="t('research.area.trash.note')"
        :purge-text="t('research.area.purge.text', { title: store.area.title })"
        entity="area"
        :code="store.area.code"
        @restored="reload"
        @purged="onPurged"
      />

      <!-- The description is a card of its own, as on a research: an answer in one's own words,
           apart from the brief the agent filled in under it. -->
      <DescriptionCard
        v-if="sectionShown.brief"
        v-model:editing="editingDescription"
        :value="store.area.description"
        :label="t('research.area.detail.description_label')"
        :empty="t('research.area.detail.no_description')"
        :updated-at="store.area.updated_at"
        :saving="store.describing"
        :readonly="store.deleted"
        @save="saveDescription"
      />

      <TransitionGroup name="fragment" tag="div">
        <!-- The brief is edited by the agent, not the person: the card is read only. -->
        <section v-if="sectionShown.task" :key="SECTION.task" :id="SECTION.task">
          <SectionHeader :title="t('research.area.detail.task')" />
          <VCard variant="outlined" rounded="lg" class="mb-4">
            <VCardText class="task-card">
              <dl class="task-fields">
                <template v-for="field in task" :key="field.label">
                  <dt class="task-label">{{ field.label }}</dt>
                  <dd class="task-text">{{ field.text }}</dd>
                </template>
              </dl>
            </VCardText>
          </VCard>
        </section>

        <section v-if="sectionShown.body" :key="SECTION.body" :id="SECTION.body">
          <BodySection
            :title="t('research.area.detail.body')"
            :text="store.area.body"
            :empty="t('research.area.detail.no_body')"
            @headings="documentHeadings = $event"
          />
        </section>

        <section v-if="sectionShown.queries" :key="SECTION.queries" :id="SECTION.queries">
          <SectionHeader
            :title="t('research.area.detail.queries')"
            :count="store.filteredQueries.length"
          />
          <VCard v-if="store.filteredQueries.length" variant="outlined" rounded="lg" class="mb-4">
            <VList class="row-list">
              <template v-for="(q, i) in store.filteredQueries" :key="q.code">
                <VDivider v-if="i > 0" />
                <VListItem class="row-item" @click="go(`/research/queries/${q.code}`)">
                  <VListItemTitle class="row-title">{{ q.query }}</VListItemTitle>
                  <template #append><IconChevronRight :size="18" class="row-chevron" /></template>
                </VListItem>
              </template>
            </VList>
          </VCard>
          <VCard v-else variant="outlined" rounded="lg" class="mb-4">
            <VCardText class="empty text-medium-emphasis">
              {{ t('research.area.detail.no_queries') }}
            </VCardText>
          </VCard>
        </section>

        <section v-if="sectionShown.documents" :key="SECTION.documents" :id="SECTION.documents">
          <SourcesSection
            :items="store.filteredSources"
            :loading="store.loading"
            level="area"
            :code="store.area.code"
            :readonly="store.deleted"
            @reload="reload"
          />
        </section>
      </TransitionGroup>
    </template>
  </div>
</template>

<style scoped>
/* The metrics and muted tone of the group over a research's name: the line above a title means
   the same on both pages, and different it would read as different. */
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

/* The brief is a read like the main text, so it gets as much air. */
.task-card {
  padding: 28px 16px;
}

.task-fields {
  margin: 0;
}

.task-label {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--text-faint);
  margin-bottom: 4px;
}

/* The reading zone's type, as the description and the main text have: the brief is read in
   paragraphs, not glanced at as a field's caption. */
.task-text {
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

.task-text:last-child {
  margin-bottom: 0;
}

.row-item {
  cursor: pointer;
  transition: background 0.12s ease;
}

.row-item:hover {
  background: var(--surface-hi);
}

.row-title {
  font-weight: 500;
}

.row-chevron {
  color: var(--text-faint);
  flex: none;
  transition: color 0.12s ease, transform 0.12s ease;
}

.row-item:hover .row-chevron {
  color: rgb(var(--v-theme-primary));
  transform: translateX(2px);
}

.empty {
  padding: 16px 0;
  text-align: center;
}

/* Sections come and go as the search narrows — the same values as on a research. */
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
