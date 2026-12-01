<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { BalanceMetric } from '../api'
import { useBalanceLabels } from '../labels'

// The balance is drawn from an array of metrics: a connector may have several readings (balance,
// key limit, credits — one does not cancel another), and whatever is there is shown. Every row is
// uniform: a label + a value (+ a note) + a progress bar (always; empty for money, an error or «no
// balance»). `error` draws an error row, `unlimited` — the service's own «no limits», `placeholder` —
// the «no balance» stub, `loading` — bones in the slots of one metric while the state is read, so
// nothing in the card moves when it comes.
const props = defineProps<{
  metrics: BalanceMetric[]
  error?: string | null
  unlimited?: boolean
  placeholder?: string
  loading?: boolean
}>()

const { t, locale } = useI18n()
const { metricLabel } = useBalanceLabels()

function fmtMoney(amount: number, currency: string): string {
  return new Intl.NumberFormat(locale.value, { style: 'currency', currency }).format(amount)
}

function fmtNum(n: number): string {
  return new Intl.NumberFormat(locale.value).format(n)
}

// The unit is printed next to the number only when it adds meaning. For a count metric
// («Credits» — 0 / 1,000) it repeats the row's label, while for money it names the currency the
// label does not carry. The sign is the code's shape: three capital letters = an ISO currency.
const CURRENCY_CODE = /^[A-Z]{3}$/

function unitLabel(unit: string | null): string {
  return unit && CURRENCY_CODE.test(unit) ? unit : ''
}

// A second reading on the right of a row: the balance next to the limit it is spent against.
interface Aside {
  label: string | null
  value: string
}

interface Row {
  key: string
  kind: 'metric' | 'error' | 'na' | 'unlimited'
  label: string | null
  value: string
  note: string | null
  ratio: number | null // the used share for the bar (null → an empty bar)
  aside: Aside | null
}

function metricRow(m: BalanceMetric, i: number): Row {
  const value =
    m.amount != null
      ? fmtMoney(m.amount, m.currency ?? 'USD')
      : isLimit(m)
        ? `${fmtNum(m.used ?? 0)} / ${fmtNum(m.total ?? 0)} ${unitLabel(m.unit)}`.trim()
        : '—'
  return {
    key: `${m.code || m.label}-${i}`,
    kind: 'metric',
    label: metricLabel(m),
    value,
    note:
      m.used_percent != null
        ? t('core_connectors.balance.used_percent', { percent: fmtNum(m.used_percent) })
        : null,
    ratio: m.used_percent != null ? m.used_percent / 100 : null,
    aside: null,
  }
}

function isLimit(m: BalanceMetric): boolean {
  return m.used != null && m.total != null
}

const rows = computed<Row[]>(() => {
  if (props.error) {
    return [{ key: 'error', kind: 'error', label: null, value: props.error, note: null, ratio: null, aside: null }]
  }
  if (props.unlimited) {
    const value = t('core_connectors.balance.unlimited')
    return [{ key: 'unlimited', kind: 'unlimited', label: null, value, note: null, ratio: null, aside: null }]
  }
  if (props.metrics.length === 0) {
    return [
      { key: 'na', kind: 'na', label: null, value: props.placeholder ?? '', note: null, ratio: null, aside: null },
    ]
  }
  const all = props.metrics.map(metricRow)
  // A limit and a balance are one reading: the bar is the limit's, the balance stands to its right.
  // By the shape of the metrics, not by a service: any connector that reports both reads the same.
  const limit = props.metrics.findIndex(isLimit)
  const money = props.metrics.findIndex((m, i) => i !== limit && m.amount != null)
  if (limit < 0 || money < 0) return all
  const paired: Row = { ...all[limit], aside: { label: all[money].label, value: all[money].value } }
  return [paired, ...all.filter((_, i) => i !== limit && i !== money)]
})
</script>

