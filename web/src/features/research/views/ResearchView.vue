<script setup lang="ts">
// A research's page, inside the shared detail frame: its header, description and body, its areas,
// notes and sources. The frame's rail holds the way out, the search and the table of contents.
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconChevronRight, IconFileTypePdf, IconFolderPlus, IconFolderX } from '@tabler/icons-vue'

import DetailHead from '@/layout/components/DetailHead.vue'
import { useDetailRail } from '@/layout/detailRail'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import SectionError from '@/components/SectionError.vue'
import SectionHeader from '@/components/SectionHeader.vue'
import { type NavSection } from '@/components/SectionNav.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import type { HeadingAnchor } from '@/components/markdown/renderer/render'
import { errorText } from '@/api/errorText'
import { usePrint } from '@/composables/usePrint'
import { fmtDateTime } from '@/shared/utils/date'

import BodySection from '../components/BodySection.vue'
import DescriptionCard from '../components/DescriptionCard.vue'
import GroupLink from '../components/GroupLink.vue'
import ResearchGroupDialog from '../components/ResearchGroupDialog.vue'
import SourcesSection from '../components/SourcesSection.vue'
import TitleEditor from '../components/TitleEditor.vue'
import TrashBanner from '../components/TrashBanner.vue'
import { useDetailReload } from '../composables/useDetailReload'
import { useDetailTitle } from '../composables/useDetailTitle'
import { useLiveReload } from '../composables/useLiveReload'
import { useResearchDetailStore } from '../stores/research-detail.store'
import { setResearchGroup, UNGROUPED_CODE } from '../api'
import { NOTE_KIND_COLOR } from '../labels'

const { t, locale } = useI18n()
const router = useRouter()
const store = useResearchDetailStore()

const go = (path: string) => router.push(path)

// Above a research there is only the registry.
const PARENT_PATH = '/research/researches'

// The sections' anchors: one source for the `id` on the section and for the link in the rail —
// apart, they would give a link to nowhere. The first anchor is on the header, not on the
// description card: going to the first item of the table of contents means "back to the top", and a
// title left above the frame would read as a cut page.
const SECTION = {
  top: 'research-top',
  body: 'research-body',
  areas: 'research-areas',
  notes: 'research-notes',
  documents: 'research-documents',
} as const

// The body's headings: the markdown renderer marks them itself (sets the `id` and hands the list
// over), the page takes what is ready.
const documentHeadings = ref<HeadingAnchor[]>([])

// An empty body is not rendered at all, so no headings event comes — cleared here, or the previous
// research's outline would stay.
watch(() => store.research?.body, (body) => {
  if (!body) documentHeadings.value = []
})

// The top tier of the document's structure. The third level gives a couple dozen more lines in real
// bodies — the table of contents would no longer fit beside the text.
const NAV_HEADING_MAX_LEVEL = 2

// A section hides only under a search: without one, an empty card honestly says there is nothing,
// under a query it would lie. The description and the body are documents of the research too.
const sectionShown = computed(() => ({
  brief: !store.searching || store.briefMatches,
  body: !store.searching || store.bodyMatches,
  areas: !store.searching || store.filteredAreas.length > 0,
  notes: !store.searching || store.filteredNotes.length > 0,
  documents: !store.searching || store.filteredSources.length > 0,
}))

const navSections = computed<NavSection[]>(() => [
  ...(sectionShown.value.brief
    ? [{ id: SECTION.top, label: t('research.research.detail.brief') }]
    : []),
  ...(sectionShown.value.body
    ? [{ id: SECTION.body, label: t('research.research.detail.body') }]
    : []),
  ...(sectionShown.value.body
    ? documentHeadings.value
        .filter((heading) => heading.level <= NAV_HEADING_MAX_LEVEL && heading.text)
        .map((heading) => ({ id: heading.id, label: heading.text, depth: 1 }))
    : []),
  ...(sectionShown.value.areas
    ? [{ id: SECTION.areas, label: t('research.research.detail.areas'), count: store.filteredAreas.length }]
    : []),
  ...(sectionShown.value.notes
    ? [{ id: SECTION.notes, label: t('research.research.detail.notes'), count: store.filteredNotes.length }]
    : []),
  ...(sectionShown.value.documents
    ? [{ id: SECTION.documents, label: t('research.doc.section'), count: store.filteredSources.length }]
    : []),
])

