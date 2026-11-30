<script setup lang="ts">
// Importing a handbook from a `.uhdb` archive: the file, the plan, the import, and whether to
// mount it into the current workspace.
//
// The archive carries no mounts — they are one installation's layout. The switch above the zone is
// their place here: on, the handbook comes in mounted into the workspace the person works in; off,
// it waits in «Available» for whoever mounts it. A handbook already mounted here keeps its mount.
//
// Conflicts are the handbook and its pages whose codes are taken here; a taken path is not one —
// the copy takes the next free one, and the plan says so before the button.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import Callout from '@/components/Callout.vue'
import TransferConflicts from '@/components/transfer/TransferConflicts.vue'
import TransferDropZone from '@/components/transfer/TransferDropZone.vue'
import TransferNotices from '@/components/transfer/TransferNotices.vue'
import TransferPassport from '@/components/transfer/TransferPassport.vue'
import { sizeText, type TransferConflict } from '@/components/transfer/types'
import { useTransferImport } from '@/composables/useTransferImport'
import { pushToast } from '@/composables/useToasts'
import { useWorkspaceContextStore } from '@/features/workspace/stores/workspace-context.store'

import {
  analyzeHandbookImport,
  applyHandbookImport,
  cancelHandbookImport,
  uploadHandbookArchive,
  type HandbookImportPlan,
  type HandbookImportReport,
} from '../api'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{
  /** The current workspace — where the handbook is mounted if the person wants it; '' — none. */
  workspace: string
}>()

const emit = defineEmits<{ imported: [report: { code: string; mounted: boolean }] }>()

const { t, locale } = useI18n()
const context = useWorkspaceContextStore()

const EXTENSION = '.uhdb'

const mount = ref(true)
const workspaceTitle = computed(() => context.currentWorkspace?.title ?? '')

const flow = useTransferImport<HandbookImportPlan, HandbookImportReport>({
  upload: uploadHandbookArchive,
  analyze: analyzeHandbookImport,
  apply: (uploadId, decisions, planToken) =>
    applyHandbookImport(uploadId, {
      workspace: mount.value && props.workspace ? props.workspace : null,
      decisions,
      plan_token: planToken,
    }),
  cancel: cancelHandbookImport,
})

const { phase, plan, choices, error, progress, planChanged, ready, busy, fileName, fileSize } = flow

watch(open, (isOpen) => {
  if (isOpen) mount.value = Boolean(props.workspace)
  else void flow.discard()
}, { immediate: true })

const summary = computed(() => {
  const p = plan.value
  if (!p) return ''
  return [
    p.root.path,
    t('handbook.transfer.summary.pages', p.counts.pages),
    t('handbook.transfer.summary.deleted', p.counts.deleted_pages),
    t('handbook.transfer.summary.files', p.counts.files),
  ].join(' · ')
})

function entityLabel(entity: string): string {
  return t(`handbook.transfer.entity.${entity}`)
}

function reasonText(conflict: TransferConflict): string {
  return conflict.reason ? t(`handbook.transfer.reason.${conflict.reason}`, conflict.reason_params) : ''
}

function describe(conflict: TransferConflict): string {
  const local = conflict.local
  const deleted = local.deleted ? ` ${t('handbook.transfer.local.deleted')}` : ''
  if (local.kind === 'handbook') return t('handbook.transfer.local.handbook', { title: local.title, path: local.path ?? '' }) + deleted
  if (local.kind === 'page') {
    return local.holder_title
      ? t('handbook.transfer.local.page', { title: local.title, handbook: local.holder_title }) + deleted
      : t('handbook.transfer.local.page_alone', { title: local.title }) + deleted
  }
  return t('handbook.transfer.local.file', { size: sizeText(conflict.dates.local.size, locale.value) })
}

