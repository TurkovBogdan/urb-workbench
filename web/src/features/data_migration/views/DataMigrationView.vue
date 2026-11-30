<script setup lang="ts">
// The migration page: the researches of urb-research brought in from its full snapshot (`.urbk`).
//
// Entering starts nothing and asks nothing. The person drops or picks the file: it goes up with a
// progress bar into the module's temporary folder, past the file storage, and the page shows its
// name and size. The import starts by the button: the server checks the archive whole, takes a copy
// of the installation and answers the plan; then the page sends the pieces one by one
// (`runner.ts`), and the counters of every table grow after each answer. Leaving the page stops the
// import after the piece in flight — or before its first one, while the check and the copy are
// taken: under the global KeepAlive the page is not unmounted, so the stop rides `onDeactivated`.
// Starting again takes the same file and finishes what is left: what landed before is skipped.
// When the import is over, the server removes the file.
import { computed, onBeforeUnmount, onDeactivated, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconInfoCircle, IconPlayerPlay, IconPlayerStop } from '@tabler/icons-vue'

import Callout from '@/components/Callout.vue'
import TransferDropZone from '@/components/transfer/TransferDropZone.vue'
import { sizeText } from '@/components/transfer/types'
import PageHeader from '@/layout/components/PageHeader.vue'
import PageLayout from '@/layout/templates/PageLayout.vue'
import { ApiError } from '@/api/client/internal'
import { errorText } from '@/api/errorText'
import { fmtDateTime } from '@/shared/utils/date'

import {
  dropUpload,
  sendPiece,
  startRun,
  uploadArchive,
  type ArchiveInfo,
  type PieceResult,
  type PlannedTable,
  type UploadedArchive,
} from '../api'
import { createPieceRunner, type PieceRunner } from '../runner'

const { t, locale } = useI18n()

const EXTENSION = '.urbk'

type Phase = 'idle' | 'uploading' | 'ready' | 'starting' | 'running' | 'stopped' | 'finished' | 'failed'

interface TableCount {
  processed: number
  added: number
  skipped: number
  missing: number
  dangling: number
}

const phase = ref<Phase>('idle')
const upload = ref<UploadedArchive | null>(null)
const uploading = ref<{ name: string; size: number; percent: number } | null>(null)
const uploadError = ref<string | null>(null)
const runError = ref<string | null>(null)
const runCode = ref('')
const backup = ref<string | null>(null)
const archive = ref<ArchiveInfo | null>(null)
const plan = ref<PlannedTable[]>([])
const counts = ref(new Map<string, TableCount>())

const busy = computed(() => phase.value === 'starting' || phase.value === 'running')
const totalRows = computed(() => plan.value.reduce((sum, table) => sum + table.total, 0))
const processedRows = computed(() => total('processed'))
const progress = computed(() =>
  totalRows.value ? Math.min(100, (processedRows.value / totalRows.value) * 100) : 0,
)
const canStart = computed(() => upload.value !== null && !busy.value && phase.value !== 'uploading')

function total(key: keyof TableCount): number {
  return [...counts.value.values()].reduce((sum, count) => sum + count[key], 0)
}

// The plan's tables with what the import did of each so far; `count` is `null` until it is reached.
const tables = computed(() =>
  plan.value.map((table) => ({ ...table, count: counts.value.get(table.table) ?? null })),
)

// Counts run to six figures: grouped by the interface language, they read at a glance.
function num(value: number): string {
  return value.toLocaleString(locale.value)
}

function remember(piece: PieceResult) {
  if (piece.table === null) return
  const before = counts.value.get(piece.table) ?? {
    processed: 0,
    added: 0,
    skipped: 0,
    missing: 0,
    dangling: 0,
  }
  counts.value = new Map(counts.value).set(piece.table, {
    processed: before.processed + piece.processed,
    added: before.added + piece.added,
    skipped: before.skipped + piece.skipped,
    missing: before.missing + piece.missing,
    dangling: before.dangling + piece.dangling,
  })
}

// The runner of the import under way: a new one for every start, so a stop holds until it is over.
let runner: PieceRunner | null = null

