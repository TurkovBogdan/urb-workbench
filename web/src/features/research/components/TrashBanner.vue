<script setup lang="ts">
// An entity in the trash says so with a full-width banner, not a badge: while it is there nothing
// on its page can be changed, and the person should learn that before running into a locked field.
// The way out is on the banner itself — restore, or delete for good after a confirmation.
//
// A source has no trash of its own (it comes back with its query, area or research): its banner
// only says where it went (`entity` unset).
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconFlame, IconRestore } from '@tabler/icons-vue'

import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { errorText } from '@/api/errorText'

import { purgeEntity, restoreEntity, type TrashEntity } from '../api'

const props = defineProps<{
  /** What the banner says. */
  text: string
  /** What is lost for good — the confirmation's text. */
  purgeText?: string
  entity?: TrashEntity
  code?: string
}>()

const emit = defineEmits<{ restored: []; purged: [] }>()

const { t } = useI18n()

const restoring = ref(false)
const purgeOpen = ref(false)
const purging = ref(false)
const purgeError = ref<string | null>(null)

// A refused restore is the client's toast: there is no dialog here to hold the message, and the
// banner stays — the entity is still in the trash.
async function restore() {
  if (!props.entity || !props.code || restoring.value) return
  restoring.value = true
  try {
    await restoreEntity(props.entity, props.code)
    emit('restored')
  } catch {
    // The toast has said it.
  } finally {
    restoring.value = false
  }
}

watch(purgeOpen, (isOpen) => {
  if (isOpen) purgeError.value = null
})

async function purge() {
  if (!props.entity || !props.code) return
  purging.value = true
  purgeError.value = null
  try {
    await purgeEntity(props.entity, props.code, { report: false })
    purgeOpen.value = false
    emit('purged')
  } catch (e) {
    purgeError.value = errorText(e)
  } finally {
    purging.value = false
  }
}
</script>

<template>
  <VAlert type="warning" variant="tonal" density="compact" class="trash-banner">
    {{ props.text }}
    <template v-if="props.entity" #append>
      <div class="trash-banner__actions">
        <VBtn size="small" variant="text" :loading="restoring" :disabled="purging" @click="restore">
          <template #prepend><IconRestore :size="16" /></template>
          {{ t('research.trash.restore') }}
        </VBtn>
        <VBtn size="small" variant="text" color="error" :disabled="restoring" @click="purgeOpen = true">
          <template #prepend><IconFlame :size="16" /></template>
          {{ t('research.trash.purge') }}
        </VBtn>
      </div>
    </template>
  </VAlert>

  <ConfirmDialog
    v-if="props.entity"
    v-model="purgeOpen"
    :title="t('research.trash.purge_title')"
    :confirm-label="t('research.trash.purge')"
    :loading="purging"
    @confirm="purge"
  >
    {{ props.purgeText }}
    <VAlert v-if="purgeError" type="error" variant="tonal" density="compact" class="mt-3">
      {{ purgeError }}
    </VAlert>
  </ConfirmDialog>
</template>

<style scoped>
.trash-banner {
  margin-bottom: 16px;
}

.trash-banner__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
</style>
