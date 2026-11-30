<script setup lang="ts">
// The error repair page: the codes quoted in every text brought to the current words.
//
// Entering starts nothing — the page reads how many rows each kind holds and shows them. The run
// starts by the button: the server takes a copy of the installation and answers the plan, then the
// page sends the pieces one by one (`runner.ts`) and the counters of fixes grow after each. Leaving
// the page stops the run after the piece in flight — or before its first one, if the copy is still
// being taken: under the global KeepAlive the page is not unmounted, so the stop rides
// `onDeactivated`. The outcome — the counters, the copy's path, the texts left as they were —
// stays on the page until the next run.
import { computed, onActivated, onBeforeUnmount, onDeactivated, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconInfoCircle, IconPlayerPlay, IconPlayerStop } from '@tabler/icons-vue'

import Callout from '@/components/Callout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import PageLayout from '@/layout/templates/PageLayout.vue'
import { errorText } from '@/api/errorText'

import { getOverview, sendPiece, startRun, type PieceResult, type SkippedText } from '../api'
import { createPieceRunner, type PieceRunner } from '../runner'

const { t } = useI18n()

type Phase = 'idle' | 'copying' | 'running' | 'stopped' | 'finished' | 'failed'

const loading = ref(true)
const loadError = ref<string | null>(null)
const contentVersion = ref<number | null>(null)
// The kinds in the server's order with their rows; the run's plan replaces the overview's.
const kinds = ref<{ kind: string; total: number }[]>([])

const phase = ref<Phase>('idle')
const runError = ref<string | null>(null)
const runCode = ref('')
const backup = ref<string | null>(null)
const fixed = ref(new Map<string, number>())
const processed = ref(new Map<string, number>())
const skipped = ref<SkippedText[]>([])
// The page itself is the KeepAlive child, so its own hooks say whether it is on the screen.
let onScreen = false

const busy = computed(() => phase.value === 'copying' || phase.value === 'running')
const totalRows = computed(() => kinds.value.reduce((sum, kind) => sum + kind.total, 0))
const processedRows = computed(() => sum(processed.value))
const fixedTotal = computed(() => sum(fixed.value))
const progress = computed(() =>
  totalRows.value ? Math.min(100, (processedRows.value / totalRows.value) * 100) : 0,
)

function sum(counts: Map<string, number>): number {
  return [...counts.values()].reduce((total, n) => total + n, 0)
}

function added(counts: Map<string, number>, kind: string, n: number): Map<string, number> {
  return new Map(counts).set(kind, (counts.get(kind) ?? 0) + n)
}

function remember(piece: PieceResult) {
  fixed.value = added(fixed.value, piece.kind, piece.fixed)
  processed.value = added(processed.value, piece.kind, piece.processed)
  if (piece.skipped.length) skipped.value = [...skipped.value, ...piece.skipped]
}

// The runner of the run under way: a new one for every run, so a stop holds until the run is over.
let runner: PieceRunner | null = null

function stopRun() {
  runner?.stop()
}

async function loadOverview() {
  loadError.value = null
  try {
    const overview = await getOverview({ report: false })
    contentVersion.value = overview.content_version
    kinds.value = overview.kinds
  } catch (e) {
    loadError.value = errorText(e)
  } finally {
    loading.value = false
  }
}

async function start() {
  runError.value = null
  runCode.value = ''
  backup.value = null
  skipped.value = []
  fixed.value = new Map()
  processed.value = new Map()
  // Made before the copy is asked for: leaving the page while it is taken stops this run too.
  const current = createPieceRunner(
    (kind, limit) => sendPiece(runCode.value, kind, limit, { report: false }),
    remember,
  )
  runner = current
  phase.value = 'copying'
  try {
    const plan = await startRun({ report: false })
    runCode.value = plan.code
    backup.value = plan.backup
    kinds.value = plan.kinds
    phase.value = 'running'
    phase.value = await current.run(plan.kinds)
  } catch (e) {
    // A refused copy or piece ends the run as a whole: the run is gone or the server is down, and
    // the next piece would only repeat the refusal.
    runError.value = errorText(e)
    phase.value = 'failed'
  }
  // The version the run left; the counters of fixes stay as the run made them. A page left
  // meanwhile asks nothing: it reads the overview when the person comes back.
  if (onScreen) void loadOverview()
}

onActivated(() => {
  onScreen = true
  if (!busy.value) void loadOverview()
})
onDeactivated(() => {
  onScreen = false
  stopRun()
})
onBeforeUnmount(stopRun)

