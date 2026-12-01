<script setup lang="ts">
// Fetching the missing material again, many sources at once: the plan first, then the pieces.
//
// The work is counted in PAGES, not sources: a page is shared between researches, and one fetch of
// it fixes all its sources at once. The plan comes folded already, so the dialog cuts it into
// pieces of `chunk_size` and sends them ONE AT A TIME — two pieces in flight would double the load
// on the fetch engine past its concurrency setting.
//
// The dialog runs the pieces itself rather than handing them to a store: none of its values (the
// plan, the counters, the marks of the rows) outlives the closing or is needed outside. The twin of
// web search's own dialog for a run — a feature does not import another.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconAlertTriangle, IconCheck } from '@tabler/icons-vue'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import { listUnfetched, refetchSources, type SourcesLevel, type UnfetchedPlan } from '../api'
import { useFetchErrorLabels } from '../labels'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{ level: SourcesLevel; code: string }>()

/** Material came — the section should read its sources again. */
const emit = defineEmits<{ done: [] }>()

const { t, locale } = useI18n()
const { fetchErrorText } = useFetchErrorLabels()

const plan = ref<UnfetchedPlan | null>(null)
const loading = ref(false)
const planError = ref<string | null>(null)

const running = ref(false)
const stopped = ref(false)
const runError = ref<string | null>(null)

type PageOutcome = 'fetched' | 'failed'

const outcomes = ref(new Map<string, PageOutcome>())

const pages = computed(() => plan.value?.pages ?? [])
const settled = computed(() => outcomes.value.size)
const fetched = computed(
  () => [...outcomes.value.values()].filter((outcome) => outcome === 'fetched').length,
)
const failed = computed(() => settled.value - fetched.value)
const progress = computed(() => (pages.value.length ? (settled.value / pages.value.length) * 100 : 0))

async function loadPlan() {
  loading.value = true
  planError.value = null
  outcomes.value = new Map()
  runError.value = null
  try {
    plan.value = await listUnfetched(props.level, props.code, { report: false })
  } catch (e) {
    plan.value = null
    planError.value = errorText(e)
  } finally {
    loading.value = false
  }
}

// A row answers for itself: its new status is the outcome (`pending` — the material came and the
// source waits for its review). A code the backend did not return is gone — for the person that is
// "no material" all the same.
function remember(piece: string[], statuses: Map<string, string>) {
  const next = new Map(outcomes.value)
  for (const code of piece) {
    next.set(code, statuses.get(code) === 'pending' ? 'fetched' : 'failed')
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
      const rows = await refetchSources(piece, { report: false })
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
    :title="t('research.doc.bulk.title')"
    size="wide"
    scrollable
    :close-disabled="running"
  >
    <div v-if="loading" class="bulk__state">{{ t('research.doc.bulk.loading') }}</div>

    <VAlert v-else-if="planError" type="error" variant="tonal" density="compact">
      {{ planError }}
    </VAlert>

    <div v-else-if="!pages.length" class="bulk__state">{{ t('research.doc.bulk.empty') }}</div>

    <template v-else>
      <p class="bulk__summary">
        {{ t('research.doc.bulk.summary', {
          pages: pages.length.toLocaleString(locale),
          sources: (plan?.sources_total ?? 0).toLocaleString(locale),
        }) }}
      </p>

      <div v-if="settled || running" class="bulk__progress">
        <VProgressLinear :model-value="progress" color="primary" height="6" rounded />
        <div class="bulk__counters">
          <span>{{ t('research.doc.bulk.progress', {
            done: settled.toLocaleString(locale),
            total: pages.length.toLocaleString(locale),
          }) }}</span>
          <span class="bulk__counter--ok">{{ t('research.doc.bulk.fetched', { n: fetched.toLocaleString(locale) }) }}</span>
          <span class="bulk__counter--bad">{{ t('research.doc.bulk.failed', { n: failed.toLocaleString(locale) }) }}</span>
        </div>
      </div>

      <VAlert v-if="runError" type="error" variant="tonal" density="compact" class="mb-2">
        {{ runError }}
      </VAlert>

      <VList class="bulk__list" density="compact">
        <VListItem v-for="page in pages" :key="page.code" class="bulk__item">
          <VListItemTitle class="bulk__title">{{ page.title || page.url }}</VListItemTitle>
          <VListItemSubtitle class="bulk__url">{{ page.url }}</VListItemSubtitle>

          <template #append>
            <div class="bulk__mark">
              <span v-if="page.sources > 1" class="bulk__shared">
                {{ t('research.doc.bulk.shared', { n: page.sources.toLocaleString(locale) }) }}
              </span>
              <IconCheck
                v-if="outcomes.get(page.code) === 'fetched'"
                :size="16"
                class="bulk__mark--ok"
              />
              <IconAlertTriangle
                v-else-if="outcomes.get(page.code) === 'failed'"
                :size="16"
                class="bulk__mark--bad"
              />
              <span v-else class="bulk__reason">{{ fetchErrorText(page.error) }}</span>
            </div>
          </template>
        </VListItem>
      </VList>
    </template>

    <template #actions>
      <VBtn v-if="running" variant="text" @click="stopped = true">
        {{ t('research.doc.bulk.stop') }}
      </VBtn>
      <VBtn v-else variant="text" @click="open = false">{{ t('common.action.close') }}</VBtn>
      <VBtn
        color="primary"
        variant="flat"
        :loading="running"
        :disabled="loading || !pages.length"
        @click="run"
      >
        {{ t('research.doc.bulk.start') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.bulk__state {
  padding: 8px 0;
  color: var(--text-muted);
}

.bulk__summary {
  margin: 0 0 12px;
  color: var(--text);
}

.bulk__progress {
  margin-bottom: 12px;
}

.bulk__counters {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  margin-top: 6px;
  font-size: 12px;
  color: var(--text-muted);
}

.bulk__counter--ok { color: var(--success); }
.bulk__counter--bad { color: var(--error); }

/* The list takes the whole dialog: its body scrolls it (`scrollable`), no frame of its own. */
.bulk__list {
  background: transparent;
}

.bulk__item {
  padding-inline: 0;
}

.bulk__title {
  font-size: 13px;
  font-weight: 500;
}

.bulk__url {
  font-size: 12px;
  color: var(--text-faint);
}

.bulk__mark {
  display: flex;
  align-items: center;
  gap: 10px;
}

.bulk__reason {
  font-size: 12px;
  color: var(--text-faint);
}

/* How many sources wait for the page — only when more than one: "1" adds nothing. */
.bulk__shared {
  font-size: 11px;
  color: var(--text-muted);
}

.bulk__mark--ok { color: var(--success); }
.bulk__mark--bad { color: var(--error); }
</style>
