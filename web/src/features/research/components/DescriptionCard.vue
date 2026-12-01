<script setup lang="ts">
// The description card of a research, an area and a note: the text edited in place — no field is
// seen, the text itself becomes editable, as the title in the header does — and when it last
// changed. Opened by the link under it or a double click.
//
// An entity in the trash is not edited (the backend refuses), so its text stands as a plain
// paragraph in the same metrics.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import InlineEditBlock from '@/components/InlineEditBlock.vue'
import { fmtDateTime, fmtRelative } from '@/shared/utils/date'

import { DESCRIPTION_MAX } from '../api'

const props = withDefaults(defineProps<{
  value: string
  /** The field's name for a screen reader. */
  label: string
  /** What stands in place of an empty description. */
  empty: string
  updatedAt: string
  saving?: boolean
  readonly?: boolean
}>(), {
  saving: false,
  readonly: false,
})

const emit = defineEmits<{ save: [string] }>()

/** The owner closes the edit on a successful answer: on a refusal the text stays typed. */
const editing = defineModel<boolean>('editing', { default: false })

const { t } = useI18n()

// The exact date answers "when", the relative one "how long ago"; either alone makes one work out
// the other.
const updated = computed(() => {
  const relative = fmtRelative(props.updatedAt)
  return relative ? `${fmtDateTime(props.updatedAt)} (${relative})` : fmtDateTime(props.updatedAt)
})
</script>

<template>
  <VCard variant="outlined" rounded="lg" class="description-card">
    <VCardText>
      <p
        v-if="props.readonly"
        class="description-card__text description-card__plain"
        :class="{ 'description-card__plain--blank': !props.value }"
      >{{ props.value || props.empty }}</p>
      <InlineEditBlock
        v-else
        v-model:editing="editing"
        class="description-card__text"
        :value="props.value"
        :label="props.label"
        :empty="props.empty"
        :maxlength="DESCRIPTION_MAX"
        :saving="props.saving"
        allow-empty
        @save="emit('save', $event)"
      >
        <!-- The date stays in the editor's action row while editing too: "when this changed" does
             not stop being true because the text is being edited. -->
        <template #aside>
          <span class="description-card__meta">{{ t('research.field.updated_at') }}: {{ updated }}</span>
        </template>
      </InlineEditBlock>

      <div v-if="props.readonly" class="description-card__row">
        <span class="description-card__meta">{{ t('research.field.updated_at') }}: {{ updated }}</span>
      </div>
    </VCardText>
  </VCard>
</template>

<style scoped>
.description-card {
  margin-bottom: 16px;
}

/* The description is connected text like the body, so it is set in the reading zone: the same
   family, size, leading and measure as `.md-body`. The class sits on the element itself — the bare
   `p` rule of main.scss is outside the layers and inheritance does not beat it. */
.description-card__text {
  margin: 0;
  max-width: var(--reading-measure, 92ch);
  font-family: var(--font-reading);
  font-size: var(--reading-size, 14px);
  font-weight: var(--reading-weight, 300);
  line-height: 1.7;
  color: var(--text);
  text-wrap: pretty;
}

/* The read-only paragraph keeps the line breaks, as the editor's own paragraph does. */
.description-card__plain {
  white-space: pre-wrap;
}

.description-card__plain--blank {
  color: var(--text-faint);
}

/* The row the editor draws under the text, for the read-only paragraph. */
.description-card__row {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}

/* The date is set in the interface's typeface: inheriting from the reading text around it would
   not suit it. */
.description-card__meta {
  font-family: var(--font);
  font-size: 13px;
  color: var(--text-muted);
  white-space: nowrap;
}
</style>
