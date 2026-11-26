<script setup lang="ts">
// «Fetch again what did not come» for a run: the plan first, then the pieces.
//
// The pieces go ONE AT A TIME: two in flight would double the load on the fetch engine past its
// concurrency setting. The size of a piece comes with the plan — the backend knows it, it depends
// on the primary route's engine.
//
// The dialog runs the pieces itself rather than handing them to a store: none of its values (the
// plan, the counters, the marks of the rows) outlives the closing or is needed outside.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconAlertTriangle, IconCheck, IconClock } from '@tabler/icons-vue'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import { listUnfetched, refetchPages, type RefetchPlan, type RunStatus } from '../api'
import { useFetchErrorLabels } from '../labels'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{ code: string }>()

/** Something was fetched — the run's page should read its results anew. */
const emit = defineEmits<{ done: [] }>()

const { t } = useI18n()
const { fetchErrorText } = useFetchErrorLabels()

const plan = ref<RefetchPlan | null>(null)
const loading = ref(false)
const planError = ref<string | null>(null)

const running = ref(false)
const stopped = ref(false)
const runError = ref<string | null>(null)

// `queued` — not fetched yet, but not lost: the page waits for an automatic retry, or another run
// is fetching it right now.
type PageOutcome = 'fetched' | 'queued' | 'failed'

const OUTCOME_OF_STATUS: Record<RunStatus, PageOutcome> = {
  done: 'fetched',
  pending: 'queued',
  processing: 'queued',
  error: 'failed',
}

const outcomes = ref(new Map<string, PageOutcome>())

const pages = computed(() => plan.value?.pages ?? [])
const settled = computed(() => outcomes.value.size)
const counted = computed(() => {
  const counts: Record<PageOutcome, number> = { fetched: 0, queued: 0, failed: 0 }
  for (const outcome of outcomes.value.values()) counts[outcome] += 1
  return counts
})
const progress = computed(() => (pages.value.length ? (settled.value / pages.value.length) * 100 : 0))

async function loadPlan() {
  loading.value = true
  planError.value = null
  outcomes.value = new Map()
  runError.value = null
  try {
    plan.value = await listUnfetched(props.code, { report: false })
  } catch (e) {
    plan.value = null
    planError.value = errorText(e)
  } finally {
    loading.value = false
  }
}

// A row answers for itself: its new status is the outcome. A code the backend did not return is
// gone — for the person that is «no material» all the same.
function remember(piece: string[], statuses: Map<string, RunStatus>) {
  const next = new Map(outcomes.value)
  for (const code of piece) {
    const status = statuses.get(code)
    next.set(code, status ? OUTCOME_OF_STATUS[status] : 'failed')
  }
  outcomes.value = next
}

async function run() {
  const queue = pages.value.map((page) => page.code)
  const size = Math.max(1, plan.value?.chunk_size ?? 1)
  running.value = true
  stopped.value = false
  runError.value = null
  outcomes.value = new Map()
  try {
    for (let at = 0; at < queue.length && !stopped.value; at += size) {
      const piece = queue.slice(at, at + size)
      const rows = await refetchPages(piece, { report: false })
      remember(piece, new Map(rows.map((row) => [row.code, row.status])))
    }
  } catch (e) {
    // A refused piece stops the run as a whole: the refusal is one for all (no ready route, the
    // backend is down), and the next piece would repeat it with the same outcome.
    runError.value = errorText(e)
  } finally {
    running.value = false
    if (settled.value > 0) emit('done')
  }
}

// A closed dialog does not cancel the run on the backend — the current piece plays out — but the
// next one is not sent.
watch(open, (isOpen) => {
  if (isOpen) loadPlan()
  else stopped.value = true
})
</script>

<template>
  <AppDialog
    v-model="open"
    :title="t('content_search.refetch.title')"
    size="wide"
    scrollable
    :close-disabled="running"
  >
    <div v-if="loading" class="refetch__state">{{ t('content_search.refetch.loading') }}</div>

    <VAlert v-else-if="planError" type="error" variant="tonal" density="compact">
      {{ planError }}
    </VAlert>

    <div v-else-if="!pages.length" class="refetch__state">{{ t('content_search.refetch.empty') }}</div>

    <template v-else>
      <p class="refetch__summary">
        {{ t('content_search.refetch.summary', { n: pages.length, size: plan?.chunk_size ?? 1 }) }}
      </p>

      <div v-if="settled || running" class="refetch__progress">
        <VProgressLinear :model-value="progress" color="primary" height="6" rounded />
        <div class="refetch__counters">
          <span>{{ t('content_search.refetch.progress', { done: settled, total: pages.length }) }}</span>
          <span class="refetch__counter--ok">{{ t('content_search.refetch.fetched', { n: counted.fetched }) }}</span>
          <span>{{ t('content_search.refetch.queued', { n: counted.queued }) }}</span>
          <span class="refetch__counter--bad">{{ t('content_search.refetch.failed', { n: counted.failed }) }}</span>
        </div>
      </div>

      <VAlert v-if="runError" type="error" variant="tonal" density="compact" class="mb-2">
        {{ runError }}
      </VAlert>

      <VList class="refetch__list" density="compact">
        <VListItem v-for="page in pages" :key="page.code" class="refetch__item">
          <VListItemTitle class="refetch__title">{{ page.title || page.url }}</VListItemTitle>
          <VListItemSubtitle class="refetch__url">{{ page.url }}</VListItemSubtitle>

          <template #append>
            <IconCheck v-if="outcomes.get(page.code) === 'fetched'" :size="16" class="refetch__mark--ok" />
            <IconClock v-else-if="outcomes.get(page.code) === 'queued'" :size="16" class="refetch__mark--queued" />
            <IconAlertTriangle v-else-if="outcomes.get(page.code) === 'failed'" :size="16" class="refetch__mark--bad" />
            <span v-else class="refetch__reason">{{ fetchErrorText(page.last_error) }}</span>
          </template>
        </VListItem>
      </VList>
    </template>

    <template #actions>
      <VBtn v-if="running" variant="text" @click="stopped = true">
        {{ t('content_search.refetch.stop') }}
      </VBtn>
      <VBtn v-else variant="text" @click="open = false">{{ t('common.action.close') }}</VBtn>
      <VBtn
        color="primary"
        variant="flat"
        :loading="running"
        :disabled="loading || !pages.length"
        @click="run"
      >
        {{ t('content_search.refetch.start') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.refetch__state {
  padding: 8px 0;
  color: var(--text-muted);
}

.refetch__summary {
  margin: 0 0 12px;
  color: var(--text);
}

.refetch__progress {
  margin-bottom: 12px;
}

.refetch__counters {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-top: 6px;
  font-size: 12px;
  color: var(--text-muted);
}

.refetch__counter--ok { color: var(--success); }
.refetch__counter--bad { color: var(--error); }

/* The list takes the whole dialog: its body scrolls it (`scrollable`), no frame of its own. */
.refetch__list {
  background: transparent;
}

.refetch__item {
  padding-inline: 0;
}

.refetch__title {
  font-size: 13px;
  font-weight: 500;
}

.refetch__url {
  font-size: 12px;
  color: var(--text-faint);
}

.refetch__reason {
  font-size: 12px;
  color: var(--text-faint);
}

.refetch__mark--ok { color: var(--success); }
.refetch__mark--queued { color: var(--text-muted); }
.refetch__mark--bad { color: var(--error); }
</style>
