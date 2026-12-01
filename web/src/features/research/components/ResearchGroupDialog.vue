<script setup lang="ts">
// A research's group: put it into one or move it to another. One dialog for both — the field is
// the same, only the title differs. Taking it out of the group is not here: there is nothing to
// pick, it is its own confirmation.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import GroupSelect from './GroupSelect.vue'
import { setResearchGroup } from '../api'

const open = defineModel<boolean>({ required: true })

// The dialog needs only the name, the code and the current group: a list row and a research's
// detail are different objects with the same answer to this question.
const props = defineProps<{
  research: { code: string; title: string; group_code: string | null } | null
}>()
const emit = defineEmits<{ saved: [] }>()

const { t } = useI18n()

const groupCode = ref<string | null>(null)
const saving = ref(false)
const error = ref<string | null>(null)

const filing = computed(() => !props.research?.group_code)

/** The same group changes nothing — there is nothing to save. */
const unchanged = computed(() => groupCode.value === (props.research?.group_code ?? null))

watch(open, (isOpen) => {
  if (!isOpen) return
  groupCode.value = props.research?.group_code ?? null
  error.value = null
})

async function save() {
  if (!props.research || !groupCode.value || unchanged.value) return
  saving.value = true
  error.value = null
  try {
    // The refusal is shown HERE: the dialog stays open with the group picked.
    await setResearchGroup(props.research.code, groupCode.value, { report: false })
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
    :title="filing ? t('research.research.group.file_title') : t('research.research.group.move_title')"
    :description="props.research?.title"
    size="narrow"
    :persistent="saving"
    :close-disabled="saving"
  >
    <div class="research-group">
      <GroupSelect
        v-model="groupCode"
        :label="t('research.research.group.field')"
        autofocus
      />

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
        :disabled="!groupCode || unchanged"
        @click="save"
      >
        {{ t('common.action.save') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.research-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
</style>
