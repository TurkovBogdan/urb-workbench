<script setup lang="ts">
// The groups of researches as cards: icon, title, description, how many researches and when one was
// last worked on; the pseudo-group "No group" always last. One form dialog for creating and editing.
import { computed, onActivated, ref, watch, type ComponentPublicInstance } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  IconCheck,
  IconCopy,
  IconFlame,
  IconPencil,
  IconPlus,
  IconRefresh,
  IconRestore,
  IconSortAscending,
  IconSortDescending,
  IconTrash,
} from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import ActionMenu, { type ActionMenuItem } from '@/components/ActionMenu.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import FilterPanel, { type AppliedFilter } from '@/components/FilterPanel.vue'
import SectionError from '@/components/SectionError.vue'
import SearchField from '@/components/SearchField.vue'
import { errorText } from '@/api/errorText'
import { useChangeSubscription } from '@/composables/useChangeSubscription'
import { useClipboard } from '@/composables/useClipboard'
import { useFindShortcut } from '@/composables/useFindShortcut'
import { colorVarsByName } from '@/shared/colors'
import { ICON_FALLBACK, iconByName } from '@/shared/icons'
import { fmtDateTime } from '@/shared/utils/date'

import GroupFormDialog from '../components/GroupFormDialog.vue'
import GroupDeleteDialog from '../components/GroupDeleteDialog.vue'
import { deeperScope, deeperScopeModel } from '../search'
import { useGroupsStore } from '../stores/groups.store'
import { GROUP_SORT_FIELDS, purgeEntity, UNGROUPED_CODE, type GroupListRow, type GroupSortBy } from '../api'

const { t } = useI18n()
const store = useGroupsStore()

// The code is copied with its word (`RESEARCH_GROUP@…`) — the form the research MCP tools take it in:
// a group is made by hand, and the agent has to be told which one.
const { copy, isCopied } = useClipboard()

onActivated(store.load)

// The search goes to the backend (the area and note bodies never reach the client), so the query
// waits for a pause — the same one as in the registry.
const SEARCH_DEBOUNCE_MS = 350
const queryInput = ref(store.query)
let queryTimer: ReturnType<typeof setTimeout> | null = null

watch(queryInput, (value) => {
  if (queryTimer) clearTimeout(queryTimer)
  queryTimer = setTimeout(() => store.search(value ?? ''), SEARCH_DEBOUNCE_MS)
})

// The depth of the search is a button in the field itself: it belongs to this query and nothing
// else. The field's label follows the button and says where the search looks.
const searchScopes = computed(() => deeperScope(t('research.search.scope_researches')))
const activeScopes = deeperScopeModel(() => store.inResearches, store.searchDeeper)
const searchLabel = computed(() =>
  t(store.inResearches ? 'research.group.search.label' : 'research.group.search.label_groups_only'),
)

const sortOptions = computed(() =>
  GROUP_SORT_FIELDS.map((field) => ({ title: t(`research.group.sort.by.${field}`), value: field })),
)

const selectSortBy = (field: GroupSortBy) => store.sort(field, store.sortDir)
const toggleSortDir = () => store.sort(store.sortBy, store.sortDir === 'desc' ? 'asc' : 'desc')

// ── The applied filters ───────────────────────────────────────────────────────
const CHIP_QUERY = 'query'
const CHIP_DELETED = 'deleted'
const EXTRA_DELETED = 'deleted'

const extras = computed({
  get: () => (store.includeDeleted ? [EXTRA_DELETED] : []),
  set: (keys: string[]) => {
    const deleted = keys.includes(EXTRA_DELETED)
    if (deleted !== store.includeDeleted) void store.showDeleted(deleted)
  },
})

const applied = computed<AppliedFilter[]>(() => {
  const out: AppliedFilter[] = []
  const needle = store.query.trim()
  if (needle) out.push({ key: CHIP_QUERY, label: needle })
  if (store.includeDeleted) out.push({ key: CHIP_DELETED, label: t('research.filter.deleted') })
  return out
})

function drop(key: string) {
  if (key === CHIP_QUERY) queryInput.value = ''
  else if (key === CHIP_DELETED) extras.value = []
}

function resetAll() {
  queryInput.value = ''
  if (store.includeDeleted) void store.showDeleted(false)
}

const filters = ref<ComponentPublicInstance | null>(null)
useFindShortcut(filters)

// The code with its word is the segment of the group's address; the pseudo-group's hash is empty,
// the path is the same. The code must NOT be encoded: `%40` does not match the route's pattern. A
// link, not a click handler: the card must be an `<a>` — the middle button and "open in a new tab".
const groupPath = (code: string) => `/research/researches/${code}`