// The description is edited in place: the editor holds the draft, the store saves. The successful
// answer closes the edit, not the sending: on a refusal the text stays typed.
const editingDescription = ref(false)

async function saveDescription(description: string) {
  if (await store.saveDescription(description)) editingDescription.value = false
}

// Leaving for another research closes the edit: an open field with the old text would outlive the
// data changing under it.
watch(() => store.research?.code, () => { editingDescription.value = false })

// Changing the group is the registry's dialog: the question is one, and a second form would drift
// from the first. The answer applies by reading the page again — the group stands on it twice.
const groupDialog = ref(false)

// Taking out of a group is reversible but unnoticed: only the group's line over the title goes. So
// it asks — with the registry's dialog, the refusal shown inside it.
const detachDialog = ref(false)
const detaching = ref(false)
const detachError = ref<string | null>(null)

async function detachGroup() {
  const research = store.research
  if (!research || detaching.value) return

  detaching.value = true
  detachError.value = null
  try {
    await setResearchGroup(research.code, null, { report: false })
    detachDialog.value = false
    reload()
  } catch (e) {
    detachError.value = errorText(e)
  } finally {
    detaching.value = false
  }
}

// "Export to PDF": the browser prints the research's print address (the document alone on a sheet)
// in a hidden frame. While the menu is closed already, its own button shows the wait.
const { printing, print } = usePrint()
const printTarget = computed(() => ({ name: 'research-print', params: { code: store.research?.code ?? '' } }))

// The group over the title is always there: an ungrouped research lies in the pseudo-group "No
// group" — an answer, not its absence, leading where its card on the groups page leads.
const shelf = computed(() => {
  const research = store.research
  if (!research) return null
  if (research.group_code) {
    return {
      code: research.group_code,
      name: research.group_name,
      icon: research.group_icon,
      color: research.group_color,
      plain: false,
    }
  }
  return {
    code: UNGROUPED_CODE,
    name: t('research.group.ungrouped.title'),
    icon: '',
    color: '',
    plain: true,
  }
})

const { reload } = useDetailReload(store.load)
useDetailTitle(() => store.research, (research) => research.title)

// Deleted for good: the address leads nowhere any more, and going back in history would return here.
function onPurged() {
  void router.replace(PARENT_PATH)
}

useLiveReload(
  ['research.research', 'research.area', 'research.note', 'research.query', 'research.source', 'research.group'],
  {
    own: () => {
      const research = store.research
      if (!research) return []
      return [
        research.code,
        ...research.areas.map((area) => area.code),
        ...research.notes.map((note) => note.code),
        ...research.queries.map((query) => query.code),
        ...store.sources.map((source) => source.code),
      ]
    },
    parents: () => [store.research?.group_code],
  },
  reload,
)

// The rail is drawn by the shared frame — the page only fills it.
useDetailRail(() => ({
  parent: PARENT_PATH,
  label: t('research.back.researches'),
  code: store.research?.code ?? '',
  appearance: true,
  sections: store.research ? navSections.value : [],
  search: store.research
    ? {
        label: t('research.research.detail.search'),
        value: store.search,
        update: (query: string) => { store.search = query },
        summary: store.searching
          ? t('research.research.detail.found', { n: store.matchCount.toLocaleString(locale.value) })
          : '',
        pending: store.deepSearching ? t('research.research.detail.searching') : '',
      }
    : undefined,
}))
</script>

