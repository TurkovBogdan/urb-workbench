<script setup lang="ts">
// A connection's diagnosis in one badge. No connection is a diagnosis too («not connected»), so the
// status may be null: the person must see the difference between «the service is not configured»
// and «the service answers with an error». The backend's diagnostic text is the tooltip.
//
// While the card's state is being read the badge says so instead of the record's own status: the poll
// may still turn «ready» into «error».
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { AccessStatus } from '../api'

const props = defineProps<{ status: AccessStatus | null; loading?: boolean }>()

const { t } = useI18n()

const code = computed(() => (props.loading ? 'loading' : (props.status?.status ?? 'absent')))

const TONE: Record<string, string> = {
  ok: 'is-ok',
  error: 'is-error',
  undecryptable: 'is-error',
  unconfigured: 'is-warn',
  disabled: 'is-off',
  absent: 'is-off',
  loading: 'is-off',
}
</script>

<template>
  <span
    class="status"
    :class="TONE[code]"
    :title="loading ? undefined : (status?.detail ?? undefined)"
    :aria-busy="loading || undefined"
  >
    {{ t(`core_connectors.status.${code}`) }}
  </span>
</template>

<style scoped>
.status {
  display: inline-flex;
  align-items: center;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 500;
  letter-spacing: 0.04em;
  padding: 2px 8px;
  border-radius: 5px;
  white-space: nowrap;
  color: var(--text-muted);
  background: var(--border);
}

.status.is-ok { color: var(--accent); background: var(--accent-soft); }
.status.is-warn { color: var(--warn); background: var(--border); }
.status.is-error { color: var(--error); background: var(--border); }
.status.is-off { color: var(--text-muted); background: var(--border); }
</style>
