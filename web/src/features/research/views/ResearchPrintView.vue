<script setup lang="ts">
// A research's print page: its body alone on a sheet (`PrintDocument`), the address "Export to PDF"
// of the research's page prints in a hidden frame. Read only — nothing here edits the research.
import { computed, onActivated, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'

import PrintDocument, { type PrintedDocument } from '@/components/PrintDocument.vue'
import { errorText } from '@/api/errorText'
import { fmtDateTime } from '@/shared/utils/date'

import { getResearch, type ResearchDetail } from '../api'

const { t } = useI18n()
const route = useRoute()

const research = ref<ResearchDetail | null>(null)
const error = ref('')

// The sheet is printed once, in a frame of its own, and loading here covers that one display.
// Opened in the app's own tab it may come back for another research: it starts empty then, not
// with the previous one.
onActivated(async () => {
  research.value = null
  error.value = ''
  try {
    research.value = await getResearch(String(route.params.code ?? ''), { report: false })
  } catch (e) {
    error.value = errorText(e)
  }
})

const printed = computed<PrintedDocument | null>(() => {
  const doc = research.value
  if (!doc) return null
  return {
    title: doc.title,
    description: doc.description,
    meta: [
      doc.code,
      ...(doc.group_code ? [doc.group_name] : []),
      t('common.print.updated', { date: fmtDateTime(doc.updated_at) }),
    ],
    body: doc.body,
  }
})
</script>

<template>
  <PrintDocument :document="printed" :error="error" />
</template>
