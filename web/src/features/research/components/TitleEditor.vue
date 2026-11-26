<script setup lang="ts">
// An entity's title edited in place: `InlineEdit` plus the one domain part — when the edit counts as
// done. One wrapper for a research, an area and a note: the same field with the same meaning, they
// differ only in where the title is written.
//
// The component does not save: it hands `save` up and closes when the new title comes down.
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import InlineEdit from '@/components/InlineEdit.vue'

import { TITLE_MAX } from '../api'

const props = withDefaults(defineProps<{
  title: string
  /** The field's name for a screen reader: "Research title" / "…area" / "…note". */
  label: string
  /** A request in flight: the field and its buttons are locked. */
  saving?: boolean
  /** The entity is in the trash: the backend refuses edits, so the title is read only. */
  readonly?: boolean
  /** `title` — the title is the page's heading; `field` — a line inside a card. */
  variant?: 'field' | 'title'
  /** The level in the accessibility tree — where the title IS the page's heading. */
  heading?: 1 | 2 | 3 | 4 | 5 | 6
}>(), {
  saving: false,
  readonly: false,
  variant: 'field',
  heading: undefined,
})

const emit = defineEmits<{ save: [string] }>()

const { t } = useI18n()

const editor = ref<InstanceType<typeof InlineEdit> | null>(null)
const editing = ref(false)
// WE started the edit and wait for its outcome. Without it a background refresh of the page (the
// agent renamed it) would throw the typed draft away.
const submitted = ref(false)

function save(title: string): void {
  submitted.value = true
  emit('save', title)
}

// A new title from above after OUR send — the save went through. A refusal changes no title, so the
// field stays open with the typed text. Closed through the editor, not the flag: only its `close`
// hands the focus back to the pencil, and a dropped field leaves it on `body`.
watch(() => props.title, () => {
  if (!submitted.value) return

  submitted.value = false
  editor.value?.close()
})

watch(editing, (open) => {
  if (!open) submitted.value = false
})
</script>

<template>
  <InlineEdit
    ref="editor"
    v-model:editing="editing"
    :variant="variant"
    :heading="heading"
    :editable="!readonly"
    :value="title"
    :label="label"
    :edit-label="t('research.action.rename')"
    :saving="saving"
    :maxlength="TITLE_MAX"
    @save="save"
  />
</template>
