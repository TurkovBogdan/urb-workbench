<script setup lang="ts">
// Editing a registry row. Adding models by hand is not possible here on purpose: a row is added by
// the sync with the provider, and a model the provider does not have cannot be called anyway.
//
// Every capability has three states, not a checkbox: «yes», «no» and «unknown». A checkbox would
// turn «nobody said» into «cannot» on the very first save of the dialog, and the sync, which fills
// only blanks, would never touch it again.
import { computed, nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import { updateModel, type LlmModel, type LlmModelUpdate } from '../api'

type Tri = 'yes' | 'no' | 'unknown'
type BoolKey =
  | 'input_text' | 'input_image' | 'input_audio' | 'input_video'
  | 'output_text' | 'output_image' | 'output_audio' | 'output_video'
  | 'supports_chat' | 'supports_function' | 'supports_structured'
  | 'supports_reasoning' | 'supports_temperature'
type NumberKey = 'context_window' | 'price_input' | 'cached_price_input' | 'price_output'

const INPUTS: BoolKey[] = ['input_text', 'input_image', 'input_audio', 'input_video']
const OUTPUTS: BoolKey[] = ['output_text', 'output_image', 'output_audio', 'output_video']
const SUPPORTS: BoolKey[] = [
  'supports_chat', 'supports_function', 'supports_structured',
  'supports_reasoning', 'supports_temperature',
]
const NUMBERS: NumberKey[] = ['context_window', 'price_input', 'cached_price_input', 'price_output']

const open = defineModel<boolean>({ required: true })
const props = defineProps<{ model: LlmModel | null }>()
const emit = defineEmits<{ saved: [row: LlmModel]; delete: [row: LlmModel] }>()

const { t } = useI18n()

const enabled = ref(true)
const flags = ref<Record<BoolKey, Tri>>({} as Record<BoolKey, Tri>)
const numbers = ref<Record<NumberKey, string>>({} as Record<NumberKey, string>)
const saving = ref(false)
const failure = ref('')
const formRef = ref<{ validate: () => Promise<{ valid: boolean }>; resetValidation: () => void } | null>(null)

const triItems = computed(() => [
  { title: t('llm_providers.bool.yes'), value: 'yes' },
  { title: t('llm_providers.bool.no'), value: 'no' },
  { title: t('llm_providers.bool.unknown'), value: 'unknown' },
])

function toTri(value: boolean | null): Tri {
  if (value === null) return 'unknown'
  return value ? 'yes' : 'no'
}

function fromTri(value: Tri): boolean | null {
  if (value === 'unknown') return null
  return value === 'yes'
}

function toNumber(raw: string): number | null {
  const trimmed = String(raw ?? '').trim()
  return trimmed === '' ? null : Number(trimmed)
}

watch(open, (isOpen) => {
  if (!isOpen || !props.model) return
  const row = props.model
  failure.value = ''
  enabled.value = row.enabled
  flags.value = Object.fromEntries(
    [...INPUTS, ...OUTPUTS, ...SUPPORTS].map(key => [key, toTri(row[key])]),
  ) as Record<BoolKey, Tri>
  numbers.value = Object.fromEntries(
    NUMBERS.map(key => [key, row[key] === null ? '' : String(row[key])]),
  ) as Record<NumberKey, string>
  void nextTick(() => formRef.value?.resetValidation())
})

function flagLabel(key: BoolKey): string {
  if (key.startsWith('input_')) return t(`llm_providers.modality.${key.slice('input_'.length)}`)
  if (key.startsWith('output_')) return t(`llm_providers.modality.${key.slice('output_'.length)}`)
  return t(`llm_providers.dialog.${key.slice('supports_'.length)}`)
}

const notNegative = (raw: string) =>
  toNumber(raw) === null || (Number.isFinite(toNumber(raw)) && (toNumber(raw) as number) >= 0)
  || t('llm_providers.dialog.not_negative')
const positiveInt = (raw: string) => {
  const value = toNumber(raw)
  return value === null || (Number.isInteger(value) && value > 0) || t('llm_providers.dialog.positive_int')
}

function changes(row: LlmModel): LlmModelUpdate {
  const out: LlmModelUpdate = {}
  if (enabled.value !== row.enabled) out.enabled = enabled.value
  for (const key of [...INPUTS, ...OUTPUTS, ...SUPPORTS]) {
    const value = fromTri(flags.value[key])
    if (value !== row[key]) out[key] = value
  }
  for (const key of NUMBERS) {
    const value = toNumber(numbers.value[key])
    if (value !== row[key]) out[key] = value
  }
  return out
}

async function save() {
  if (!props.model) return
  const check = await formRef.value?.validate()
  if (check && !check.valid) return
  const diff = changes(props.model)
  if (Object.keys(diff).length === 0) {
    open.value = false
    return
  }
  saving.value = true
  failure.value = ''
  try {
    emit('saved', await updateModel(props.model.code, diff))
    open.value = false
  } catch (e) {
    // The refusal stays in the dialog next to the fields — it is fixed right here.
    failure.value = errorText(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AppDialog
    v-model="open"
    :title="t('llm_providers.dialog.title', { code: model?.code ?? '' })"
    :description="t('llm_providers.dialog.description')"
    size="wide"
    scrollable
    :close-disabled="saving"
  >
    <VForm ref="formRef" validate-on="submit" @submit.prevent="save">
      <VSwitch
        v-model="enabled"
        :label="t('llm_providers.dialog.enabled')"
        color="primary"
        hide-details
        class="mb-2"
      />

      <div class="section-title">{{ t('llm_providers.dialog.section_input') }}</div>
      <div class="tri-grid">
        <VSelect
          v-for="key in INPUTS"
          :key="key"
          v-model="flags[key]"
          :items="triItems"
          :label="flagLabel(key)"
          :chips="false"
          density="compact"
          hide-details
        />
      </div>

      <div class="section-title">{{ t('llm_providers.dialog.section_output') }}</div>
      <div class="tri-grid">
        <VSelect
          v-for="key in OUTPUTS"
          :key="key"
          v-model="flags[key]"
          :items="triItems"
          :label="flagLabel(key)"
          :chips="false"
          density="compact"
          hide-details
        />
      </div>

      <div class="section-title">{{ t('llm_providers.dialog.section_supports') }}</div>
      <div class="tri-grid">
        <VSelect
          v-for="key in SUPPORTS"
          :key="key"
          v-model="flags[key]"
          :items="triItems"
          :label="flagLabel(key)"
          :chips="false"
          density="compact"
          hide-details
        />
      </div>

      <div class="section-title">{{ t('llm_providers.dialog.section_numbers') }}</div>
      <div class="number-grid">
        <VTextField
          v-model="numbers.context_window"
          :label="t('llm_providers.dialog.context_window')"
          :rules="[positiveInt]"
          inputmode="numeric"
          density="compact"
        />
        <VTextField
          v-model="numbers.price_input"
          :label="t('llm_providers.dialog.price_input')"
          :rules="[notNegative]"
          inputmode="decimal"
          density="compact"
        />
        <VTextField
          v-model="numbers.cached_price_input"
          :label="t('llm_providers.dialog.cached_price_input')"
          :rules="[notNegative]"
          inputmode="decimal"
          density="compact"
        />
        <VTextField
          v-model="numbers.price_output"
          :label="t('llm_providers.dialog.price_output')"
          :rules="[notNegative]"
          inputmode="decimal"
          density="compact"
        />
      </div>

      <VAlert v-if="failure" type="error" variant="tonal" density="compact" class="mt-2">
        {{ failure }}
      </VAlert>
      <!-- Enter in a field saves the dialog: the submit button lives in the actions strip, and the
           form needs one of its own, invisible. -->
      <button type="submit" hidden />
    </VForm>

    <template #actions>
      <VBtn
        variant="text"
        color="error"
        :disabled="saving || !model"
        @click="model && emit('delete', model)"
      >
        {{ t('llm_providers.action.delete') }}
      </VBtn>
      <VSpacer />
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="primary" variant="flat" :loading="saving" @click="save">
        {{ t('common.action.save') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.section-title {
  margin: 14px 0 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.tri-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 10px;
}

.number-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}
</style>
