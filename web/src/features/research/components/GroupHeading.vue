<script setup lang="ts">
// A group's heading over its tiles: the badge, the name and a rule under them. The rule is what
// divides — without it the heading would read as a caption of the first tile, not the start of a
// section.
import GroupSwatch from './GroupSwatch.vue'

const props = defineProps<{
  title: string
  icon: string
  color: string
  /** The ungrouped ones — a pseudo-group with no look of its own. */
  ungrouped?: boolean
}>()
</script>

<template>
  <div class="group-heading">
    <div class="group-heading__row">
      <GroupSwatch :icon="props.icon" :color="props.color" :plain="props.ungrouped" :width="26" />
      <h3 class="group-heading__title">{{ props.title }}</h3>
    </div>
    <VDivider />
  </div>
</template>

<style scoped>
.group-heading {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.group-heading__row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.group-heading__title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--text);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
