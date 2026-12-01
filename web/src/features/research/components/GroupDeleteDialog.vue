<script setup lang="ts">
// Sending a group to the trash. An empty one goes on a question; for one with researches the
// researches' fate is decided first — taken out of the group, moved to another, or sent to the
// trash with it.
//
// The softest choice opens picked, not the last one: carrying the choice over would send the next
// group's researches to the trash on a reflex click.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import GroupSelect from './GroupSelect.vue'
import { deleteGroup, type GroupListRow, type ResearchesAction } from '../api'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{ group: GroupListRow | null }>()
const emit = defineEmits<{ deleted: [] }>()

const { t } = useI18n()

const action = ref<ResearchesAction>('detach')
const moveTo = ref<string | null>(null)
const busy = ref(false)
const error = ref<string | null>(null)

const count = computed(() => props.group?.research_count ?? 0)
const hasResearches = computed(() => count.value > 0)

const blocked = computed(() => hasResearches.value && action.value === 'move' && !moveTo.value)

watch(open, (isOpen) => {
  if (!isOpen) return
  action.value = 'detach'
  moveTo.value = null
  error.value = null
})

async function remove() {
  if (!props.group || blocked.value) return
  busy.value = true
  error.value = null
  try {
    // The refusal is shown in the dialog, not in a toast: the person looks here and decides here.
    await deleteGroup(
      props.group.code,
      hasResearches.value ? { researches: action.value, move_to: moveTo.value } : undefined,
      { report: false },
    )
    open.value = false
    emit('deleted')
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <AppDialog
    v-model="open"
    :title="t('research.group.delete.title')"
    :description="props.group?.title"
    size="narrow"
    :persistent="busy"
    :close-disabled="busy"
  >
    <div class="group-delete">
      <p class="group-delete__text">
        {{ hasResearches ? t('research.group.delete.with_researches', count) : t('research.group.delete.empty') }}
      </p>

      <VRadioGroup v-if="hasResearches" v-model="action" hide-details density="compact">
        <VRadio :label="t('research.group.delete.action.detach')" value="detach" />
        <VRadio :label="t('research.group.delete.action.move')" value="move" />
        <VRadio :label="t('research.group.delete.action.delete')" value="delete" />
      </VRadioGroup>

      <!-- The group being deleted is not offered: there is no moving onto it. -->
      <GroupSelect
        v-if="hasResearches && action === 'move'"
        v-model="moveTo"
        :label="t('research.group.delete.move_to')"
        :exclude="props.group?.code"
      />

      <p v-if="hasResearches && action === 'delete'" class="group-delete__note">
        {{ t('research.group.delete.researches_to_trash') }}
      </p>

      <!-- Reversibility on its own muted line: not a warning, but what takes the fear out of the
           button. -->
      <p class="group-delete__note">{{ t('research.group.delete.reversible') }}</p>

      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
    </div>

    <template #actions>
      <VBtn variant="text" :disabled="busy" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="error" variant="flat" :loading="busy" :disabled="blocked" @click="remove">
        {{ t('research.group.delete.submit') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.group-delete {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.group-delete__text {
  margin: 0;
  font-size: 14px;
  line-height: 1.5;
  color: var(--text);
}

.group-delete__note {
  margin: 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--text-muted);
}
</style>
