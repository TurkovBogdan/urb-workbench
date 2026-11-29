<script setup lang="ts">
// A connector's connections, built from its passport: the backend sets the fields, the screen knows
// nothing about particular services. The field editors are shared with the settings (the
// descriptors are the same), so a secret field already behaves right.
//
// A connector may have several connections (the scraper direct and through a VPN): on top — a
// switch between them, whose «add» entry turns into the tab of the new connection; below — the form
// of the selected one. Modules go through the first one unless their settings pick another; there
// is no need to single it out here.
//
// The secret contract: the sentinel comes in (set) or an empty string (not set). Untouched — the
// same sentinel goes back, and the backend keeps the old value. Erasing = clearing the field by
// hand: an empty field where there was a value goes into the explicit `clear` list.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconPlus } from '@tabler/icons-vue'

import AppDialog from '@/components/AppDialog.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import MarkdownRenderer from '@/components/markdown/renderer/MarkdownRenderer.vue'
import SettingField from '@/components/settings/SettingField.vue'
import SwitchPanel from '@/components/SwitchPanel.vue'
import { errorText } from '@/api/errorText'
import type { FieldDescriptor, StrFieldDescriptor } from '@/shared/settings-fields'
import { useConnectionLabels, usePassportLabels } from '../labels'
import {
  createAccess,
  deleteAccess,
  fetchAccess,
  updateAccess,
  SECRET_UNCHANGED,
  type AccessPayload,
  type AccessRow,
  type ConnectorPassport,
} from '../api'

const NEW_CONNECTION = 'new'
type Selection = number | typeof NEW_CONNECTION

// The title is the record's data, not interface text: it is stored as typed, so the default does not
// follow the interface language. Only the first connection gets it — a second «Primary» would stand
// next to the first one as its twin.
const FIRST_CONNECTION_TITLE = 'Primary'

// The new connection's form is kept apart from the selected record's: leaving its tab and coming
// back keeps what was typed.
interface Draft {
  title: string
  enabled: boolean
  values: Record<string, unknown>
}

const open = defineModel<boolean>({ required: true })

const props = defineProps<{
  passport: ConnectorPassport
  // This connector's connections in the order of creation; empty — the service is not connected yet.
  accesses: AccessRow[]
}>()

// The events carry what the server confirmed: the page applies it to its list at once instead of
// showing the old one until its re-read with the balance poll comes back.
const emit = defineEmits<{ saved: [row: AccessRow]; removed: [id: number] }>()

const { t } = useI18n()
const { connectionLabel } = useConnectionLabels()
const { connectorDescription, localizeField } = usePassportLabels()

const selected = ref<Selection>(NEW_CONNECTION)
const draft = ref<Draft | null>(null)
const fields = ref<FieldDescriptor[]>(props.passport.fields)
const values = ref<Record<string, unknown>>({})
const title = ref('')
const enabled = ref(true)
const saving = ref(false)
const removing = ref(false)
const removeOpen = ref(false)
const error = ref<string | null>(null)

const current = computed<AccessRow | null>(
  () => props.accesses.find(access => access.id === selected.value) ?? null,
)

// The labels are translated at render time, so switching the language changes them at once; the
// payload below reads the untouched descriptors.
const shownFields = computed(() => fields.value.map(field => localizeField(props.passport.service, field)))

function isSecret(field: FieldDescriptor): boolean {
  return field.kind === 'str' && (field as StrFieldDescriptor).secret
}

function wasSet(field: FieldDescriptor): boolean {
  return field.kind === 'str' && Boolean((field as StrFieldDescriptor).is_set)
}

function initialSelection(): Selection {
  return props.accesses[0]?.id ?? NEW_CONNECTION
}

function newDraft(): Draft {
  return {
    title: props.accesses.length ? '' : FIRST_CONNECTION_TITLE,
    enabled: true,
    values: Object.fromEntries(props.passport.fields.map(f => [f.key, f.default])),
  }
}

// The new tab reads the title as it is typed; untitled, it is named the way the saved record would be.
const draftLabel = computed(() => {
  const typed = selected.value === NEW_CONNECTION ? title.value : (draft.value?.title ?? '')
  return typed.trim() || t('core_connectors.connection.untitled', { n: props.accesses.length + 1 })
})

// A connection's detail may come after the choice changed: the person picked another connection, or
// the window was reopened on another card. A late answer is dropped, and until the selected one is
// in, the form holds no fields and cannot be saved — there is nothing of another record to write.
let lastSelect = 0
const detailReady = ref(true)

async function select(selection: Selection) {
  if (selected.value === NEW_CONNECTION && draft.value) {
    draft.value = { title: title.value, enabled: enabled.value, values: { ...values.value } }
  }
  const request = ++lastSelect
  selected.value = selection
  error.value = null
  const access = current.value
  if (access === null) {
    const state = (draft.value ??= newDraft())
    title.value = state.title
    enabled.value = state.enabled
    fields.value = props.passport.fields
    values.value = { ...state.values }
    detailReady.value = true
    return
  }
  title.value = access.title ?? ''
  enabled.value = access.enabled
  fields.value = []
  values.value = {}
  detailReady.value = false
  try {
    const detail = await fetchAccess(access.id, { report: false })
    if (request !== lastSelect) return
    fields.value = detail.fields.length ? detail.fields : props.passport.fields
    values.value = Object.fromEntries(
      fields.value.map(f => [f.key, detail.values[f.key] ?? f.default]),
    )
    detailReady.value = true
  } catch (e) {
    if (request === lastSelect) error.value = errorText(e)
  }
}

// An unsaved new connection is not carried over to the next opening.
watch(open, async isOpen => {
  if (!isOpen) return
  draft.value = null
  await select(initialSelection())
}, { immediate: true })

