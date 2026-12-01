<script setup lang="ts">
// A research's tile: title, description, group and date. Two places show it — the group sections of
// the registry and the list of one group — and it is the same tile in both. The decisions (where to
// go, what to read again) stay with the list: the tile only tells.
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { colorVarsByName } from '@/shared/colors'
import { iconByName } from '@/shared/icons'
import { fmtDateTime } from '@/shared/utils/date'

import ResearchRowActions from './ResearchRowActions.vue'
import type { ResearchListRow } from '../api'

const DESCRIPTION_MAX = 128

const props = withDefaults(defineProps<{
  research: ResearchListRow
  /** Laid out by group the badge is not needed: the section's heading has named the group. */
  withGroup?: boolean
}>(), {
  withGroup: true,
})

const emit = defineEmits<{
  open: []
  rename: []
  group: []
  detach: []
  remove: []
  restore: []
  purge: []
}>()

const { t } = useI18n()

const actions = ref<InstanceType<typeof ResearchRowActions> | null>(null)
// While the menu is open the tile keeps its hover look: the pointer has gone to the items.
const menuOpen = ref(false)

const truncate = (s: string, n: number) => (s.length > n ? s.slice(0, n) + '…' : s)
</script>

<template>
  <!-- The group's colour lies on the tile itself: the group badge and the hover border are painted
       with it — a research stands out in the colour of where it lies. Without a group there are no
       variables, and the fallback keeps the accent. -->
  <VCard
    variant="outlined"
    rounded="lg"
    class="card color-tones"
    :class="{ 'card--deleted': props.research.deleted_at, 'card--menu': menuOpen }"
    :style="colorVarsByName(props.research.group_color)"
    @click="emit('open')"
    @contextmenu="actions?.openAt($event)"
  >
    <div class="card__head">
      <h3 class="card__title">{{ props.research.title }}</h3>
      <ResearchRowActions
        ref="actions"
        v-model:open="menuOpen"
        :research="props.research"
        class="card__actions"
        @rename="emit('rename')"
        @group="emit('group')"
        @detach="emit('detach')"
        @remove="emit('remove')"
        @restore="emit('restore')"
        @purge="emit('purge')"
      />
    </div>

    <p v-if="props.research.description" class="card__desc">
      {{ truncate(props.research.description, DESCRIPTION_MAX) }}
    </p>

    <!-- The group as its own badge: the icon in the group's colour plus the name. Without a group
         the footer carries the date only — the absence is the answer. -->
    <footer class="card__foot">
      <span v-if="props.withGroup && props.research.group_code" class="card__group">
        <span class="card__group-icon">
          <component :is="iconByName(props.research.group_icon)" :size="14" :stroke-width="1.7" />
        </span>
        {{ props.research.group_name }}
      </span>
      <VChip v-if="props.research.deleted_at" color="error" variant="tonal" size="x-small">
        {{ t('research.trash.deleted') }}
      </VChip>
      <span class="card__date">{{ fmtDateTime(props.research.updated_at) }}</span>
    </footer>
  </VCard>
</template>

<style scoped>
/* A tile as tall as its row neighbours, the date and the group pressed to its bottom: otherwise the
   footer would wander with the description's length. */
.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  cursor: pointer;
  transition: border-color 0.12s ease, background 0.12s ease, opacity 0.12s ease;
}

/* The hover border is the group's colour; without a group, the accent. */
.card:hover,
.card--menu {
  border-color: var(--gc-ink, var(--accent));
  background: var(--surface-hi);
}

/* A research in the trash is muted whole: it must not compete with the live ones. Hover brings it
   back, so it can be read without restoring it. */
.card--deleted {
  opacity: 0.55;
}

.card--deleted:hover,
.card--deleted.card--menu {
  opacity: 1;
}

/* The actions keep to the FIRST line of the title: centred, they would drift into the middle of a
   long one. */
.card__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.card__actions {
  color: var(--text-faint);
}

.card__title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--text);
}

.card__desc {
  margin: 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--text-muted);
}

/* The footer is pressed to the bottom: a row of tiles must end on one line. */
.card__foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: auto;
  padding-top: 8px;
  border-top: 1px solid var(--border-soft);
}

/* The group: its icon in its colour plus its name. Only the icon carries the colour: on the name it
   would read as emphasis. */
.card__group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 11px;
  color: var(--text-muted);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.card__group-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  border-radius: var(--radius-sm);
  flex: none;
  color: var(--gc-ink, var(--accent));
  background: var(--gc-fill, var(--accent-soft));
}

.card__date {
  margin-left: auto;
  font-size: 11px;
  white-space: nowrap;
  color: var(--text-faint);
}
</style>
