<script setup lang="ts">
// The list of researches — shared by the registry and a group's page. The data and the pages come
// from the shared store: both pages show one list, differing only in whether the store holds a
// `groupCode`.
//
// Two layouts — a table and tiles by group — that differ EXACTLY in drawing the rows: the content,
// the actions, the pages and the dialogs are shared. Hence the layout is chosen inside one
// component rather than one component per layout: two would mean two lists drifting apart at the
// first new action. The filters are the page's and stand above the list in their own panel.
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

import ConfirmDialog from '@/components/ConfirmDialog.vue'
import TablePaginationBar from '@/components/TablePaginationBar.vue'
import { errorText } from '@/api/errorText'
import { fmtDateTime, fmtRelative } from '@/shared/utils/date'

import GroupHeading from './GroupHeading.vue'
import ResearchShelfMark from './ResearchShelfMark.vue'
import ResearchCard from './ResearchCard.vue'
import ResearchGroupDialog from './ResearchGroupDialog.vue'
import ResearchRenameDialog from './ResearchRenameDialog.vue'
import ResearchDeleteDialog from './ResearchDeleteDialog.vue'
import ResearchRowActions from './ResearchRowActions.vue'
import { useGroupsStore } from '../stores/groups.store'
import { useResearchesStore } from '../stores/researches.store'
import {
  purgeEntity,
  resolveResearchSortBy,
  restoreEntity,
  setResearchGroup,
  type ResearchListRow,
  type SortDir,
} from '../api'

const props = defineProps<{ emptyText?: string }>()

const { t, locale } = useI18n()
const router = useRouter()
const store = useResearchesStore()
const groupsStore = useGroupsStore()

/** A research's count — its sources run to thousands — grouped by the interface language. */
function countText(count: number): string {
  return count.toLocaleString(locale.value)
}

// Only the registry can be laid out by group: on a group's page every tile is that group's, and a
// section would repeat the page's title. There the same tiles go in one stream.
const tiled = computed(() => store.view === 'grouped')
const sectioned = computed(() => tiled.value && store.groupCode === null)
const emptyText = computed(() => props.emptyText ?? t('research.research.list.empty'))

// The headers sort, and the order is the backend's: a column's key is a key of its white list
// (`RESEARCH_SORT_FIELDS`), not a row field. The tiles do not use it — there the order is the sort
// picker's in the filter panel.
//
// The free width goes to the title: the other columns are numbers and dates with nothing to add.
// With a fixed layout (`table-layout: fixed`, see the styles) `width: 100%` on one column means
// "the whole rest here".
const GREEDY_COLUMN_WIDTH = '100%'

// Below this the title with its description gets cramped. The lower bound is held by the whole
// table (its `min-width` below), not the column: the greedy column gives its room away first.
const TITLE_MIN_WIDTH = 340

// A computed list: the captions follow a language switch.
const headers = computed(() => [
  { title: '', key: 'actions', sortable: false, width: 52 },
  { title: t('research.research.col.research'), key: 'title', sortable: true, width: GREEDY_COLUMN_WIDTH },
  { title: t('research.research.col.areas'), key: 'area_count', sortable: true, width: 96 },
  { title: t('research.research.col.queries'), key: 'query_count', sortable: true, width: 104 },
  { title: t('research.research.col.sources'), key: 'document_count', sortable: true, width: 150 },
  { title: t('research.research.col.updated_at'), key: 'updated_at', sortable: true, width: 170 },
  { title: t('research.research.col.created_at'), key: 'created_at', sortable: true, width: 170 },
])

// Narrower than this the table does not shrink but scrolls: the sum of the declared columns, the
// greedy one counted at its bound — computed from the headers so a new column cannot be forgotten.
const tableMinWidth = computed(() => `${headers.value.reduce(
  (sum, header) => sum + (typeof header.width === 'number' ? header.width : TITLE_MIN_WIDTH),
  0,
)}px`)

interface SortItem { key: string; order: SortDir }

const tableSortBy = computed(() => [{ key: store.sortBy, order: store.sortDir }])

function onUpdateSortBy(value: SortItem[]) {
  const first = value[0]
  if (!first) return
  store.sortBy = resolveResearchSortBy(first.key)
  store.sortDir = first.order
  store.resetPage()
  store.load()
}

// One segment for both codes: `RESEARCH@` opens the research, `RESEARCH_GROUP@` the group's list.
const researchesPath = (code: string) => `/research/researches/${code}`

