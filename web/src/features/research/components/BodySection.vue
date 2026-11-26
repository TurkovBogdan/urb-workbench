<script setup lang="ts">
// The section with an entity's main text: a heading and a card with the markdown under it.
//
// Shared by every detail page: it is the longest read of each, and apart its card padding and its
// empty state would drift. Only the captions differ, so they come as props.
import SectionHeader from '@/components/SectionHeader.vue'
import MarkdownRenderer from '@/components/markdown/renderer/MarkdownRenderer.vue'
import type { HeadingAnchor } from '@/components/markdown/renderer/render'

defineProps<{
  title: string
  text: string
  /** What stands in place of a text not written yet. */
  empty: string
}>()

/** The text's outline — for the page's rail. */
const emit = defineEmits<{ headings: [items: HeadingAnchor[]] }>()
</script>

<template>
  <SectionHeader :title="title" />
  <VCard variant="outlined" rounded="lg" class="mb-4">
    <VCardText class="body-card">
      <MarkdownRenderer v-if="text" heavy :text="text" @headings="emit('headings', $event)" />
      <div v-else class="body-card__empty text-medium-emphasis">{{ empty }}</div>
    </VCardText>
  </VCard>
</template>

<style scoped>
/* More air above and below than at the sides: a text is read in pages, and at the card's edge its
   first line looks cut off. The width is kept by the reading zone itself. */
.body-card {
  padding: 28px 16px;
}

.body-card__empty {
  padding: 16px 0;
  text-align: center;
}
</style>