// ── Live updates ──────────────────────────────────────────────────────────────
// A card counts the group's researches and dates their last change, so researches are listened to
// as well as groups.
useChangeSubscription({
  entities: ['research.group', 'research.research'],
  match: () => true,
  onChange: () => {
    void store.load()
    if (store.query.trim()) void store.search(store.query)
  },
  onResync: () => void store.load(),
  reloadsOnReturn: true,
})

// ── Cards' menus ──────────────────────────────────────────────────────────────
const editing = ref<GroupListRow | null>(null)
const removing = ref<GroupListRow | null>(null)
const formOpen = ref(false)
const deleteOpen = ref(false)

const purgeTarget = ref<GroupListRow | null>(null)
const purgeOpen = ref(false)
const purging = ref(false)
const purgeError = ref<string | null>(null)

const openMenu = ref<string | null>(null)
const menus = new Map<string, InstanceType<typeof ActionMenu>>()

function bindMenu(code: string, menu: unknown) {
  if (menu) menus.set(code, menu as InstanceType<typeof ActionMenu>)
  else menus.delete(code)
}

function setMenu(code: string, open: boolean) {
  if (open) openMenu.value = code
  else if (openMenu.value === code) openMenu.value = null
}

// The app's letters: E edits, D sends to the trash — and on a group already there D deletes it for
// good; both ask first. Restoring has no letter.
function menuItems(group: GroupListRow): ActionMenuItem[] {
  if (group.deleted_at) {
    return [
      { key: 'restore', icon: IconRestore, label: t('research.trash.restore'), run: () => store.restore(group.code) },
      { key: 'purge', icon: IconFlame, label: t('research.trash.purge'), danger: true, hotkey: 'D', run: () => askPurge(group) },
    ]
  }
  return [
    { key: 'edit', icon: IconPencil, label: t('common.action.edit'), hotkey: 'E', run: () => edit(group) },
    { key: 'delete', icon: IconTrash, label: t('research.group.card.delete'), danger: true, hotkey: 'D', run: () => remove(group) },
  ]
}

// Creating and editing are one dialog: an empty card differs from a filled one only in having no
// group yet.
function create() {
  editing.value = null
  formOpen.value = true
}

function edit(group: GroupListRow) {
  editing.value = group
  formOpen.value = true
}

function remove(group: GroupListRow) {
  removing.value = group
  deleteOpen.value = true
}

function askPurge(group: GroupListRow) {
  purgeTarget.value = group
  purgeError.value = null
  purgeOpen.value = true
}