<template>
  <div v-if="loading" class="balance" aria-busy="true">
    <div class="metric">
      <div class="metric__label"><VSkeletonLoader type="text" class="bone bone--label" /></div>
      <div class="metric__value"><VSkeletonLoader type="heading" class="bone bone--value" /></div>
      <div class="metric-bar" />
      <div class="metric__note" />
    </div>
  </div>
  <div v-else class="balance">
    <div v-for="row in rows" :key="row.key" class="metric">
      <div class="metric__head">
        <div class="metric__reading">
          <div class="metric__label">{{ row.label }}</div>
          <div class="metric__value" :class="`is-${row.kind}`" :title="row.value">{{ row.value }}</div>
        </div>
        <div v-if="row.aside" class="metric__reading metric__reading--aside">
          <div class="metric__label">{{ row.aside.label }}</div>
          <div class="metric__value" :title="row.aside.value">{{ row.aside.value }}</div>
        </div>
      </div>
      <div class="metric-bar">
        <span
          class="metric-bar__fill"
          :class="{ 'is-high': (row.ratio ?? 0) > 0.85 }"
          :style="{ width: `${Math.round((row.ratio ?? 0) * 100)}%` }"
        />
      </div>
      <div class="metric__note">{{ row.note }}</div>
    </div>
  </div>
</template>

<style scoped>
.balance {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.metric {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

/* The reading the bar belongs to stands on the left; a paired one keeps to the right edge, its label
   over its number, both lined up to the right. */
.metric__head {
  display: flex;
  justify-content: space-between;
  gap: 16px;
}

.metric__reading {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1 1 auto;
  min-width: 0;
}

.metric__reading--aside {
  flex: 0 1 auto;
  align-items: flex-end;
  text-align: right;
}

/* The label, the number, the bar and the share always stand in their places: an unused row does
   not disappear but stays empty. Otherwise a metric without a label or a share would move up, and
   numbers of the same meaning would stand at different heights in different services. */
.metric__label {
  font-size: 10px;
  font-weight: 500;
  line-height: 1.3;
  height: 1.3em;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-faint);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.metric__value {
  font-size: 20px;
  font-weight: 600;
  font-family: var(--font-mono);
  color: var(--text);
  /* The slot's height is in pixels, not em: the stub and the error are set in a small size, and on
     `em` the row would move up together with the bar under it. */
  line-height: 24px;
  height: 24px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

/* Money and credits are a large mono number; an error, a stub or «no limits» is small plain text.
   «No limits» is a fact the service reported, not a gap, so it is not faded like the stub. */
.metric__value.is-error,
.metric__value.is-na,
.metric__value.is-unlimited {
  font-size: 12px;
  font-weight: 500;
  font-family: inherit;
}

.metric__value.is-error { color: var(--error); }
.metric__value.is-na { color: var(--text-faint); }
.metric__value.is-unlimited { color: var(--text-muted); }

/* Under the bar: the share belongs to it, not to the number above. */
.metric__note {
  font-size: 11px;
  font-weight: 500;
  line-height: 1.4;
  height: 1.4em;
  text-transform: uppercase;
  letter-spacing: 0.06em;
  color: var(--text-faint);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.metric-bar {
  height: 5px;
  border-radius: 3px;
  background: var(--border);
  overflow: hidden;
}

.metric-bar__fill {
  display: block;
  height: 100%;
  border-radius: 3px;
  background: var(--accent);
  transition: width 200ms ease;
}

.metric-bar__fill.is-high { background: var(--warn); }

/* A bone fills its slot from the top without the skeleton's own 16px margins: the slots keep their
   heights, so the plate is the same before and after the state comes. */
.bone { padding: 0; background: transparent; }
.bone :deep(.v-skeleton-loader__text),
.bone :deep(.v-skeleton-loader__heading) { margin: 0; }
.bone--label { width: 30%; }
.bone--label :deep(.v-skeleton-loader__text) { height: 10px; border-radius: 4px; }
.bone--value { width: 55%; }
.bone--value :deep(.v-skeleton-loader__heading) { height: 20px; border-radius: 6px; }
</style>