function stopRun() {
  runner?.stop()
}

async function onFile(file: File) {
  uploadError.value = null
  runError.value = null
  const previous = upload.value
  upload.value = null
  if (previous) void dropUpload(previous.upload_id).catch(() => undefined)
  resetRun()
  uploading.value = { name: file.name, size: file.size, percent: 0 }
  phase.value = 'uploading'
  try {
    upload.value = await uploadArchive(file, (loaded, size) => {
      if (uploading.value) uploading.value.percent = size ? Math.round((loaded / size) * 100) : 0
    })
    phase.value = 'ready'
  } catch (e) {
    uploadError.value = errorText(e)
    phase.value = 'idle'
  } finally {
    uploading.value = null
  }
}

async function chooseAnother() {
  const previous = upload.value
  upload.value = null
  resetRun()
  phase.value = 'idle'
  if (previous) await dropUpload(previous.upload_id).catch(() => undefined)
}

function resetRun() {
  runCode.value = ''
  backup.value = null
  archive.value = null
  plan.value = []
  counts.value = new Map()
}

async function start() {
  if (!upload.value) return
  runError.value = null
  resetRun()
  // Made before the check and the copy are asked for: leaving the page meanwhile stops this run.
  const current = createPieceRunner(() => sendPiece(runCode.value, { report: false }), remember)
  runner = current
  phase.value = 'starting'
  try {
    const answer = await startRun(upload.value.upload_id, { report: false })
    runCode.value = answer.code
    backup.value = answer.backup
    archive.value = answer.archive
    plan.value = answer.tables
    phase.value = 'running'
    phase.value = await current.run()
    // The server removes the file once the import is over.
    if (phase.value === 'finished') upload.value = null
  } catch (e) {
    // A refused archive is removed on the server, and an upload it no longer knows cannot be
    // started again: the person picks the file anew.
    runError.value = errorText(e)
    if (uploadIsGone(e)) upload.value = null
    phase.value = 'failed'
  }
}

function uploadIsGone(e: unknown): boolean {
  const code = e instanceof ApiError ? (e.code ?? '') : ''
  return code.startsWith('data_migration.archive.') || code === 'transfer_upload_not_found'
}

onDeactivated(stopRun)
onBeforeUnmount(stopRun)

function tableLabel(table: string): string {
  return t(`data_migration.table.${table}`)
}

// A stopped import goes on from where it is; a failed one is started again.
const startLabel = computed(() => {
  if (phase.value === 'stopped') return t('data_migration.action.resume')
  if (phase.value === 'failed') return t('data_migration.action.retry')
  return t('data_migration.action.start')
})
</script>