function openResearch(_: unknown, row: { item: ResearchListRow }) {
  router.push(researchesPath(row.item.code))
}

function openCode(code: string) {
  router.push(researchesPath(code))
}

// A group's mark narrows the list to that group — by the same filter as the pick in the panel: it
// lands among the applied filters, is cleared from there and adds up with the query typed.
function filterByShelf(code: string) {
  store.groupFilter = code
  store.resetPage()
  store.load()
}

// ── Group sections ────────────────────────────────────────────────────────────
// The order of the sections is the panel's: a group stands where its first research met in the
// sorted list — the sections are ordered by the same field as the list. Inside a section the order
// is its own and always one: the freshest first. The SAME page of results is laid out: a section
// means "these researches on this page", not the whole group.
interface ResearchSection {
  /** An empty string — the ungrouped: the pseudo-group has no code. */
  code: string
  title: string
  icon: string
  color: string
  items: ResearchListRow[]
}

const byUpdatedAtDesc = (a: ResearchListRow, b: ResearchListRow) =>
  b.updated_at.localeCompare(a.updated_at)

const sections = computed<ResearchSection[]>(() => {
  const byGroup = new Map<string, ResearchSection>()
  for (const item of store.items) {
    const code = item.group_code ?? ''
    let section = byGroup.get(code)
    if (!section) {
      section = {
        code,
        title: code ? item.group_name : t('research.group.ungrouped.title'),
        icon: item.group_icon,
        color: item.group_color,
        items: [],
      }
      byGroup.set(code, section)
    }
    section.items.push(item)
  }
  for (const section of byGroup.values()) section.items.sort(byUpdatedAtDesc)
  return [...byGroup.values()]
})

function onPageChange(page: number) {
  store.page = page
  store.load()
}

function onPageSizeChange(size: number) {
  store.pageSize = size
  store.resetPage()
  store.load()
}

// ── Row menus ─────────────────────────────────────────────────────────────────
// A row's menu opens from its "⋯" and on a right click anywhere on the row. The list keeps only
// whose is open, to mark that row.
const openMenu = ref<string | null>(null)
const menus = new Map<string, InstanceType<typeof ResearchRowActions>>()

function bindMenu(code: string, menu: unknown) {
  if (menu) menus.set(code, menu as InstanceType<typeof ResearchRowActions>)
  else menus.delete(code)
}

function setMenu(code: string, open: boolean) {
  if (open) openMenu.value = code
  else if (openMenu.value === code) openMenu.value = null
}

function onRowContextMenu(event: MouseEvent, row: { item: ResearchListRow }) {
  menus.get(row.item.code)?.openAt(event)
}

function rowProps({ item }: { item: ResearchListRow }) {
  return {
    class: {
      'researches__row--deleted': Boolean(item.deleted_at),
      'researches__row--menu': openMenu.value === item.code,
    },
  }
}

// ── Rename, group, trash ──────────────────────────────────────────────────────
// The row a dialog is open over. The row itself, not its code: the dialogs need the title and the
// counters, and reading again what is on screen already is pointless.
const renameTarget = ref<ResearchListRow | null>(null)
const renameDialog = ref(false)
const groupTarget = ref<ResearchListRow | null>(null)
const groupDialog = ref(false)
const deleteTarget = ref<ResearchListRow | null>(null)
const deleteDialog = ref(false)
const detachTarget = ref<ResearchListRow | null>(null)
const detachDialog = ref(false)
const detaching = ref(false)
// The refusal is shown in the dialog itself, next to the button: a toast would take the message out
// of sight, and the open dialog shows that the group is still there.
const detachError = ref<string | null>(null)
const purgeTarget = ref<ResearchListRow | null>(null)
const purgeDialog = ref(false)
const purging = ref(false)
const purgeError = ref<string | null>(null)

function openRenameDialog(research: ResearchListRow) {
  renameTarget.value = research
  renameDialog.value = true
}

function openGroupDialog(research: ResearchListRow) {
  groupTarget.value = research
  groupDialog.value = true
}

function openDeleteDialog(research: ResearchListRow) {
  deleteTarget.value = research
  deleteDialog.value = true
}

// Taking out of a group is reversible but unnoticed: the row just leaves the group, and someone who
// missed the neighbouring item learns it only by noticing the loss. So it asks.
function openDetachDialog(research: ResearchListRow) {
  detachTarget.value = research
  detachError.value = null
  detachDialog.value = true
}

