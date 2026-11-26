<script setup lang="ts">
// A group's card: title, description, position, icon and colour. One dialog for creating and
// editing — the fields and checks are shared, the difference is two places (the title and the
// handler called); `group === null` — creating.
//
// The form keeps ITS OWN copy of the values, synced on opening: an edit must not change the card in
// the list before it is saved, and cancelling must leave the list untouched.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import IconColorPicker from '@/components/IconColorPicker.vue'
import { errorText } from '@/api/errorText'
import { colorNames, colorVarsByName } from '@/shared/colors'
import { iconByName, iconNames } from '@/shared/icons'

import { createGroup, DESCRIPTION_MAX, TITLE_MAX, updateGroup, type GroupBody, type GroupRow } from '../api'

// A new group's position — the backend's default too. Shown as a number rather than hidden in the
// handler's default: the position takes part in the order, and the person should see where the
// group lands before saving.
const SORT_DEFAULT = 500

const open = defineModel<boolean>({ required: true })

const props = defineProps<{ group: GroupRow | null }>()
const emit = defineEmits<{ saved: [] }>()

const { t } = useI18n()

const icons = iconNames()
const colors = colorNames()

const title = ref('')
const description = ref('')
const icon = ref<string | null>(null)
const color = ref<string | null>(null)
const sort = ref(SORT_DEFAULT)
const saving = ref(false)
const error = ref<string | null>(null)

const creating = computed(() => props.group === null)

watch(() => [open.value, props.group] as const, ([isOpen, group]) => {
  if (!isOpen) return
  title.value = group?.title ?? ''
  description.value = group?.description ?? ''
  icon.value = group?.icon || null
  color.value = group?.color || null
  sort.value = group?.sort ?? SORT_DEFAULT
  error.value = null
}, { immediate: true })

async function save() {
  if (!title.value.trim()) return
  saving.value = true
  error.value = null
  const body: GroupBody = {
    title: title.value.trim(),
    description: description.value.trim(),
    icon: icon.value ?? '',
    color: color.value ?? '',
    sort: sort.value,
  }
  try {
    // The refusal is shown HERE, next to the button: the dialog stays open with what was typed,
    // and a toast would take the message out of sight.
    await (props.group
      ? updateGroup(props.group.code, body, { report: false })
      : createGroup(body, { report: false }))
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
    :title="creating ? t('research.group.form.create_title') : t('research.group.form.title')"
    :description="props.group?.code"
    size="base"
    :persistent="saving"
    :close-disabled="saving"
  >
    <!-- What it is (title, description) → where it lands (position) → how it looks (icon). The
         picker is last: it is the tallest, and nothing above it should jump. -->
    <div class="group-form">
      <VTextField
        v-model="title"
        :label="t('research.group.form.name')"
        variant="outlined"
        density="comfortable"
        :maxlength="TITLE_MAX"
        hide-details
        autofocus
      />

      <VTextarea
        v-model="description"
        :label="t('research.group.form.description')"
        variant="outlined"
        density="comfortable"
        rows="2"
        auto-grow
        :maxlength="DESCRIPTION_MAX"
        hide-details
      />

      <VNumberInput
        v-model="sort"
        :label="t('research.group.form.sort')"
        variant="outlined"
        density="comfortable"
        :min="0"
        :max="9999"
        :hint="t('research.group.form.sort_hint')"
        persistent-hint
      />

      <div class="group-form__field">
        <span class="group-form__label">{{ t('research.group.form.look') }}</span>
        <!-- Three rows and the edge of a fourth: the cut row is the sign that the list scrolls. -->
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
    </div>

    <template #actions>
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn
        color="primary"
        variant="flat"
        :loading="saving"
        :disabled="!title.trim()"
        @click="save"
      >
        {{ creating ? t('common.action.add') : t('common.action.save') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.group-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* The caption sits closer to its field than the fields to each other — otherwise it reads as the
   heading of the whole block. */
.group-form__field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.group-form__label {
  font-size: 12px;
  color: var(--text-muted);
}
</style>