async function purge() {
  const group = purgeTarget.value
  if (!group || purging.value) return
  purging.value = true
  purgeError.value = null
  try {
    await purgeEntity('group', group.code, { report: false })
    purgeOpen.value = false
    await store.load()
  } catch (e) {
    purgeError.value = errorText(e)
  } finally {
    purging.value = false
  }
}
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="t('research.group.list.title')"
      :description="t('research.group.list.description')"
    >
      <template #actions>
        <VBtn variant="text" :disabled="store.fetching" @click="store.load">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': store.fetching }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
        <VBtn color="primary" variant="flat" @click="create">
          <template #prepend><IconPlus :size="16" /></template>
          {{ t('research.group.list.add') }}
        </VBtn>
      </template>
    </PageHeader>

    <!-- The search panel over the cards: it narrows them, so it stands as a card of its own above
         the grid, not inside it. Shown on an empty page too — but not while the groups load. -->
    <FilterPanel
      v-if="!store.loading && !store.error"
      ref="filters"
      :applied="applied"
      class="groups-filters mb-3"
      @remove="drop"
      @clear="resetAll"
    >
      <SearchField
        v-model="queryInput"
        v-model:active-scopes="activeScopes"
        :scopes="searchScopes"
        :label="searchLabel"
        :loading="store.searching"
        density="compact"
        class="filter-search"
      />

      <!-- The sort does not narrow but rearranges, so it comes after the search. The field and the
           direction are one control (`.field-group`): a direction without its field means nothing. -->
      <div class="field-group groups-filters__sort">
        <VSelect
          :model-value="store.sortBy"
          :items="sortOptions"
          :label="t('research.sort.label')"
          variant="outlined"
          density="compact"
          hide-details
          :chips="false"
          @update:model-value="selectSortBy"
        />
        <VBtn
          variant="outlined"
          density="compact"
          icon
          class="field-group__btn"
          :aria-label="t(`research.sort.${store.sortDir}`)"
          @click="toggleSortDir"
        >
          <IconSortAscending v-if="store.sortDir === 'asc'" :size="16" />
          <IconSortDescending v-else :size="16" />
          <VTooltip activator="parent" location="top">
            {{ t(`research.sort.${store.sortDir}`) }}
          </VTooltip>
        </VBtn>
      </div>

      <!-- A one-button group, not a switch: "Deleted" looks the same on the neighbouring lists. -->
      <VBtnToggle
        v-model="extras"
        multiple
        variant="outlined"
        divided
        density="compact"
        color="primary"
        class="filter-toggles groups-filters__extras"
      >
        <VBtn :value="EXTRA_DELETED" size="small">
          <template #prepend><IconTrash :size="16" :stroke-width="1.7" /></template>
          {{ t('research.filter.deleted') }}
          <VTooltip activator="parent" location="top">{{ t('research.filter.show_deleted') }}</VTooltip>
        </VBtn>
      </VBtnToggle>
    </FilterPanel>

    <div v-if="store.loading" class="group-grid">
      <VCard v-for="n in 3" :key="n" variant="flat" class="group-card skel-card">
        <VSkeletonLoader type="heading, text, text" />
      </VCard>
    </div>

    <SectionError v-else-if="store.error" :error="store.error" />

    <div v-else-if="store.isEmpty" class="groups-empty">
      {{ t('research.group.search.empty') }}
    </div>

    <div v-else class="group-grid">
      <!-- The group's colour lives on the card: it paints the icon's badge and the hover border
           (`.v-card--link` in main.scss takes `--gc-ink`). A card in the trash still opens: its
           page says it is there and offers the way back. -->
      <VCard
        v-for="group in store.visibleItems"
        :key="group.code"
        variant="flat"
        class="group-card color-tones"
        :class="{ 'group-card--deleted': group.deleted_at, 'group-card--menu': openMenu === group.code }"
        :style="colorVarsByName(group.color)"
        :to="groupPath(group.code)"
        @contextmenu="menus.get(group.code)?.openAt($event)"
      >
        <header class="group-card__header">
          <span class="group-card__icon">
            <component :is="iconByName(group.icon)" :size="20" :stroke-width="1.6" />
          </span>
          <h3 class="group-card__title">{{ group.title }}</h3>
          <VChip v-if="group.deleted_at" color="error" variant="tonal" size="x-small">
            {{ t('research.trash.deleted') }}
          </VChip>

          <!-- Buttons inside a link card: without stopping and preventing, a click would follow the
               link. -->
          <VBtn
            icon
            variant="text"
            class="group-card__action"
            :title="t('common.action.copy_code')"
            @click.stop.prevent="copy(group.code)"
          >
            <IconCheck
              v-if="isCopied(group.code)"
              :size="16"
              :stroke-width="1.6"
              class="group-card__action--done"
            />
            <IconCopy v-else :size="16" :stroke-width="1.6" />
          </VBtn>

          <!-- The menu stops its click itself; the default — following the card's link — is taken
               off on the way down, before the click reaches it. -->
          <span class="group-card__menu" @click.capture.prevent>
            <ActionMenu
              :ref="(menu) => bindMenu(group.code, menu)"
              :open="openMenu === group.code"
              :items="menuItems(group)"
              :code="group.code"
              :label="t('research.group.card.actions')"
              @update:open="setMenu(group.code, $event)"
            />
          </span>
        </header>

        <p class="group-card__desc">{{ group.description }}</p>

        <!-- The date beside the counter explains the default order: without it the cards would
             stand in a sequence whose reason is not on screen. An empty group has none — a dash
             would be noise where the absence is the answer. -->
        <footer class="group-card__footer">
          <span class="group-card__count">{{ group.research_count }}</span>
          <span class="group-card__count-label">{{ t('research.group.card.researches', group.research_count) }}</span>
          <span v-if="group.research_updated_at" class="group-card__worked">
            {{ fmtDateTime(group.research_updated_at) }}
            <VTooltip activator="parent" location="top">
              {{ t('research.group.card.worked_at') }}
            </VTooltip>
          </span>
        </footer>
      </VCard>

      <!-- A group that is not in the database: everything not laid out falls here. Always last and
           muted — not the person's choice but the rest. Under a search it goes like the others: it
           too either has a match among its researches or does not. -->
      <VCard
        v-if="store.ungroupedVisible"
        variant="flat"
        class="group-card group-card--auto"
        :to="groupPath(UNGROUPED_CODE)"
      >
        <header class="group-card__header">
          <span class="group-card__icon">
            <component :is="ICON_FALLBACK" :size="20" :stroke-width="1.6" />
          </span>
          <h3 class="group-card__title">{{ t('research.group.ungrouped.title') }}</h3>
        </header>

        <p class="group-card__desc">{{ t('research.group.ungrouped.description') }}</p>

        <footer class="group-card__footer">
          <span class="group-card__count">{{ store.ungroupedCount }}</span>
          <span class="group-card__count-label">{{ t('research.group.card.researches', store.ungroupedCount) }}</span>
        </footer>
      </VCard>
    </div>

    <GroupFormDialog v-model="formOpen" :group="editing" @saved="store.load" />
    <GroupDeleteDialog v-model="deleteOpen" :group="removing" @deleted="store.load" />
    <ConfirmDialog
      v-model="purgeOpen"
      :title="t('research.trash.purge_title')"
      :confirm-label="t('research.trash.purge')"
      :loading="purging"
      @confirm="purge"
    >
      {{ t('research.group.purge.text', { title: purgeTarget?.title ?? '' }) }}
      <VAlert v-if="purgeError" type="error" variant="tonal" density="compact" class="mt-3">
        {{ purgeError }}
      </VAlert>
    </ConfirmDialog>
  </PageLayout>
