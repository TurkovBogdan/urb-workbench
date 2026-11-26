<script setup lang="ts">
// The system prompt group dialog: the title, the description, the look and the position. One dialog
// for creating and for editing: the fields are shared, the difference is the heading and the route
// called.
//
// The look is stored by names: the icon from the `shared/icons.ts` registry, the colour from the
// `shared/colors.ts` palette. The shared `IconColorPicker` picks them.
//
// A dialog with changes is not closed by Escape or a click outside — like the prompt dialog: the way
// out is only the × and «Cancel».
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import IconColorPicker from '@/components/IconColorPicker.vue'
import { errorText } from '@/api/errorText'
import { colorNames, colorVarsByName } from '@/shared/colors'
import { iconByName, iconNames } from '@/shared/icons'

import {
  createPromptGroup,
  updatePromptGroup,
  type PromptGroup,
  type PromptGroupBody,
} from '../api'
import { PROMPT_DESCRIPTION_MAX, PROMPT_TITLE_MAX, SORT_DEFAULT } from '../constants'
import { fieldNumber } from '../prompts'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{
  /** Editing an existing group; `null` — creating one. */
  group: PromptGroup | null
}>()

const emit = defineEmits<{ saved: [] }>()

const { t } = useI18n()

const icons = iconNames()
const colors = colorNames()

const title = ref('')
const description = ref('')
const icon = ref<string | null>(null)
const color = ref<string | null>(null)
const sort = ref<number | null>(SORT_DEFAULT)
const saving = ref(false)
const error = ref<string | null>(null)

const creating = computed(() => props.group === null)
// A line of spaces only is an empty name too: the backend strips the spaces before checking.
const valid = computed(() => title.value.trim().length > 0)

const formState = () => JSON.stringify([title.value, description.value, icon.value, color.value, sort.value])
const openedState = ref('')
const dirty = computed(() => formState() !== openedState.value)

watch(() => [open.value, props.group] as const, ([isOpen, group]) => {
  if (!isOpen) return
  title.value = group?.title ?? ''
  description.value = group?.description ?? ''
  icon.value = group?.icon || null
  color.value = group?.color || null
  sort.value = group?.sort ?? SORT_DEFAULT
  error.value = null
  openedState.value = formState()
}, { immediate: true })

async function save() {
  if (!valid.value || saving.value) return
  saving.value = true
  error.value = null
  const body: PromptGroupBody = {
    title: title.value.trim(),
    description: description.value.trim(),
    icon: icon.value ?? '',
    color: color.value ?? '',
    sort: fieldNumber(sort.value, SORT_DEFAULT),
  }
  try {
    // `report: false` — the refusal is shown here, next to the fields: the dialog stays open with
    // what was typed, while a toast would take the message out of sight.
    await (props.group
      ? updatePromptGroup(props.group.id, body, { report: false })
      : createPromptGroup(body, { report: false }))
    open.value = false
    emit('saved')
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
    :title="creating ? t('llm_providers.prompts.group_form.create_title') : t('llm_providers.prompts.group_form.edit_title')"
    size="base"
    :persistent="saving || dirty"
    :close-disabled="saving"
  >
    <form class="group-form" @submit.prevent="save">
      <VTextField
        v-model="title"
        :label="t('llm_providers.prompts.group_form.title')"
        :maxlength="PROMPT_TITLE_MAX"
        hide-details
        autofocus
      />

      <VTextarea
        v-model="description"
        :label="t('llm_providers.prompts.group_form.description')"
        :maxlength="PROMPT_DESCRIPTION_MAX"
        rows="2"
        hide-details
      />

      <VNumberInput
        v-model="sort"
        :label="t('llm_providers.prompts.group_form.sort')"
        :hint="t('llm_providers.prompts.sort_hint')"
        persistent-hint
        :min="0"
        :step="10"
        control-variant="stacked"
        inset
      />

      <div class="group-form__field">
        <span class="group-form__label">{{ t('llm_providers.prompts.group_form.look') }}</span>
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

      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
      <button type="submit" hidden />
    </form>

    <template #actions>
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="primary" variant="flat" :loading="saving" :disabled="!valid" @click="save">
        {{ creating ? t('common.action.add') : t('common.action.save') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.group-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.group-form__field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}

.group-form__label {
  font-size: 12px;
  color: var(--text-muted);
}
</style>
