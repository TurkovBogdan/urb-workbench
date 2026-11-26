<script setup lang="ts">
// A research's group as a line: the icon in the group's colour and its name, both leading to the
// group. A group's address shares its segment with a research's and is told apart by the code's
// word (`routes.ts`), so the link is the code as it is.
import { colorVarsByName } from '@/shared/colors'
import { iconByName } from '@/shared/icons'

const props = withDefaults(defineProps<{
  code: string
  name: string
  icon: string
  color: string
  /** The pseudo-group "No group": it has no colour and never can — the icon is muted. */
  plain?: boolean
}>(), {
  plain: false,
})
</script>

<template>
  <RouterLink
    :to="`/research/researches/${props.code}`"
    class="group-link"
    :class="props.plain ? 'group-link--plain' : 'color-tones'"
    :style="props.plain ? undefined : colorVarsByName(props.color)"
  >
    <component :is="iconByName(props.icon)" :size="14" :stroke-width="1.7" class="group-link__icon" />
    <span class="group-link__name">{{ props.name }}</span>
  </RouterLink>
</template>

<style scoped>
.group-link {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
  font-size: 12px;
  color: var(--text-muted);
  text-decoration: none;
  transition: color 0.14s ease;
}

.group-link:hover {
  color: var(--text);
}

/* The icon carries the colour, not the name: the tone is picked for a badge and would read worse
   than the caption as text. */
.group-link__icon {
  color: var(--gc-ink, var(--accent));
  flex: none;
}

.group-link--plain .group-link__icon {
  color: var(--text-faint);
}

.group-link__name {
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
