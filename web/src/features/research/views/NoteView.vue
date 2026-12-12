<script setup lang="ts">
// A note's page, inside the shared detail frame: its kind and title, its description and body.
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

import DetailHead from '@/layout/components/DetailHead.vue'
import { useDetailRail } from '@/layout/detailRail'
import SectionError from '@/components/SectionError.vue'
import { type NavSection } from '@/components/SectionNav.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import type { HeadingAnchor } from '@/components/markdown/renderer/render'

import BodySection from '../components/BodySection.vue'
import DescriptionCard from '../components/DescriptionCard.vue'
import TitleEditor from '../components/TitleEditor.vue'
import TrashBanner from '../components/TrashBanner.vue'
import { useDetailReload } from '../composables/useDetailReload'
import { useDetailTitle } from '../composables/useDetailTitle'
import { useLiveReload } from '../composables/useLiveReload'
import { useNoteDetailStore } from '../stores/note-detail.store'
import { NOTE_KIND_COLOR } from '../labels'

const { t, locale } = useI18n()
const router = useRouter()
const store = useNoteDetailStore()
const { reload } = useDetailReload(store.load)
useDetailTitle(() => store.note, (note) => note.title)

// A note belongs to its research only — it has no area, so the level up is always one.
const parentPath = computed(() =>
  store.note ? `/research/researches/${store.note.research_code}` : '/research/researches',
)

const parentLabel = computed(() =>
  store.note ? t('research.back.research') : t('research.back.researches'),
)

const SECTION = {
  top: 'note-top',
  body: 'note-body',
} as const

const documentHeadings = ref<HeadingAnchor[]>([])

watch(() => store.note?.body, (body) => {
  if (!body) documentHeadings.value = []
})

const NAV_HEADING_MAX_LEVEL = 2

const sectionShown = computed(() => ({
  brief: !store.searching || store.briefMatches,
  body: !store.searching || store.bodyMatches,
}))

const navSections = computed<NavSection[]>(() => [
  ...(sectionShown.value.brief
    ? [{ id: SECTION.top, label: t('research.note.detail.brief') }]
    : []),
  ...(sectionShown.value.body
    ? [{ id: SECTION.body, label: t('research.note.detail.body') }]
    : []),
  ...(sectionShown.value.body
    ? documentHeadings.value
        .filter((heading) => heading.level <= NAV_HEADING_MAX_LEVEL && heading.text)
        .map((heading) => ({ id: heading.id, label: heading.text, depth: 1 }))
    : []),
])

const editingDescription = ref(false)

async function saveDescription(description: string) {
  if (await store.saveDescription(description)) editingDescription.value = false
}

watch(() => store.note?.code, () => { editingDescription.value = false })

// Deleted for good: the address leads nowhere any more, and going back in history would return here.
function onPurged() {
  void router.replace(parentPath.value)
}

useLiveReload(
  ['research.note', 'research.research'],
  {
    own: () => [store.note?.code],
    parents: () => [store.note?.research_code],
  },
  reload,
)

// The rail is drawn by the shared frame — the page only fills it.
useDetailRail(() => ({
  parent: parentPath.value,
  label: parentLabel.value,
  code: store.note?.code ?? '',
  appearance: true,
  sections: store.note ? navSections.value : [],
  search: store.note
    ? {
        label: t('research.note.detail.search'),
        value: store.search,
        update: (query: string) => { store.search = query },
        summary: store.searching
          ? t('research.note.detail.found', { n: store.matchCount.toLocaleString(locale.value) })
          : '',
      }
    : undefined,
}))
</script>

<template>
  <div>
    <SectionError v-if="store.error" :error="store.error" />

    <template v-else-if="store.note">
      <DetailHead
        :id="SECTION.top"
        :code="store.note.code"
        :loading="store.loading"
        @refresh="reload"
      >
        <!-- Above the name — the research the note belongs to: the same place and the same answer
             "where am I" as the group over a research's name. -->
        <template #above>
          <RouterLink :to="parentPath" class="parent-link">
            {{ store.note.research_title }}
          </RouterLink>
        </template>
        <!-- The kind stands IN the name's line: it is a property of the note itself, like its title,
             not the place where it lies. -->
        <div class="note-title">
          <StatusBadge :color="NOTE_KIND_COLOR[store.note.kind]">
            {{ t(`research.note.kind.${store.note.kind}`) }}
          </StatusBadge>
          <TitleEditor
            variant="title"
            :heading="1"
            :title="store.note.title"
            :label="t('research.note.detail.title_label')"
            :saving="store.renaming"
            :readonly="store.deleted"
            @save="store.rename"
          />
        </div>
      </DetailHead>

      <TrashBanner
        v-if="store.deleted"
        :text="t('research.note.trash.note')"
        :purge-text="t('research.note.purge.text', { title: store.note.title })"
        entity="note"
        :code="store.note.code"
        @restored="reload"
        @purged="onPurged"
      />

      <DescriptionCard
        v-if="sectionShown.brief"
        v-model:editing="editingDescription"
        :value="store.note.description"
        :label="t('research.note.detail.description_label')"
        :empty="t('research.note.detail.no_description')"
        :updated-at="store.note.updated_at"
        :saving="store.describing"
        :readonly="store.deleted"
        @save="saveDescription"
      />

      <TransitionGroup name="fragment" tag="div">
        <section v-if="sectionShown.body" :key="SECTION.body" :id="SECTION.body">
          <BodySection
            :title="t('research.note.detail.body')"
            :text="store.note.body"
            :empty="t('research.note.detail.no_body')"
            @headings="documentHeadings = $event"
          />
        </section>
      </TransitionGroup>
    </template>
  </div>
</template>

<style scoped>
/* The badge and the name are one line: the name is edited in place, so the line needs its top edge
   at the badge's centre and the rest of the width for the name. */
.note-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.note-title > :last-child {
  min-width: 0;
  flex: 1;
}

.parent-link {
  min-width: 0;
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