</template>

<style scoped>
/* Field widths come from `FilterPanel`; here only what is inside the fields. */
.groups-filters :deep(.v-field__input) { font-size: 13px; }

.groups-filters__sort {
  flex: none;
}

.groups-filters__sort .v-select {
  width: 240px;
}

.groups-filters__extras :deep(.v-btn) { font-size: 12px; }

.groups-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 120px;
  color: var(--text-muted);
  font-size: 13px;
}

.group-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 12px;
}

.skel-card { min-height: 132px; }
.skel-card :deep(.v-skeleton-loader) { width: 100%; padding: 0; }

.group-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 18px;
  cursor: pointer;
  transition: background-color 120ms ease, opacity 120ms ease;
}

.group-card:hover,
.group-card--menu { background: var(--surface-hi); }

/* A group in the trash is muted whole: it must not compete with the live ones. Hover and an open
   menu bring it back. */
.group-card--deleted { opacity: 0.55; }

.group-card--deleted:hover,
.group-card--deleted.group-card--menu { opacity: 1; }

/* The automatic group differs from the real ones: a dashed outline instead of a filled badge. */
.group-card--auto .group-card__icon {
  color: var(--text-muted);
  background: transparent;
  border: 1px dashed var(--border);
}

.group-card--auto .group-card__title { color: var(--text-muted); }

.group-card__header {
  display: flex;
  align-items: center;
  gap: 10px;
}

.group-card__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  /* The group's colour, or else the accent: the pseudo-group "No group" cannot have one. */
  color: var(--gc-ink, var(--accent));
  background: var(--gc-fill, var(--accent-soft));
  flex: none;
}

.group-card__title {
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
  margin: 0;
  line-height: 1.3;
  flex: 1;
  min-width: 0;
}

/* The box is set here, not via `size`/`density`: for an icon button Vuetify computes the side as
   `--v-btn-height + 12px`. */
.group-card__action {
  width: 26px;
  min-width: 26px;
  height: 26px;
  color: var(--text-faint);
}

.group-card__action:hover { color: var(--text); }

.group-card__action--done { color: var(--success); }

/* The rightmost control is pulled to the edge: otherwise its box sticks out past the text's edge.
   Between itself and the copy button the gap is the controls' own, tighter than the header's. */
.group-card__menu {
  display: inline-flex;
  margin: 0 -4px 0 -6px;
  color: var(--text-faint);
}

/* The counter is pressed to the bottom — the cards of a row end on one line. */
.group-card__footer {
  display: flex;
  align-items: baseline;
  gap: 6px;
  border-top: 1px solid var(--border);
  padding-top: 12px;
  margin-top: auto;
}

.group-card__count {
  font-family: var(--font-mono);
  font-size: 18px;
  font-weight: 600;
  color: var(--text);
  line-height: 1;
}

.group-card__count-label {
  font-size: 11px;
  font-weight: 500;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-muted);
}

/* The date at the footer's right edge: on the left how much lies here, on the right when it was
   touched — two answers about the group, but about different things. */
.group-card__worked {
  margin-left: auto;
  font-size: 11px;
  color: var(--text-faint);
}

/* The description is fixed at two lines: short ones reserve the height, long ones are cut — the
   cards of a row line up in height. */
.group-card__desc {
  font-size: 12px;
  color: var(--text-muted);
  line-height: 1.5;
  margin: -6px 0 0;
  min-height: calc(1.5em * 2);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
