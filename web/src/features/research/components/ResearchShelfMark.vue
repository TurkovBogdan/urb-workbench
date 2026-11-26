<script setup lang="ts">
// A research's group as one mark in a registry row — a badge of its colour with its icon.
//
// A mark rather than a line with the name: in the registry the group answers "whose is it", not
// "what is it called", and the "icon + colour" pair answers that — the group looks so everywhere.
// The name stays in the tooltip, because a colour is not recognised at first sight.
//
// A press NARROWS the list to the group rather than leaving for its page: the question asked by the
// mark is "what else is there of it", and its answer lives on this page, next to the filters and
// the query already typed. An ungrouped research shows the pseudo-group "No group" — narrowing to
// the ungrouped is a question too.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import GroupSwatch from './GroupSwatch.vue'
import { UNGROUPED_CODE, type ResearchListRow } from '../api'

// The badge's width; its height comes from the text beside it — the title and description lines.
const MARK_WIDTH = 30

const props = withDefaults(defineProps<{
  research: ResearchListRow
  /** The list is narrowed to one group already (a group's page): there is nothing to narrow to, and
      the mark stays a mark — no press, no promise that something happens on it. */
  filterable?: boolean
}>(), {
  filterable: true,
})

const emit = defineEmits<{ filter: [code: string] }>()

const { t } = useI18n()

const shelf = computed(() => {
  const { group_code: code, group_name: name, group_icon: icon, group_color: color } = props.research
  if (!code) {
    return { code: UNGROUPED_CODE, name: t('research.group.ungrouped.title'), icon: '', color: '', plain: true }
  }
  return { code, name, icon, color, plain: false }
})
</script>

<template>
  <!-- A press inside a row that is a link: without stopping, it would reach the row and open the
       research — past what was aimed at. -->
  <component
    :is="props.filterable ? 'button' : 'span'"
    :type="props.filterable ? 'button' : undefined"
    class="shelf-mark"
    :class="{ 'shelf-mark--static': !props.filterable }"
    :title="shelf.name"
    @click.stop="props.filterable && emit('filter', shelf.code)"
  >
    <GroupSwatch
      :icon="shelf.icon"
      :color="shelf.color"
      :plain="shelf.plain"
      :width="MARK_WIDTH"
      stretch
    />
  </component>
</template>

<style scoped>
/* Set in the line beside the text and stretched over its whole height, the badge inside stretched
   after it — the mark equals the title with the description, however many lines they take. The
   button's own look is reset: the browser draws it a plate with a border, and one shape is wanted. */
.shelf-mark {
  display: inline-flex;
  align-self: stretch;
  flex: none;
  appearance: none;
  border: 0;
  padding: 0;
  background: transparent;
  cursor: pointer;
  opacity: 0.9;
  transition: opacity 0.14s ease;
}

.shelf-mark:hover {
  opacity: 1;
}

/* Nothing to narrow — nothing to promise: no pointer, no reaction to hover. */
.shelf-mark--static {
  cursor: default;
  opacity: 1;
}
</style>