<template>
  <PageLayout>
    <PageHeader :title="t('data_migration.page.title')" :description="t('data_migration.page.description')">
      <template #actions>
        <VBtn v-if="phase === 'running'" variant="outlined" :prepend-icon="IconPlayerStop" @click="stopRun">
          {{ t('data_migration.action.stop') }}
        </VBtn>
        <VBtn
          color="primary"
          variant="flat"
          :prepend-icon="IconPlayerPlay"
          :loading="busy"
          :disabled="!canStart"
          @click="start"
        >
          {{ startLabel }}
        </VBtn>
      </template>
    </PageHeader>

    <div class="migration">
      <Callout :icon="IconInfoCircle" :title="t('data_migration.panel.title')">
        {{ t('data_migration.panel.text') }}
      </Callout>

      <template v-if="!upload && !busy">
        <div v-if="uploading" class="migration__upload">
          <div class="migration__file">{{ uploading.name }} · {{ sizeText(uploading.size, locale) }}</div>
          <VProgressLinear :model-value="uploading.percent" color="primary" height="6" rounded />
          <div class="migration__note">{{ t('common.transfer.step.upload', { percent: uploading.percent }) }}</div>
        </div>
        <TransferDropZone
          v-else
          :extension="EXTENSION"
          :lead="t('data_migration.drop_lead')"
          @file="onFile"
        />
        <VAlert v-if="uploadError" type="error" variant="tonal" density="compact">{{ uploadError }}</VAlert>
      </template>

      <div v-if="upload" class="migration__passport">
        <div class="migration__file">{{ upload.file_name }} · {{ sizeText(upload.size, locale) }}</div>
        <VBtn variant="text" size="small" :disabled="busy" @click="chooseAnother">
          {{ t('common.transfer.another_file') }}
        </VBtn>
      </div>

      <div v-if="archive" class="migration__archive">
        {{
          t('data_migration.archive', {
            at: fmtDateTime(archive.created_at),
            version: archive.app_version,
            install: archive.install_id,
          })
        }}
      </div>

      <div v-if="tables.length" class="migration__counters">
        <div v-for="row in tables" :key="row.table" class="counter">
          <div class="counter__label">{{ tableLabel(row.table) }}</div>
          <div class="counter__total">{{ num(row.total) }}</div>
          <!-- A table is counted once a piece of it has come back: before that, and for the tables
               a stopped or refused import never reached, a word rather than a zero. -->
          <div v-if="row.count" class="counter__done">
            <span>{{ t('data_migration.counter.added', { n: num(row.count.added) }) }}</span>
            <span v-if="row.count.skipped">
              {{ t('data_migration.counter.skipped', { n: num(row.count.skipped) }) }}
            </span>
            <span v-if="row.count.missing" class="counter__missing">
              {{ t('data_migration.counter.missing', { n: num(row.count.missing) }) }}
            </span>
            <span v-if="row.count.dangling" class="counter__missing">
              {{ t('data_migration.counter.dangling', { n: num(row.count.dangling) }) }}
            </span>
          </div>
          <div v-else class="counter__done">{{ t('data_migration.counter.not_reached') }}</div>
        </div>
      </div>

      <div v-if="phase !== 'idle' && phase !== 'uploading' && phase !== 'ready'" class="migration__run">
        <VProgressLinear
          v-if="busy"
          :model-value="progress"
          :indeterminate="phase === 'starting'"
          color="primary"
          height="6"
          rounded
        />
        <div class="migration__status" :class="`migration__status--${phase}`">
          <template v-if="phase === 'starting'">{{ t('data_migration.status.starting') }}</template>
          <template v-else-if="phase === 'failed'">{{ runError }}</template>
          <template v-else>
            {{
              t(`data_migration.status.${phase}`, {
                done: num(processedRows),
                total: num(totalRows),
                added: num(total('added')),
                skipped: num(total('skipped')),
                missing: num(total('missing')),
              })
            }}
          </template>
        </div>
        <div v-if="phase === 'failed' && processedRows" class="migration__note">
          {{ t('data_migration.status.partial', { done: num(processedRows), added: num(total('added')) }) }}
        </div>
        <div v-if="backup" class="migration__note">
          {{ t('data_migration.backup') }} <span class="migration__mono">{{ backup }}</span>
        </div>
      </div>
    </div>
  </PageLayout>
</template>

<style scoped>
.migration {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 1100px;
}

.migration__upload,
.migration__run {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.migration__passport {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
}

.migration__file {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
  word-break: break-all;
}

.migration__archive {
  font-size: 12px;
  color: var(--text-muted);
}

.migration__counters {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 12px;
}

.counter {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
}

.counter__label {
  font-size: 12px;
  color: var(--text-muted);
}

.counter__total {
  font-family: var(--font-mono);
  font-size: 22px;
  font-weight: 600;
  line-height: 1.1;
  color: var(--text);
}

/* What the import did sits under the rows, a step quieter: the rows are what the archive holds,
   the counts are what landed of them. */
.counter__done {
  display: flex;
  flex-direction: column;
  font-size: 13px;
  color: var(--text-muted);
}

.counter__missing {
  color: var(--warn);
}

.migration__status {
  font-size: 13px;
  color: var(--text);
}

.migration__status--finished { color: var(--success); }
.migration__status--failed { color: var(--error); }

.migration__note {
  font-size: 12px;
  color: var(--text-muted);
}

/* A path reads as an identifier, without the accent the document's `code` carries. */
.migration__mono {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text);
  word-break: break-all;
}
</style>
