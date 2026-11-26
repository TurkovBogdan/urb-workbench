<script setup lang="ts">
// A group's look as one badge — the shared `IconSwatch` plus the two things only a research group
// needs: the pseudo-groups ("All groups", "No group") have no colour and never can, and in a
// registry row the badge stands as a field the height of the text beside it rather than a square.
import IconSwatch from '@/components/IconSwatch.vue'

const props = withDefaults(defineProps<{
  icon: string
  color: string
  /** Badge width in pixels; the icon size derives from it. */
  width?: number
  /** A pseudo-group: a colour would mean belonging to a group that does not exist. */
  plain?: boolean
  /** The height comes from the place: the badge stretches across its flex line. */
  stretch?: boolean
}>(), {
  width: 20,
  plain: false,
  stretch: false,
})
</script>

<template>
  <IconSwatch
    :icon="props.icon"
    :color="props.plain ? '' : props.color"
    :width="props.width"
    :class="{ 'group-swatch--plain': props.plain, 'group-swatch--stretch': props.stretch }"
  />
</template>

<style scoped>
/* The badge's own class is named too: the rule has to outweigh the badge's scoped one. */
.icon-swatch.group-swatch--plain {
  color: var(--text-faint);
  background: var(--surface-hi);
}

.icon-swatch.group-swatch--stretch {
  height: auto;
  align-self: stretch;
}
</style>
