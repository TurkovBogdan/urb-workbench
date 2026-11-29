import { useI18n } from 'vue-i18n'
import type { FieldDescriptor } from '@/shared/settings-fields'
import type {
  AccessRow,
  AccessStatus,
  BalanceMetric,
  ConnectorGroup,
  ConnectorPassport,
  Diagnosis,
} from './api'

// The backend names groups, connectors, passport fields and balance metrics in English literals
// (`core_connectors/connectors/*`). Same policy as the settings fields: the backend does NOT send a
// translation key — the frontend derives it from the stable code and falls back to the backend
// literal, so a group or a connector another module registered renders its own text instead of a
// raw key.
//
// Lookup:
//   group                — `core_connectors.group.<code>.<name|description>`
//   connector            — `core_connectors.connector.<service>.description`
//   passport field       — `core_connectors.connector.<service>.field.<key>.<label|description>`
//   balance metric       — `core_connectors.balance.metric.<code>`
//   status of a record   — `core_connectors.status_hint.<status>`
//   failed live call     — `<module>.error.<entity>.<reason>` from its `error_code`, as `errorText`
//                          builds it for the API refusals
// and, on a miss, the backend literal.
function useLookup() {
  const { t, te } = useI18n()

  function pick(key: string, fallback: string): string {
    return te(key) ? t(key) : fallback
  }

  return { pick }
}

export function useGroupLabels() {
  const { pick } = useLookup()

  function groupLabel(group: ConnectorGroup, leaf: 'name' | 'description'): string {
    return pick(`core_connectors.group.${group.code}.${leaf}`, group[leaf])
  }

  return { groupLabel }
}

export function usePassportLabels() {
  const { pick } = useLookup()

  // Markdown: a description may end with a link, such as the scraper's repository.
  function connectorDescription(passport: ConnectorPassport): string {
    return pick(`core_connectors.connector.${passport.service}.description`, passport.description)
  }

  // A field descriptor with its label and description swapped for their translations; every
  // other prop is kept.
  function localizeField(service: string, field: FieldDescriptor): FieldDescriptor {
    const base = `core_connectors.connector.${service}.field.${field.key}`
    return {
      ...field,
      label: pick(`${base}.label`, field.label),
      description: pick(`${base}.description`, field.description),
    }
  }

  return { connectorDescription, localizeField }
}

export function useBalanceLabels() {
  const { pick } = useLookup()

  function metricLabel(metric: BalanceMetric): string {
    return metric.code ? pick(`core_connectors.balance.metric.${metric.code}`, metric.label) : metric.label
  }

  return { metricLabel }
}

// Why a record is not ready, in the person's words. The backend's `detail` is a diagnostic in
// English (which fields are empty, why the key failed): it stays the fallback and the tooltip.
export function useStatusLabels() {
  const { pick } = useLookup()

  function statusHint(status: AccessStatus): string {
    return pick(`core_connectors.status_hint.${status.status}`, status.detail ?? '')
  }

  return { statusHint }
}

// A failed check or balance in the person's words. The code has the API refusals' form, so the text
// lives in the same `error` branch of the dictionary and takes the call's params; without a code or a
// translation the backend's English diagnosis is shown as is.
export function useDiagnosisLabels() {
  const { t, te } = useI18n()

  function diagnosisText(diagnosis: Diagnosis): string {
    const fallback = diagnosis.error ?? ''
    const [module, ...rest] = diagnosis.error_code.split('.')
    if (!rest.length) return fallback
    const key = `${module}.error.${rest.join('.')}`
    return te(key) ? t(key, diagnosis.error_params) : fallback
  }

  return { diagnosisText }
}

// A connection without a title is called by its place among the connector's connections
// («Connection 2»): the list must tell them apart even before anyone named them.
export function useConnectionLabels() {
  const { t } = useI18n()

  function connectionLabel(access: AccessRow, siblings: AccessRow[]): string {
    if (access.title) return access.title
    const place = siblings.findIndex(sibling => sibling.id === access.id) + 1
    return t('core_connectors.connection.untitled', { n: place })
  }

  return { connectionLabel }
}