function openPurgeDialog(research: ResearchListRow) {
  purgeTarget.value = research
  purgeError.value = null
  purgeDialog.value = true
}

async function detach() {
  const research = detachTarget.value
  if (!research || detaching.value) return
  detaching.value = true
  detachError.value = null
  try {
    await setResearchGroup(research.code, null, { report: false })
    detachDialog.value = false
    afterChange()
  } catch (e) {
    detachError.value = errorText(e)
  } finally {
    detaching.value = false
  }
}

// Restoring has no dialog of its own: it is reversible, and a confirmation would ask about nothing.
// A refusal is the client's toast; the list is read anyway.
async function restore(research: ResearchListRow) {
  try {
    await restoreEntity('research', research.code)
  } catch {
    // The toast has said it.
  }
  afterChange()
}

async function purge() {
  const research = purgeTarget.value
  if (!research || purging.value) return
  purging.value = true
  purgeError.value = null
  try {
    await purgeEntity('research', research.code, { report: false })
    purgeDialog.value = false
    afterChange()
  } catch (e) {
    purgeError.value = errorText(e)
  } finally {
    purging.value = false
  }
}

// The groups hold a count of researches, so their list goes stale together with the rows.
function afterChange() {
  store.load()
  if (groupsStore.items.length) groupsStore.load()
}
</script>