// The values that really change, plus the explicit list of erased ones: an untouched secret (the
// sentinel) does not travel at all, an emptied one goes into `clear`.
const payload = computed<AccessPayload>(() => {
  const changed: Record<string, string> = {}
  const clear: string[] = []
  for (const field of fields.value) {
    const value = String(values.value[field.key] ?? '')
    if (!isSecret(field)) {
      changed[field.key] = value
      continue
    }
    if (value === SECRET_UNCHANGED) continue
    if (value === '') {
      if (wasSet(field)) clear.push(field.key)
      continue
    }
    changed[field.key] = value
  }
  return {
    title: title.value.trim(),
    enabled: enabled.value,
    values: changed,
    clear,
  }
})

async function save() {
  const target = selected.value
  saving.value = true
  error.value = null
  try {
    // By the selection, not by the record found in the list: the list follows the page, and a
    // record that has left it must answer 404 on the update rather than come back as a new one.
    const row =
      target === NEW_CONNECTION
        ? await createAccess(props.passport.service, payload.value, { report: false })
        : await updateAccess(target, payload.value, { report: false })
    open.value = false
    emit('saved', row)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    saving.value = false
  }
}

// The confirmation asks and does nothing itself: on a failure it closes, and the reason stays in
// this window, next to the button that was pressed.
//
// A removed connection hands its place over the way a closed tab does: to the next one, or to the
// previous one when it was the last; with none left, to the new connection being typed. Only a
// connector left with nothing closes the window.
async function remove() {
  const access = current.value
  if (access === null) return
  const rest = props.accesses.filter(row => row.id !== access.id)
  const neighbour = rest[Math.min(props.accesses.indexOf(access), rest.length - 1)] ?? null
  removing.value = true
  error.value = null
  try {
    await deleteAccess(access.id, { report: false })
    removeOpen.value = false
    emit('removed', access.id)
    if (neighbour) await select(neighbour.id)
    else if (draft.value) await select(NEW_CONNECTION)
    else open.value = false
  } catch (e) {
    removeOpen.value = false
    error.value = errorText(e)
  } finally {
    removing.value = false
  }
}
</script>

<template>
  <AppDialog
    v-model="open"
    :title="t('core_connectors.form.title', { name: passport.name })"
    :close-disabled="saving || removing"
    :persistent="saving || removing"
  >
    <!-- Markdown, not a plain line: the description may end with a link, such as the scraper's
         repository. -->
    <template #description>
      <div class="access-form__description">
        <MarkdownRenderer :text="connectorDescription(passport)" compact />
      </div>
    </template>

    <div class="access-form">
      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>

      <VBtnToggle
        v-if="accesses.length"
        :model-value="selected"
        mandatory
        variant="outlined"
        divided
        density="compact"
        class="connections"
        @update:model-value="select"
      >
        <VBtn v-for="access in accesses" :key="access.id" :value="access.id" size="small">
          {{ connectionLabel(access, accesses) }}
        </VBtn>
        <!-- «Add» becomes the new connection's tab and does not come back beside it: one opening
             saves one connection, so a second new tab would have no way to be saved. -->
        <VBtn :value="NEW_CONNECTION" size="small">
          <template v-if="draft">{{ draftLabel }}</template>
          <template v-else>
            <IconPlus :size="14" class="connections__add" />
            {{ t('core_connectors.connection.add') }}
          </template>
        </VBtn>
      </VBtnToggle>

      <SwitchPanel
        v-model="enabled"
        :title-on="t('core_connectors.form.enabled_on')"
        :title-off="t('core_connectors.form.enabled_off')"
      />

      <VTextField
        v-model="title"
        :label="t('core_connectors.form.connection_title.label')"
        :placeholder="t('core_connectors.form.connection_title.placeholder')"
        :maxlength="96"
        hide-details="auto"
      />

      <SettingField
        v-for="field in shownFields"
        :key="field.key"
        :field="field"
        :model-value="values[field.key]"
        :error="null"
        :saving="false"
        @update:model-value="values[field.key] = $event"
      />
    </div>

    <template #actions>
      <VBtn
        v-if="current"
        variant="text"
        color="error"
        :disabled="saving"
        @click="removeOpen = true"
      >
        {{ t('core_connectors.action.delete') }}
      </VBtn>
      <VSpacer />
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('core_connectors.action.cancel') }}
      </VBtn>
      <VBtn variant="flat" color="primary" :loading="saving" :disabled="!detailReady" @click="save">
        {{ t('core_connectors.action.save') }}
      </VBtn>
    </template>

    <ConfirmDialog
      v-model="removeOpen"
      :title="t('core_connectors.remove.title')"
      :text="t('core_connectors.remove.text', { name: current ? connectionLabel(current, accesses) : '' })"
      :confirm-label="t('core_connectors.action.delete')"
      :loading="removing"
      @confirm="remove"
    />
  </AppDialog>
</template>

<style scoped>
/* The same line as the dialog header's own description (`.dlg-head__description`): the slot
   replaces it, so its metrics are repeated here. */
.access-form__description {
  margin: 4px 0 0;
}
.access-form__description :deep(.md-body) {
  font-size: 13px;
}
/* The colour goes on the paragraph itself: the bare `p` rule of main.scss beats what it would
   inherit from the container. */
.access-form__description :deep(.md-body p) {
  margin: 0;
  color: var(--text-muted);
}

.access-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* There may be more connections than fit a line: the switch wraps instead of running off the
   window's edge. */
.connections {
  flex-wrap: wrap;
  height: auto;
  align-self: flex-start;
}

.connections__add { margin-right: 4px; }
</style>