<template>
  <div>
    <SectionError v-if="store.error" :error="store.error" />

    <template v-else-if="store.research">
      <!-- The group and the name are the page's heading, not a card: a frame around them would make
           the name one more block of content beside the description and the body, while it is
           written ABOVE them. Outside the TransitionGroup — the name is the research's and does not
           go when a search hides sections. -->
      <DetailHead
        :id="SECTION.top"
        :code="store.research.code"
        :loading="store.loading"
        @refresh="reload"
      >
        <template #above>
          <GroupLink v-if="shelf" v-bind="shelf" />
        </template>
        <TitleEditor
          variant="title"
          :heading="1"
          :title="store.research.title"
          :label="t('research.research.detail.title_label')"
          :saving="store.renaming"
          :readonly="store.deleted"
          @save="store.rename"
        />

        <!-- What is done with a research besides reading and editing its texts, and done rarely:
             hence a menu, not a row of buttons. No taking out of a group when there is none. -->
        <template #more>
          <VListItem :prepend-icon="IconFileTypePdf" :disabled="printing" @click="print(printTarget)">
            <VListItemTitle>{{ t('common.print.export_pdf') }}</VListItemTitle>
          </VListItem>
          <template v-if="!store.deleted">
            <VDivider class="my-1" />
            <VListItem :prepend-icon="IconFolderPlus" @click="groupDialog = true">
              <VListItemTitle>
                {{ store.research.group_code
                  ? t('research.research.action.move_group')
                  : t('research.research.action.set_group') }}
              </VListItemTitle>
            </VListItem>
            <VListItem
              v-if="store.research.group_code"
              :prepend-icon="IconFolderX"
              @click="detachDialog = true"
            >
              <VListItemTitle>{{ t('research.research.action.unset_group') }}</VListItemTitle>
            </VListItem>
          </template>
        </template>
      </DetailHead>

      <TrashBanner
        v-if="store.deleted"
        :text="t('research.research.trash.note')"
        :purge-text="t('research.research.purge.text', { title: store.research.title })"
        entity="research"
        :code="store.research.code"
        @restored="reload"
        @purged="onPurged"
      />

      <DescriptionCard
        v-if="sectionShown.brief"
        v-model:editing="editingDescription"
        :value="store.research.description"
        :label="t('research.research.detail.description_label')"
        :empty="t('research.research.detail.no_description')"
        :updated-at="store.research.updated_at"
        :saving="store.describing"
        :readonly="store.deleted"
        @save="saveDescription"
      />

      <!-- Sections come and go as the search narrows, hence a transition rather than an instant
           swap: otherwise the page jerks, and it is unclear what changed. -->
      <TransitionGroup name="fragment" tag="div">
        <section v-if="sectionShown.body" :key="SECTION.body" :id="SECTION.body">
          <BodySection
            :title="t('research.research.detail.body')"
            :text="store.research.body"
            :empty="t('research.research.detail.no_body')"
            @headings="documentHeadings = $event"
          />
        </section>

        <!-- Under a search a section without matches hides whole: an empty card saying "no areas
             yet" would lie — there are areas, just not about this. -->
        <section v-if="sectionShown.areas" :key="SECTION.areas" :id="SECTION.areas">
          <SectionHeader :title="t('research.research.detail.areas')" :count="store.filteredAreas.length" />
          <VCard v-if="store.filteredAreas.length" variant="outlined" rounded="lg" class="mb-4">
            <VList class="row-list">
              <template v-for="(a, i) in store.filteredAreas" :key="a.code">
                <VDivider v-if="i > 0" />
                <VListItem class="row-item" @click="go(`/research/areas/${a.code}`)">
                  <VListItemTitle class="row-title">{{ a.title }}</VListItemTitle>
                  <VListItemSubtitle v-if="a.description" class="row-sub">
                    {{ a.description }}
                  </VListItemSubtitle>
                  <template #append><IconChevronRight :size="18" class="row-chevron" /></template>
                </VListItem>
              </template>
            </VList>
          </VCard>
          <VCard v-else variant="outlined" rounded="lg" class="mb-4">
            <VCardText class="empty text-medium-emphasis">{{ t('research.research.detail.no_areas') }}</VCardText>
          </VCard>
        </section>

        <section v-if="sectionShown.notes" :key="SECTION.notes" :id="SECTION.notes">
          <SectionHeader :title="t('research.research.detail.notes')" :count="store.filteredNotes.length" />
          <TransitionGroup
            v-if="store.filteredNotes.length"
            name="fragment"
            tag="div"
            class="note-grid mb-4"
          >
            <VCard
              v-for="note in store.filteredNotes"
              :key="note.code"
              variant="outlined"
              rounded="lg"
              class="note-card"
              :to="`/research/notes/${note.code}`"
            >
              <header class="note-card__header">
                <h3 class="note-card__title">{{ note.title }}</h3>
                <StatusBadge :color="NOTE_KIND_COLOR[note.kind]">
                  {{ t(`research.note.kind.${note.kind}`) }}
                </StatusBadge>
              </header>
              <p class="note-card__desc">{{ note.description }}</p>
              <footer class="note-card__footer">{{ fmtDateTime(note.updated_at) }}</footer>
            </VCard>
          </TransitionGroup>
          <VCard v-else variant="outlined" rounded="lg" class="mb-4">
            <VCardText class="empty text-medium-emphasis">{{ t('research.research.detail.no_notes') }}</VCardText>
          </VCard>
        </section>

        <section v-if="sectionShown.documents" :key="SECTION.documents" :id="SECTION.documents">
          <SourcesSection
            :items="store.filteredSources"
            :loading="store.loading"
            level="research"
            :code="store.research.code"
            :readonly="store.deleted"
            @reload="reload"
          />
        </section>
      </TransitionGroup>
    </template>

    <ResearchGroupDialog v-model="groupDialog" :research="store.research" @saved="reload" />

    <ConfirmDialog
      v-model="detachDialog"
      :title="t('research.research.detach.title')"
      :confirm-label="t('research.research.action.unset_group')"
      tone="primary"
      :loading="detaching"
      @confirm="detachGroup"
    >
      {{ t('research.research.detach.text', {
        title: store.research?.title ?? '',
        group: store.research?.group_name ?? '',
      }) }}
      <VAlert v-if="detachError" type="error" variant="tonal" density="compact" class="mt-3">
        {{ detachError }}
      </VAlert>
    </ConfirmDialog>
  </div>