const notices = computed(() => {
  const p = plan.value
  if (!p) return []
  // The copy a «replace» brings cannot take the path the handbook here holds: it gets the next
  // free one. The copy moves only off a path a live handbook here holds: a handbook here in the
  // bin holds none, a page holding the code holds no handbook path, a copy coming in the bin
  // needs none.
  const copied = choices.value[p.root.code] === 'replace'
    && !p.root.deleted
    && p.conflicts.some((c) => c.id === p.root.code && c.local.kind === 'handbook' && !c.local.deleted)
    && !p.notices.repathed.some((row) => row.entity === 'handbook')
    ? [`${p.root.title}: ${p.root.path} → ${t('handbook.transfer.notice.free_path')}`]
    : []
  return [
    {
      key: 'repathed',
      title: t('handbook.transfer.notice.repathed'),
      lines: [
        ...p.notices.repathed.map((row) => `${row.title}: ${row.from} → ${row.to || t('handbook.transfer.notice.free_path')}`),
        ...copied,
      ],
    },
    {
      key: 'recoded',
      title: t('handbook.transfer.notice.recoded'),
      lines: p.notices.recoded.map((row) => `${entityLabel(row.entity)}: ${row.title || row.from} — ${row.from} → ${row.to}`),
    },
    { key: 'dangling', title: t('handbook.transfer.notice.dangling'), lines: p.notices.dangling_refs },
  ]
})

async function apply(): Promise<void> {
  const report = await flow.apply()
  if (!report) return
  open.value = false
  pushToast(t('handbook.transfer.done', { title: report.handbook.title }), 'success')
  emit('imported', { code: report.handbook.code, mounted: report.mounted })
}
</script>

<template>
  <AppDialog
    v-model="open"
    :title="t('handbook.transfer.title')"
    :description="t('handbook.transfer.description')"
    size="base"
    scrollable
    :persistent="busy"
    :close-disabled="busy"
  >
    <div class="handbook-import">
      <VSwitch
        v-if="workspace"
        v-model="mount"
        :label="t('handbook.transfer.mount', { workspace: workspaceTitle })"
        :disabled="phase === 'apply'"
        color="primary"
        density="compact"
        hide-details
      />
      <Callout v-else tone="muted">{{ t('handbook.transfer.no_workspace') }}</Callout>

      <template v-if="phase === 'pick'">
        <TransferDropZone :extension="EXTENSION" :lead="t('handbook.transfer.drop_lead')" @file="flow.start" />
        <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
      </template>

      <div v-else-if="phase === 'upload' || phase === 'analyze'" class="handbook-import__reading">
        <div class="handbook-import__file">{{ fileName }} · {{ sizeText(fileSize, locale) }}</div>
        <VProgressLinear
          :model-value="phase === 'upload' ? progress : undefined"
          :indeterminate="phase === 'analyze'"
          color="primary"
          rounded
        />
        <div class="handbook-import__step">
          {{ phase === 'upload' ? t('common.transfer.step.upload', { percent: progress }) : t('common.transfer.step.analyze') }}
        </div>
      </div>

      <template v-else-if="plan">
        <TransferPassport :archive="plan.archive" :title="plan.root.title" :summary="summary" />

        <Callout v-if="planChanged" tone="warn">{{ t('common.transfer.plan_changed') }}</Callout>

        <TransferConflicts
          v-if="plan.conflicts.length"
          :conflicts="plan.conflicts"
          :choices="choices"
          :entity-label="entityLabel"
          :reason-text="reasonText"
          :describe="describe"
          :disabled="phase === 'apply'"
          @choose="flow.pick"
          @choose-all="flow.pickAll"
        />
        <Callout v-else tone="muted">{{ t('handbook.transfer.no_conflicts') }}</Callout>

        <TransferNotices :buckets="notices" />

        <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>

        <div>
          <VBtn variant="text" size="small" :disabled="phase === 'apply'" @click="flow.discard">
            {{ t('common.transfer.another_file') }}
          </VBtn>
        </div>
      </template>
    </div>

    <template #actions>
      <VBtn variant="text" :disabled="phase === 'apply'" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="primary" variant="flat" :disabled="!ready" :loading="phase === 'apply'" @click="apply">
        {{ t('common.transfer.import') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.handbook-import {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.handbook-import__reading {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 0;
}

.handbook-import__file {
  font-size: 14px;
  color: var(--text);
  overflow-wrap: anywhere;
}

.handbook-import__step {
  font-size: 12px;
  color: var(--text-muted);
}
</style>