<template>
  <div class="researches">
    <!-- TILES. The grid lies on the page's canvas: a tile is its own frame, and a shared card around
         them would be a frame in a frame. -->
    <template v-if="tiled">
      <!-- The table's loading and emptiness were drawn by `VDataTable`; the grid needs its own, in
           a card — on the bare canvas a message would hang without support. -->
      <VCard v-if="store.loading && !store.items.length" variant="outlined" rounded="lg">
        <div class="cards__state"><VProgressCircular indeterminate size="28" width="3" /></div>
      </VCard>
      <VCard v-else-if="!store.items.length" variant="outlined" rounded="lg">
        <div class="cards__state text-medium-emphasis">{{ emptyText }}</div>
      </VCard>

      <!-- By group: the same tiles, each group a section under its heading. The tile's group badge
           goes: the section has named it. -->
      <div v-else-if="sectioned" class="sections">
        <section v-for="section in sections" :key="section.code" class="sections__item">
          <GroupHeading
            :title="section.title"
            :icon="section.icon"
            :color="section.color"
            :ungrouped="!section.code"
          />
          <div class="cards__grid">
            <ResearchCard
              v-for="item in section.items"
              :key="item.code"
              :research="item"
              :with-group="false"
              @open="openCode(item.code)"
              @rename="openRenameDialog(item)"
              @group="openGroupDialog(item)"
              @detach="openDetachDialog(item)"
              @remove="openDeleteDialog(item)"
              @restore="restore(item)"
              @purge="openPurgeDialog(item)"
            />
          </div>
        </section>
      </div>

      <!-- One group's page: no sections, the group is one here — the same tiles in one stream. -->
      <div v-else class="cards__grid">
        <ResearchCard
          v-for="item in store.items"
          :key="item.code"
          :research="item"
          @open="openCode(item.code)"
          @rename="openRenameDialog(item)"
          @group="openGroupDialog(item)"
          @detach="openDetachDialog(item)"
          @remove="openDeleteDialog(item)"
          @restore="restore(item)"
          @purge="openPurgeDialog(item)"
        />
      </div>

      <!-- The pages in a card of their own: not part of the grid but its control, and on the bare
           canvas it would hang without support. The card is the border, no rule inside. -->
      <VCard variant="outlined" rounded="lg" class="mt-3">
        <TablePaginationBar
          :page="store.page"
          :page-size="store.pageSize"
          :total="store.total"
          :page-count="store.pageCount"
          :divider="false"
          @update:page="onPageChange"
          @update:page-size="onPageSizeChange"
        />
      </VCard>
    </template>

    <!-- TABLE: the rows and the pages in one card. -->
    <VCard v-else variant="outlined" rounded="lg">
      <VDataTable
        :headers="headers"
        :items="store.items"
        :loading="store.loading"
        :items-per-page="store.pageSize"
        :sort-by="tableSortBy"
        :row-props="rowProps"
        must-sort
        item-value="code"
        density="comfortable"
        hover
        hide-default-footer
        :no-data-text="emptyText"
        @click:row="openResearch"
        @contextmenu:row="onRowContextMenu"
        @update:sort-by="onUpdateSortBy"
      >
        <template #[`item.actions`]="{ item }">
          <ResearchRowActions
            :ref="(menu) => bindMenu(item.code, menu)"
            class="researches__actions"
            :open="openMenu === item.code"
            :research="item"
            @update:open="setMenu(item.code, $event)"
            @rename="openRenameDialog(item)"
            @group="openGroupDialog(item)"
            @detach="openDetachDialog(item)"
            @remove="openDeleteDialog(item)"
            @restore="restore(item)"
            @purge="openPurgeDialog(item)"
          />
        </template>

        <!-- The group stands as a mark at the start of the same cell, not as a column of its own: a
             column gave the group's name room comparable to the research's own, and the "icon +
             colour" pair tells groups apart well enough. The name stays in the tooltip. -->
        <template #[`item.title`]="{ item }">
          <div class="topic">
            <ResearchShelfMark
              :research="item"
              :filterable="store.groupCode === null"
              @filter="filterByShelf"
            />
            <!-- The title is the first line, the description the second, each EXACTLY one: what does
                 not fit is cut with an ellipsis, so every row of the registry has one height. -->
            <div class="topic__text" :title="item.title">
              <div class="topic__head">
                <span class="topic-cell">{{ item.title }}</span>
                <VChip v-if="item.deleted_at" color="error" variant="tonal" size="x-small">
                  {{ t('research.trash.deleted') }}
                </VChip>
              </div>
              <div v-if="item.description" class="desc-cell">{{ item.description }}</div>
            </div>
          </div>
        </template>
        <template #[`item.area_count`]="{ item }">
          <span class="count-cell">{{ countText(item.area_count) }}</span>
        </template>
        <template #[`item.query_count`]="{ item }">
          <span class="count-cell">{{ countText(item.query_count) }}</span>
        </template>
        <!-- Sources in one column: the total — what the column sorts by — and after a divider its
             review: kept, filtered and not fetched. Their names live in the tooltips: in the line
             they would compete with the number itself. -->
        <template #[`item.document_count`]="{ item }">
          <span class="sources-cell">
            <span class="count-cell">{{ countText(item.document_count) }}</span>
            <span class="sources-cell__divider" aria-hidden="true"></span>
            <span class="count-cell count-cell--kept" :title="t('research.research.col.kept')">
              {{ countText(item.document_kept) }}
            </span>
            <span class="count-cell count-cell--filtered" :title="t('research.research.col.filtered')">
              {{ countText(item.document_filtered) }}
            </span>
            <span class="count-cell count-cell--error" :title="t('research.research.col.errored')">
              {{ countText(item.document_error) }}
            </span>
          </span>
        </template>
        <!-- The date and how long ago, as in the project's other tables: the exact time answers
             "when", the line under it "long ago?" — read without counting. -->
        <template #[`item.updated_at`]="{ item }">
          <div class="date-cell">{{ fmtDateTime(item.updated_at) }}</div>
          <div class="date-rel">{{ fmtRelative(item.updated_at) }}</div>
        </template>
        <template #[`item.created_at`]="{ item }">
          <div class="date-cell">{{ fmtDateTime(item.created_at) }}</div>
          <div class="date-rel">{{ fmtRelative(item.created_at) }}</div>
        </template>
      </VDataTable>

      <TablePaginationBar
        :page="store.page"
        :page-size="store.pageSize"
        :total="store.total"
        :page-count="store.pageCount"
        @update:page="onPageChange"
        @update:page-size="onPageSizeChange"
      />
    </VCard>

    <!-- A rename touches neither the groups nor the counters — the list's own reload is enough. -->
    <ResearchRenameDialog
      v-model="renameDialog"
      :research="renameTarget"
      @saved="store.load()"
    />
    <ResearchGroupDialog
      v-model="groupDialog"
      :research="groupTarget"
      @saved="afterChange"
    />
    <ResearchDeleteDialog
      v-model="deleteDialog"
      :research="deleteTarget"
      @deleted="afterChange"
    />
    <ConfirmDialog
      v-model="detachDialog"
      :title="t('research.research.detach.title')"
      :confirm-label="t('research.research.action.unset_group')"
      tone="primary"
      :loading="detaching"
      @confirm="detach"
    >
      {{ t('research.research.detach.text', {
        title: detachTarget?.title ?? '',
        group: detachTarget?.group_name ?? '',
      }) }}
      <VAlert v-if="detachError" type="error" variant="tonal" density="compact" class="mt-3">
        {{ detachError }}
      </VAlert>
    </ConfirmDialog>
    <ConfirmDialog
      v-model="purgeDialog"
      :title="t('research.trash.purge_title')"
      :confirm-label="t('research.trash.purge')"
      :loading="purging"
      @confirm="purge"
    >
      {{ t('research.research.purge.text', { title: purgeTarget?.title ?? '' }) }}
      <VAlert v-if="purgeError" type="error" variant="tonal" density="compact" class="mt-3">
        {{ purgeError }}
      </VAlert>
    </ConfirmDialog>
  </div>