</template>

<style scoped>
/* Fragments come and go as the search narrows. Leaving is faster than coming: a disappearance
   answers the letter just typed, an appearance must have time to catch the eye. `fragment-move`
   moves the neighbours left, so the list converges rather than jumps. */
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

/* Exactly two columns: notes are neighbours of one level, and a varying number in a row would read
   as a varying importance. */
.note-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

@media (max-width: 719px) {
  .note-grid {
    grid-template-columns: 1fr;
  }
}

.note-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px;
}

.note-card:hover {
  background: var(--surface-hi);
}

.note-card__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.note-card__title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.35;
  color: var(--text);
  text-wrap: balance;
}

/* The description is fixed at three lines and the date pressed to the bottom: the row's neighbours
   line up both by the text and by the bottom edge, whatever the description's length. */
.note-card__desc {
  margin: 0;
  min-height: calc(1.5em * 3);
  font-size: 13px;
  line-height: 1.5;
  color: var(--text-muted);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.note-card__footer {
  margin-top: auto;
  padding-top: 10px;
  border-top: 1px solid var(--border);
  font-size: 12px;
  color: var(--text-faint);
}

.row-item {
  cursor: pointer;
  transition: background 0.12s ease;
}

.row-item:hover {
  background: var(--surface-hi);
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

.row-title {
  font-weight: 500;
}

.row-sub {
  color: var(--text-muted);
  font-size: 13px;
}

.empty {
  padding: 16px 0;
  text-align: center;
}
</style>
