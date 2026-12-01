<script setup lang="ts">
// Picking a group: a list with a search, each item named by its look — the badge in the group's
// colour. A group is picked in three places (the registry's filter, a research's group dialog, the
// move target of a deletion), and here it is done once: the place gives the value and says whether
// it wants the pseudo-items.
//
// The set comes from the catalogue (`group-catalog.store`) and loads itself — the place does not
// need to know whether someone loaded the groups before it.
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'

import VSelectSearch from '@/components/VSelectSearch.vue'

import GroupSwatch from './GroupSwatch.vue'
import { useGroupCatalogStore } from '../stores/group-catalog.store'
import { UNGROUPED_CODE } from '../api'

/** `null` — "All groups" (no group picked). */
const model = defineModel<string | null>({ required: true })

const props = withDefaults(defineProps<{
  label?: string
  /** "All groups" — lifts the narrowing by group; filters want it, forms do not. */
  withAll?: boolean
  /** "No group" — only the ungrouped researches. */
  withUngrouped?: boolean
  /** A group that cannot be picked: the one being deleted, or the one the research is in. */
  exclude?: string | null
  density?: 'default' | 'comfortable' | 'compact'
  autofocus?: boolean
}>(), {
  label: undefined,
  withAll: false,
  withUngrouped: false,
  exclude: null,
  density: 'comfortable',
  autofocus: false,
})

const { t } = useI18n()
const catalog = useGroupCatalogStore()

onMounted(catalog.ensure)

interface GroupOption {
  title: string
  value: string | null
  icon: string
  color: string
  plain?: boolean
}

const options = computed<GroupOption[]>(() => {
  const pseudo: GroupOption[] = []
  if (props.withAll) {
    pseudo.push({ title: t('research.group.select.all'), value: null, icon: 'category', color: '', plain: true })
  }
  if (props.withUngrouped) {
    pseudo.push({ title: t('research.group.ungrouped.title'), value: UNGROUPED_CODE, icon: '', color: '', plain: true })
  }
  return [
    ...pseudo,
    ...catalog.items
      .filter((group) => group.code !== props.exclude)
      .map((group) => ({ title: group.title, value: group.code, icon: group.icon, color: group.color })),
  ]
})

// An empty catalogue and an unloaded one are different answers: "no groups" while they are on their
// way would be a lie.
const noDataText = computed(() =>
  catalog.loaded ? t('research.group.select.empty') : t('research.group.select.loading'),
)

// The clear cross only where "empty" is a value of its own: for a filter it is "All groups"
// (`null`). A form has nothing to clear into — a group is taken off by its own action. On "All
// groups" itself there is no cross: Vuetify counts the field as filled (the `null` item is an item
// like any other), and the cross would do nothing.
const clearable = computed(() => props.withAll && model.value !== null)

function select(value: unknown) {
  model.value = (value ?? null) as string | null
}
</script>

<template>
  <!-- `:chips="false"` — with chips (the global default) Vuetify renders `#chip` and ignores
       `#selection`, and the picked group must keep its look. -->
  <VSelectSearch
    :model-value="model"
    :items="options"
    :label="props.label ?? t('research.group.select.label')"
    :loading="catalog.loading"
    :search-placeholder="t('research.group.select.search')"
    :no-data-text="noDataText"
    :density="props.density"
    :autofocus="props.autofocus"
    :clearable="clearable"
    :chips="false"
    variant="outlined"
    hide-details
    @update:model-value="select"
  >
    <template #item="{ props: itemProps, item }">
      <VListItem v-bind="itemProps">
        <template #prepend>
          <GroupSwatch :icon="item.icon" :color="item.color" :plain="item.plain" />
        </template>
      </VListItem>
    </template>

    <template #selection="{ item }">
      <span class="group-select__value">
        <GroupSwatch :icon="item.icon" :color="item.color" :plain="item.plain" :width="18" />
        {{ item.title }}
      </span>
    </template>
  </VSelectSearch>
</template>

<style scoped>
/* The picked group and its name are one line; a long name is cut so the field does not grow past
   its neighbours. */
.group-select__value {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