</template>

<style scoped>
/* ── Tiles ──────────────────────────────────────────────────────────────────── */

.cards__state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 120px;
}

/* A column no narrower than 300px — at that width a tile's footer still holds the group badge and
   the date in one line. The columns are capped by count, not by a media query: the track's lower
   bound is "no narrower than a share of the row", so while the row is narrow the 300px floor works
   (3, 2, 1 columns), and once the share outgrows it, no more than `--cards-max-columns` fit. */
.cards__grid {
  --cards-gap: 12px;
  --cards-max-columns: 4;
  --cards-min-column: 300px;
  --cards-column-share: calc(
    (100% - (var(--cards-max-columns) - 1) * var(--cards-gap)) / var(--cards-max-columns)
  );

  display: grid;
  grid-template-columns: repeat(
    auto-fill,
    minmax(max(var(--cards-min-column), var(--cards-column-share)), 1fr)
  );
  gap: var(--cards-gap);
}

/* The sections stand further apart than the tiles inside one: the distance is the section's border,
   the heading with its rule only names it. */
.sections {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.sections__item {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* ── Table ──────────────────────────────────────────────────────────────────── */

/* The columns take their declared width and do NOT grow with the content. Otherwise `nowrap` on the
   title and description made the column as wide as the longest description — 5000px on live data —
   and there was nothing left to cut with an ellipsis. */
.researches :deep(.v-table__wrapper > table) {
  table-layout: fixed;
  min-width: v-bind(tableMinWidth);
}

/* The actions column is a service gutter, not data: the core's right padding tore the "⋯" away from
   the title by its own width. */
.researches :deep(thead th:first-child),
.researches :deep(tbody td:first-child) {
  padding-right: 0;
}

.researches__actions {
  color: var(--text-faint);
}

/* A research in the trash is muted whole: it must not compete with the live ones. Hover and an
   open menu bring it back, so it can be read without restoring it. */
.researches :deep(tr.researches__row--deleted) {
  opacity: 0.55;
}

.researches :deep(tr.researches__row--deleted:hover),
.researches :deep(tr.researches__row--menu) {
  opacity: 1;
}

/* While its menu is open the row keeps a mark: the pointer has gone to the items, and only this
   mark says which row the actions will hit. */
.researches :deep(tr.researches__row--menu > td) {
  background: var(--surface-hi);
}

/* The group's mark opens the cell, the text follows it. It stretches over the whole height of the
   text: the group is a property of the whole research, a field of the row. */
.topic {
  display: flex;
  align-items: stretch;
  gap: 12px;
  min-width: 0;
}

.topic__text {
  flex: 1;
  min-width: 0;
}

.topic__head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

/* Neither line wraps, both are cut with an ellipsis — hence one height for every row. */
.topic-cell,
.desc-cell {
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.topic-cell {
  font-weight: 500;
  line-height: 1.4;
}

.desc-cell {
  margin-top: 2px;
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.45;
}

.count-cell {
  font-family: var(--font-mono);
  color: var(--text-muted);
}

/* The review comes after the total and quieter than it: "how many in all" is read first. */
.sources-cell {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.sources-cell__divider {
  width: 1px;
  height: 12px;
  background: var(--border);
}

.count-cell--kept {
  color: var(--success);
  opacity: 0.75;
}

.count-cell--filtered {
  color: var(--text-faint);
}

.count-cell--error {
  color: var(--error);
  opacity: 0.75;
}

.date-cell {
  white-space: nowrap;
  color: var(--text-muted);
}

.date-rel {
  white-space: nowrap;
  font-size: 12px;
  color: var(--text-faint);
}
</style>
