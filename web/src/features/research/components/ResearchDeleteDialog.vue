<script setup lang="ts">
// Sending a research to the trash. Everything under it goes along, so the dialog does not just ask
// "sure?" — it lists what goes with it: the list row has the counters already, and they are the
// honest answer to "how much is in there".
//
// `ConfirmDialog` asks, this component deletes: on a refusal the dialog stays open with the error in
// place rather than vanishing and leaving the person to guess.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { errorText } from '@/api/errorText'

import { deleteResearch, type ResearchListRow } from '../api'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{ research: ResearchListRow | null }>()
const emit = defineEmits<{ deleted: [] }>()

const { t, locale } = useI18n()

const busy = ref(false)
const error = ref<string | null>(null)

/** An empty research goes without the list — there is nothing to list. */
const goesAlong = computed(() => {
  const row = props.research
  if (!row) return []
  return [
    { key: 'areas', count: row.area_count },
    { key: 'queries', count: row.query_count },
    { key: 'sources', count: row.document_count },
  ].filter((entry) => entry.count > 0)
})

watch(open, (isOpen) => {
  if (isOpen) error.value = null
})

async function remove() {
  if (!props.research) return
  busy.value = true
  error.value = null
  try {
    await deleteResearch(props.research.code, { report: false })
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
  <ConfirmDialog
    v-model="open"
    :title="t('research.research.delete.title')"
    :confirm-label="t('research.research.delete.submit')"
    :loading="busy"
    @confirm="remove"
  >
    <div class="research-delete">
      <p class="research-delete__text">
        {{ t('research.research.delete.text', { title: props.research?.title ?? '' }) }}
      </p>

      <ul v-if="goesAlong.length" class="research-delete__along">
        <li v-for="entry in goesAlong" :key="entry.key">
          {{ t(`research.research.delete.along.${entry.key}`, { count: entry.count.toLocaleString(locale) }) }}
        </li>
      </ul>

      <p class="research-delete__note">{{ t('research.research.delete.reversible') }}</p>

      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
    </div>
  </ConfirmDialog>
</template>

<style scoped>
.research-delete {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.research-delete__text {
  margin: 0;
}

/* A list, not a comma-separated line: the amount is read at one glance. */
.research-delete__along {
  margin: 0;
  padding-left: 18px;
}

.research-delete__note {
  margin: 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--text-muted);
}
</style>
