<script setup lang="ts">
// The whole "Sources" section: a heading with the counter, the table and fetching the material
// again — one row from its menu, many from the plan's dialog.
//
// Shared by a research and an area together with its parts, not just the table: the pages show and
// fix their sources alike, and apart the three parts would drift in small things.
//
// The rows come as a prop: the page's store owns them — the page's search runs over them too.
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconRefresh } from '@tabler/icons-vue'

import SectionHeader from '@/components/SectionHeader.vue'

import DocumentsTable from './DocumentsTable.vue'
import SourcesRefetchDialog from './SourcesRefetchDialog.vue'
import { useSourcesRefetch } from '../composables/useSourcesRefetch'
import type { SourceDocumentRow, SourcesLevel } from '../api'

const props = defineProps<{
  items: SourceDocumentRow[]
  loading?: boolean
  /** Whose section it is — what the plan of the many takes in. */
  level: SourcesLevel
  code: string
  /** The owner is in the trash: nothing here is fetched again. */
  readonly?: boolean
}>()

/** Material came — the page reads the section again: it is not fixed row by row. */
const emit = defineEmits<{ reload: [] }>()

const { t } = useI18n()

const { refetchingCode, refetchOneSource } = useSourcesRefetch(() => emit('reload'))

// The button shows when something to fix is in sight; how much is missing on the whole level, the
// dialog counts itself — the section shows rows narrowed by the page's search.
const hasBroken = computed(() => !props.readonly && props.items.some((item) => item.status === 'error'))

const bulkOpen = ref(false)
</script>

<template>
  <SectionHeader :title="t('research.doc.section')" :count="items.length">
    <template #right>
      <VBtn
        v-if="hasBroken"
        variant="tonal"
        size="small"
        :prepend-icon="IconRefresh"
        @click="bulkOpen = true"
      >
        {{ t('research.doc.action.refetch_broken') }}
      </VBtn>
    </template>
  </SectionHeader>

  <DocumentsTable
    :items="items"
    :loading="loading"
    :refetching-code="refetchingCode"
    :readonly="readonly"
    @refetch-one="refetchOneSource"
  />

  <SourcesRefetchDialog
    v-model="bulkOpen"
    :level="level"
    :code="code"
    @done="emit('reload')"
  />
</template>
