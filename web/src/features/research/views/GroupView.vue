<script setup lang="ts">
// A group's page: the group's heading and the same list of researches as the registry, narrowed to
// the group. The address is `/research/researches/RESEARCH_GROUP@<hash>`: the segment is shared with
// a research's page, the routes are told apart by the code's word (`routes.ts`).
//
// An empty hash (`RESEARCH_GROUP@`) is the pseudo-group "No group": it has no row in the database, so
// nothing is fetched for its heading — the title and description come from the dictionary, and the
// list is narrowed by the same parameter.
import { computed, onActivated, onDeactivated, ref, watch, type ComponentPublicInstance } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { IconRefresh } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import CopyCodeButton from '@/components/CopyCodeButton.vue'
import FilterPanel, { type AppliedFilter } from '@/components/FilterPanel.vue'
import SearchField from '@/components/SearchField.vue'
import SectionError from '@/components/SectionError.vue'
import { useChangeSubscription } from '@/composables/useChangeSubscription'
import { useFindShortcut } from '@/composables/useFindShortcut'
import { usePageTitle } from '@/composables/usePageTitle'

import ResearchesList from '../components/ResearchesList.vue'
import TrashBanner from '../components/TrashBanner.vue'
import { deeperScope, deeperScopeModel } from '../search'
import { useResearchesStore } from '../stores/researches.store'
import { getGroup, UNGROUPED_CODE, type GroupRow } from '../api'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const store = useResearchesStore()

const group = ref<GroupRow | null>(null)
const error = ref<unknown>(null)

const groupCode = computed(() => {
  const code = route.params.code
  return typeof code === 'string' ? code : ''
})

const ungrouped = computed(() => groupCode.value === UNGROUPED_CODE)
const deleted = computed(() => Boolean(group.value?.deleted_at))

const title = computed(() => (
  ungrouped.value ? t('research.group.ungrouped.title') : group.value?.title ?? t('research.group.detail.title')
))

// The tab names the group, the pseudo-group "No group" by its caption. The previous group, kept until
// the next one loads, does not lend its name.
usePageTitle(() => {
  if (ungrouped.value) return t('research.group.ungrouped.title')
  return group.value?.code === groupCode.value.toUpperCase() ? group.value.title : null
})

const description = computed(() => (
  ungrouped.value
    ? t('research.group.ungrouped.description')
    : group.value?.description || t('research.group.detail.description')
))

// The search goes to the backend and through the whole text of a research (the area and note bodies
// never reach the client), so the query waits for a pause — as in the registry. The store is shared
// with the registry, and this view lives on in KeepAlive: a query the store already holds — the
// registry's, brought into the field below — is no new search.
const SEARCH_DEBOUNCE_MS = 350
const queryInput = ref(store.query)
let queryTimer: ReturnType<typeof setTimeout> | null = null

watch(queryInput, (value) => {
  if (queryTimer) clearTimeout(queryTimer)
  if ((value ?? '') === store.query) return
  queryTimer = setTimeout(() => {
    store.query = value ?? ''
    store.resetPage()
    store.load()
  }, SEARCH_DEBOUNCE_MS)
})

// Back the other way: `load()` clears the query on a change of group, and the field follows —
// otherwise it would keep a text nothing corresponds to any more.
watch(() => store.query, (value) => {
  if (value !== queryInput.value) queryInput.value = value
})

// KeepAlive keeps the view alive between visits: it reads again on activation and, while on screen,
// on a change of the code in the address. Two checks, as on the detail pages (`useDetailReload`):
// the "on screen" flag — a cached view's watcher keeps running, and a return with another group
// would load twice; the route name — `groupCode` reads the GLOBAL route, and leaving for a research
// of this group (or a live reload arriving during the leave) would fetch a group by a `RESEARCH@…`
// code.
const OWN_ROUTE = 'research-group'
let active = false

async function load() {
  const code = groupCode.value
  if (route.name !== OWN_ROUTE || !code) return
  error.value = null
  // The store is shared with the registry and the other groups, and its query outlives leaving the
  // page. A change of context clears it: someone else's query brought here would give an empty list
  // with no visible reason. A return to the same group keeps it — that is the person's own search.
  if (store.groupCode !== code) {
    store.groupCode = code
    store.query = ''
    store.resetPage()
  }
  if (code === UNGROUPED_CODE) {
    group.value = null
  } else {
    try {
      // The page shows the refusal itself (`SectionError`) — a toast would repeat it.
      const row = await getGroup(code, { report: false })
      // Back and forth between two groups: the earlier answer may come last.
      if (groupCode.value !== code) return
      group.value = row
    } catch (e) {
      if (groupCode.value !== code) return
      group.value = null
      error.value = e
      return
    }
  }
  await store.load()
}