function kindLabel(kind: string): string {
  return t(`content_repair.kind.${kind}`)
}
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="t('content_repair.page.title')"
      :description="t('content_repair.page.description')"
    >
      <template #actions>
        <VBtn
          v-if="phase === 'running'"
          variant="outlined"
          :prepend-icon="IconPlayerStop"
          @click="stopRun"
        >
          {{ t('content_repair.action.stop') }}
        </VBtn>
        <VBtn
          color="primary"
          variant="flat"
          :prepend-icon="IconPlayerPlay"
          :loading="busy"
          :disabled="loading || busy"
          @click="start"
        >
          {{ t('content_repair.action.start') }}
        </VBtn>
      </template>
    </PageHeader>

    <div class="repair">
      <Callout :icon="IconInfoCircle" :title="t('content_repair.panel.title')">
        {{ t('content_repair.panel.text') }}
      </Callout>

      <div v-if="contentVersion !== null" class="repair__version">
        {{ t('content_repair.version', { version: contentVersion }) }}
      </div>

      <VAlert v-if="loadError" type="error" variant="tonal" density="compact">
        {{ loadError }}
      </VAlert>
      <VSkeletonLoader v-else-if="loading" type="text@3" />

      <div v-else class="repair__counters">
        <div v-for="kind in kinds" :key="kind.kind" class="counter">
          <div class="counter__label">{{ kindLabel(kind.kind) }}</div>
          <div class="counter__total">{{ kind.total }}</div>
          <!-- A kind is checked once a piece of it has come back: before that, and for the kinds a
               stopped or refused run never reached, a dash rather than a zero. -->
          <div class="counter__fixed">
            {{
              processed.has(kind.kind)
                ? t('content_repair.counter.fixed', { n: fixed.get(kind.kind) ?? 0 })
                : t('content_repair.counter.not_checked')
            }}
          </div>
        </div>
      </div>

      <div v-if="phase !== 'idle'" class="repair__run">
        <VProgressLinear
          v-if="busy"
          :model-value="progress"
          :indeterminate="phase === 'copying'"
          color="primary"
          height="6"
          rounded
        />
        <div class="repair__status" :class="`repair__status--${phase}`">
          <template v-if="phase === 'copying'">{{ t('content_repair.status.copying') }}</template>
          <template v-else-if="phase === 'failed'">{{ runError }}</template>
          <template v-else>
            {{
              t(`content_repair.status.${phase}`, {
                done: processedRows,
                total: totalRows,
                fixed: fixedTotal,
              })
            }}
          </template>
        </div>
        <div v-if="phase === 'failed' && processedRows" class="repair__note">
          {{ t('content_repair.status.partial', { done: processedRows, fixed: fixedTotal }) }}
        </div>
        <div v-if="backup" class="repair__note">
          {{ t('content_repair.backup') }} <span class="repair__mono">{{ backup }}</span>
        </div>
      </div>

      <div v-if="skipped.length" class="repair__skipped">
        <div class="repair__skipped-title">
          {{ t('content_repair.skipped.title', { n: skipped.length }) }}
        </div>
        <ul class="repair__skipped-list">
          <li v-for="(text, index) in skipped" :key="index">
            <span class="repair__mono">{{ text.codes.join(' · ') }}</span>
            {{
              t('content_repair.skipped.item', {
                kind: kindLabel(text.kind),
                field: text.field,
                length: text.length,
                limit: text.limit,
              })
            }}
          </li>
        </ul>
      </div>
    </div>
  </PageLayout>
</template>

<style scoped>
.repair {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 1100px;
}

.repair__version {
  font-size: 12px;
  color: var(--text-muted);
}

.repair__counters {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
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

/* The fixes sit under the rows, a step quieter: the rows are what there is, the fixes are what
   the run changed in it. */
.counter__fixed {
  font-size: 13px;
  color: var(--text-muted);
}

.repair__run {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.repair__status {
  font-size: 13px;
  color: var(--text);
}

.repair__status--finished { color: var(--success); }
.repair__status--failed { color: var(--error); }

.repair__note {
  font-size: 12px;
  color: var(--text-muted);
}

/* A path and codes read as identifiers, without the accent the document's `code` carries. */
.repair__mono {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text);
  word-break: break-all;
}

.repair__skipped {
  padding: 12px 14px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

.repair__skipped-title {
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--warn);
}

.repair__skipped-list {
  margin: 0;
  padding-left: 18px;
  font-size: 12px;
  color: var(--text-muted);
}
</style>
