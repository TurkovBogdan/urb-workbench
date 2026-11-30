<script setup lang="ts">
// Segment, title and "when to read it" — the three lines a handbook and a handbook page are found
// by. One dialog for creating a handbook, editing one, and adding a page under a parent: the fields
// and their checks are the same, only the call differs. The text itself (a handbook's rules, a
// page's body) is written in the editor, not here. A handbook also has a look — icon and colour, as
// a workspace and a task group; a page has none.
//
// Laid out as the new-task dialog (`TaskFormDialog`): the title field is the window's heading, the
// description on the left under the header it has on the material page, the code and the look on
// the right in a column of parameters.
import { computed, nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import CopyChip from '@/components/CopyChip.vue'
import IconColorPicker from '@/components/IconColorPicker.vue'
import InvisibleField from '@/components/InvisibleField.vue'
import { MarkdownEditor } from '@/components/markdown/editor'
import SectionHeader from '@/components/SectionHeader.vue'
import { errorText } from '@/api/errorText'
import { colorNames, colorVarsByName } from '@/shared/colors'
import { iconByName, iconNames } from '@/shared/icons'

import {
  createHandbook,
  createPage,
  getHandbook,
  updateHandbook,
  type HandbookDetail,
  type HandbookPage,
  type HandbookRow,
} from '../api'
import {
  HANDBOOK_DESCRIPTION_MAX,
  HANDBOOK_SEGMENT_MAX,
  HANDBOOK_SEGMENT_PATTERN,
  HANDBOOK_TITLE_MAX,
} from '../labels'
import { segmentFromTitle } from '../segment'
import { keepSegmentChars } from '@/shared/utils/validators'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{
  /** Edit this handbook; `null` with no `parentCode` — create a handbook. */
  handbook?: HandbookRow | null
  /** Create a page under this handbook or page. */
  parentCode?: string | null
  parentPath?: string
}>()

const emit = defineEmits<{ saved: [row: HandbookDetail | HandbookPage] }>()

const { t } = useI18n()

const segment = ref('')
const title = ref('')
const description = ref('')
const icon = ref<string | null>(null)
const color = ref<string | null>(null)
const saving = ref(false)

const icons = iconNames()
const colors = colorNames()
const error = ref<string | null>(null)

const forPage = computed(() => Boolean(props.parentCode))
const heading = computed(() => {
  if (forPage.value) return t('handbook.form.page_title')
  return props.handbook ? t('handbook.form.edit_title') : t('handbook.form.create_title')
})

const segmentValid = computed(() => HANDBOOK_SEGMENT_PATTERN.test(segment.value.trim()))
const valid = computed(() => segmentValid.value && title.value.trim().length > 0)

// While the segment is the one suggested from the title, it follows the title; once the person
// types their own, it is theirs.
const segmentTouched = ref(false)

watch(open, (isOpen) => {
  if (!isOpen) return
  segment.value = props.handbook?.segment ?? ''
  title.value = props.handbook?.title ?? ''
  description.value = props.handbook?.description ?? ''
  icon.value = props.handbook?.icon || null
  color.value = props.handbook?.color || null
  segmentTouched.value = Boolean(props.handbook)
  error.value = null
}, { immediate: true })

watch(title, (value) => {
  if (!segmentTouched.value) segment.value = segmentFromTitle(value)
})

// Only what a segment may hold gets in. The raw value lands first and the filtered one a tick
// later: when filtering returns the old value, the model would not change and the field would keep
// showing the refused character.
async function onSegmentInput(value: string) {
  segmentTouched.value = true
  segment.value = value
  await nextTick()
  segment.value = keepSegmentChars(value)
}

async function save() {
  if (!valid.value) return
  saving.value = true
  error.value = null
  const fields = { segment: segment.value.trim(), title: title.value.trim(), description: description.value.trim() }
  const look = { color: color.value ?? '', icon: icon.value ?? '' }
  try {
    let saved: HandbookDetail | HandbookPage
    if (forPage.value) {
      saved = await createPage({ ...fields, body: '', parent_code: props.parentCode! }, { report: false })
    } else if (props.handbook) {
      // The rules are not on this form, and a list row does not carry them: they are read fresh
      // and sent back untouched — the update is whole, and an empty body would wipe them.
      const current = await getHandbook(props.handbook.code, { report: false })
      saved = await updateHandbook(props.handbook.code, { ...fields, ...look, body: current.body }, { report: false })
    } else {
      saved = await createHandbook({ ...fields, ...look, body: '' }, { report: false })
    }
    open.value = false
    emit('saved', saved)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AppDialog
    v-model="open"
    :title="heading"
    size="wide"
    :persistent="saving"
    :close-disabled="saving"
  >
    <!-- The title field IS the dialog's heading, as in the new-task dialog: the record being written
         names the window. Above it, where the record stands — the parent's path for a page; for a
         handbook being edited, its code, copied with a click as in the task page's header. Enter in
         the title saves. -->
    <template #title>
      <p v-if="forPage && parentPath" class="handbook-form__context">{{ parentPath }}</p>
      <div v-else-if="handbook" class="handbook-form__code">
        <CopyChip :text="handbook.code" :hint="t('common.action.copy_code')" />
      </div>
      <InvisibleField
        v-model="title"
        :placeholder="t('handbook.form.name')"
        :aria-label="t('handbook.form.name')"
        :maxlength="HANDBOOK_TITLE_MAX"
        autofocus
        class="handbook-form__title"
        @keydown.enter.prevent="save"
      />
    </template>

    <div class="handbook-form">
      <div class="handbook-form__grid">
        <!-- The description under the same header as on the material page; its "?" is no Tab stop:
             the title and the description are written in one go. -->
        <div class="handbook-form__texts">
          <SectionHeader
            :title="t('handbook.form.description')"
            :hint="t('handbook.form.description_hint')"
            :hint-tabbable="false"
            class="handbook-form__section"
          />
          <MarkdownEditor
            v-model="description"
            :aria-label="t('handbook.form.description')"
            :max-length="HANDBOOK_DESCRIPTION_MAX"
            mode="simple"
            variant="plain"
            min-height="72px"
          />
        </div>

        <div class="handbook-form__params">
          <VTextField
            :model-value="segment"
            :label="t('handbook.form.segment')"
            :maxlength="HANDBOOK_SEGMENT_MAX"
            :error="segment.length > 0 && !segmentValid"
            hide-details
            variant="outlined"
            density="compact"
            @update:model-value="onSegmentInput"
            @keydown.enter.prevent="save"
          />
          <div v-if="!forPage" class="handbook-form__field">
            <span class="handbook-form__label">{{ t('handbook.form.look') }}</span>
            <IconColorPicker
              v-model:icon="icon"
              v-model:color="color"
              :icons="icons"
              :colors="colors"
              :resolve-icon="iconByName"
              :resolve-color="colorVarsByName"
              :height="160"
              clearable
            />
          </div>
        </div>
      </div>

      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
    </div>

    <template #actions>
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="primary" variant="flat" :loading="saving" :disabled="!valid" @click="save">
        {{ handbook ? t('common.action.save') : t('common.action.add') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
/* The new-task dialog's measures (`TaskFormDialog.vue` explains each): one column until the
   parameters fit beside the description, then two equal halves with the parameters' rule on the
   left — the icon picker needs the room a task's selects do not. */
.handbook-form {
  display: flex;
  flex-direction: column;
  gap: 18px;
  container-type: inline-size;
}

.handbook-form__grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 24px;
}

@container (min-width: 760px) {
  .handbook-form__grid { grid-template-columns: 1fr 1fr; }

  .handbook-form__params {
    padding-left: 24px;
    border-left: 1px solid var(--border-soft);
  }
}

.handbook-form__texts {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.handbook-form__section { flex: none; }

.handbook-form__params {
  display: flex;
  flex-direction: column;
  gap: 18px;
  min-width: 0;
}

/* The context line reads like the header's description line, only above the title. */
.handbook-form__context {
  margin: 0 0 6px;
  overflow: hidden;
  font-size: 13px;
  line-height: 18px;
  color: var(--text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* The chip carries its own padding for the hover fill; pulled back so its text stands on the
   title's left edge. */
.handbook-form__code {
  margin: 0 0 4px -5px;
}

/* The title is set as the task dialog's and the task page's heading. */
.handbook-form__title :deep(.v-field__input) {
  min-height: 28px;
  padding-block: 4px;
  margin-block: -4px;
  font-size: 22px;
  font-weight: 700;
  line-height: 28px;
}

/* The floated label smaller than its value — the task dialog's override of the global 13px rule. */
.handbook-form :deep(.v-field .v-label.v-field-label--floating) {
  font-size: 11px;
  transform: translateY(calc(-50% - 2px));
}

/* The task group form's rhythm: the label sits closer to its picker than the fields to each other. */
.handbook-form__field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}

.handbook-form__label {
  font-size: 12px;
  color: var(--text-muted);
}
</style>