onActivated(() => {
  active = true
  void load()
  // A query typed but not applied when the page was left went with its timer: the field shows what
  // the list is narrowed by — after `load` has settled the group's context.
  queryInput.value = store.query
})

onDeactivated(() => {
  active = false
  if (queryTimer) clearTimeout(queryTimer)
})

watch(groupCode, () => {
  if (active) void load()
})

// The same button as on the groups page, with the same rule: go one layer below what is shown.
// Here researches are shown, so the layer below is their texts (body, areas, notes); off means
// "titles and descriptions only". The sources' material does not come down to a group — the
// registry has a button of its own for it.
const searchScopes = computed(() => deeperScope(t('research.search.scope_bodies')))
const activeScopes = deeperScopeModel(
  () => store.inBody,
  (enabled) => store.searchScopes({ inBody: enabled, inAreasAndNotes: enabled }),
)
const searchLabel = computed(() =>
  t(store.inBody ? 'research.research.filter.query_deep' : 'research.research.filter.query_labels'),
)
const searchHint = computed(() =>
  t(store.inBody ? 'research.research.filter.query_hint' : 'research.research.filter.query_hint_labels'),
)

const applied = computed<AppliedFilter[]>(() =>
  store.query ? [{ key: 'query', label: store.query }] : [],
)

const filters = ref<ComponentPublicInstance | null>(null)
useFindShortcut(filters)

// Deleted for good: the address leads nowhere any more, and going back in history would return here.
function onPurged() {
  void router.replace('/research/groups')
}

// ── Live updates ──────────────────────────────────────────────────────────────
// The list re-reads itself when the agent writes a research or what its counters count; the heading
// too — when the group itself changes.
useChangeSubscription({
  entities: ['research.group', 'research.research', 'research.area', 'research.query', 'research.source'],
  match: (change) => change.entity !== 'research.group' || !change.ids.length || change.ids.includes(groupCode.value),
  onChange: (changes) => {
    if (changes.some((change) => change.entity === 'research.group')) void load()
    else void store.load()
  },
  onResync: () => { void load() },
  reloadsOnReturn: true,
})
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="title"
      :loading="store.loading && !group && !ungrouped"
      back-to="/research/groups"
    >
      <!-- The group's description is plain text: an icon in a line of prose would read as a stray
           glyph, not a mark. The group's look stays where the group is an object: its card and the
           researches' rows. -->
      <template v-if="group || ungrouped" #description>
        {{ description }}
      </template>
      <template #actions>
        <!-- The same button and order as in a detail's header: first "take the code", then "read
             again". The pseudo-group has no row in the database — nothing to copy. -->
        <CopyCodeButton v-if="group" :code="group.code" />
        <VBtn variant="text" :disabled="store.loading" @click="load">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': store.loading }" /></template>
          {{ t('common.action.refresh') }}
        </VBtn>
      </template>
    </PageHeader>

    <SectionError v-if="error" :error="error" />

    <template v-else>
      <TrashBanner
        v-if="group && deleted"
        :text="t('research.group.trash.note')"
        :purge-text="t('research.group.purge.text', { title: group.title })"
        entity="group"
        :code="group.code"
        @restored="load"
        @purged="onPurged"
      />

      <FilterPanel ref="filters" :applied="applied" class="group-filters mb-3" @remove="queryInput = ''" @clear="queryInput = ''">
        <SearchField
          v-model="queryInput"
          v-model:active-scopes="activeScopes"
          :scopes="searchScopes"
          :label="searchLabel"
          :hint="searchHint"
          :loading="store.loading"
          density="compact"
          class="filter-search group-filters__search"
        />
      </FilterPanel>

      <SectionError v-if="store.error" :error="store.error" />
      <!-- An empty list under a search is not an empty group: there are researches, none matched —
           especially with the texts switched off. -->
      <ResearchesList
        v-else
        :empty-text="t(store.query ? 'research.group.detail.empty_search' : 'research.group.detail.empty')"
      />
    </template>
  </PageLayout>
</template>

<style scoped>
.group-filters :deep(.v-field__input) { font-size: 13px; }

/* The one control of the panel: the query takes the row whole — its hint, which names what is
   searched, would wrap into three lines at the panel's usual width. */
.group-filters .group-filters__search {
  flex: 1 1 auto;
}
</style>
