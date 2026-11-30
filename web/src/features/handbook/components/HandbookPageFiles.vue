<script setup lang="ts">
// A handbook page's files — the shared files section (`AttachedFiles`) fed from the page: its list,
// its order, detaching. Only a page holds files, never the handbook itself, so the editor draws
// this for a page alone.
//
// Read by the page's code, and read again when the change feed says a file of this page moved
// (`handbook.file` carries the page in its refs). This tab's own edits do not come back through the
// feed: after a detach or an upload the list is read here; a reorder needs no read unless it was
// refused. This tab's own echoes are taken all the same: a file CREATED in the page's text field, a
// file UPDATED in the media panel of a picture shown full screen, a file DELETED from a picture's
// menu (a reorder or a detach of this section echoes too, and reads what the screen already shows).
//
// A file over the storage's ceiling is refused before it is sent (`pageFileRefuse`); the list counts
// as read (`ready`) only once this page's answer is in.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { ApiError } from '@/api/client/internal'
import { errorText } from '@/api/errorText'
import AttachedFiles, { type AttachedFile, type UploadFile } from '@/components/files/AttachedFiles.vue'
import { useChangeSubscription } from '@/composables/useChangeSubscription'
import type { Change } from '@/stores/changes'
import { useStorageStore } from '@/stores/storage'

import { detachPageFile, listPageFiles, reorderPageFiles, uploadPageFile, type PageFileRow } from '../api'
import { pageFileRefuse } from '../fileAttach'

const props = defineProps<{
  pageCode: string
  /** The page is deleted: its files are kept for the restore, read but not moved or detached. */
  disabled?: boolean
}>()

const { t } = useI18n()

// The ceiling is read while the section is on screen, before anything is dropped on it.
useStorageStore()

const rows = ref<PageFileRow[]>([])
const loaded = ref(false)

// A reply for a page the editor has already left is dropped: the same editor opens page after page.
async function load(): Promise<void> {
  const page = props.pageCode
  const fresh = await listPageFiles(page, { report: false }).catch(() => null)
  if (!fresh || page !== props.pageCode) return
  rows.value = fresh
  loaded.value = true
}

watch(() => props.pageCode, () => {
  rows.value = []
  loaded.value = false
  void load()
}, { immediate: true })

function concernsThisPage(change: Change): boolean {
  return change.ids.length === 0 || change.refs.includes(props.pageCode)
}

useChangeSubscription({
  entities: ['handbook.file'],
  match: concernsThisPage,
  onChange: () => { void load() },
  onResync: () => { void load() },
  own: true,
})

const files = computed<AttachedFile[]>(() => rows.value.map((row) => ({
  code: row.code,
  title: row.title,
  description: row.description,
  originalName: row.original_filename + row.original_extension,
  mime: row.mime,
  size: row.size,
})))

async function reorder(codes: string[]): Promise<void> {
  try {
    await reorderPageFiles(props.pageCode, codes)
  } catch {
    await load()
  }
}

async function detach(code: string): Promise<void> {
  try {
    await detachPageFile(props.pageCode, code)
  } finally {
    await load()
  }
}

// The upload INTO one page, made once per page: a file queued on this page goes here even if the
// editor has opened another page by its turn (`AttachedFiles`, `uploadQueue.ts`).
function uploadInto(page: string): UploadFile {
  return async (file, progress) => {
    try {
      const row = await uploadPageFile(page, file, { onProgress: (sent, total) => progress(total ? sent / total : 0) })
      if (page === props.pageCode) await load()
      return { ok: true, code: row.code }
    } catch (e) {
      if (e instanceof ApiError && e.code === 'handbook.file.already_attached') {
        const held = e.params?.file ? String(e.params.file) : undefined
        return { ok: false, calm: true, code: held, text: t('handbook.file.duplicate', { name: String(e.params?.name ?? file.name) }) }
      }
      return { ok: false, text: errorText(e) }
    }
  }
}

const upload = computed(() => uploadInto(props.pageCode))
</script>

<template>
  <AttachedFiles
    :files="files"
    :hint="t('handbook.file.hint')"
    :disabled="disabled"
    :upload="upload"
    :holder="pageCode"
    :refuse="pageFileRefuse"
    :ready="loaded"
    :drop-note="t('handbook.file.drop_page')"
    @reorder="reorder"
    @detach="detach"
  />
</template>
