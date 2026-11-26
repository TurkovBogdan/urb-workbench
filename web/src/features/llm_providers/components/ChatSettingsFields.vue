<script setup lang="ts">
// A chat's model, its settings and system prompt — fields shared by the new chat dialog and the panel
// on the chat page. The value goes out only when a field is finished — a model or a prompt chosen,
// Enter, focus gone — and valid: an empty setting field means «the module's default», an empty prompt
// «no prompt», a number out of bounds does not go out at all, and the field shows why.
//
// The prompt is a code from the «System prompts» library; a turn takes the text from there on every
// message. A code missing from the loaded library (the prompt was deleted) stays in the field with a
// mark: the next message refuses until it is changed or cleared.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ChatSettingsValue, LlmModel, PromptGroup, SystemPrompt } from '../api'
import {
  MAX_TOKENS_MAX,
  MAX_TOKENS_MIN,
  TEMPERATURE_MAX,
  TEMPERATURE_MIN,
  TEMPERATURE_STEP,
} from '../constants'
import { promptChoices } from '../prompts'

const props = defineProps<{
  models: LlmModel[]
  prompts: SystemPrompt[]
  groups: PromptGroup[]
  /** The prompt library arrived: before that an unknown code is no reason for a mark yet. */
  promptsLoaded: boolean
  loading?: boolean
  promptsLoading?: boolean
  disabled?: boolean
}>()

const value = defineModel<ChatSettingsValue>({ required: true })
/** Whether what is typed now is valid — the new chat dialog does not create a chat with a bad field. */
const valid = defineModel<boolean>('valid', { default: true })

const { t } = useI18n()

const temperatureText = ref('')
const maxTokensText = ref('')

watch(
  () => [value.value.temperature, value.value.max_tokens] as const,
  ([temperature, maxTokens]) => {
    temperatureText.value = temperature === null ? '' : String(temperature)
    maxTokensText.value = maxTokens === null ? '' : String(maxTokens)
  },
  { immediate: true },
)

const currentCode = computed(() =>
  value.value.model ? `${value.value.provider ?? ''}@${value.value.model}` : null,
)

// A chat model switched off in the registry stays in the list until it is changed: otherwise the
// field would stand empty while the chat is answered by it.
const modelItems = computed(() => {
  const items = props.models
    .filter(m => m.enabled && m.supports_chat !== false)
    .sort((a, b) => a.provider.localeCompare(b.provider) || a.model.localeCompare(b.model))
    .map(m => ({ title: m.model, subtitle: m.provider, value: m.code }))
  const current = currentCode.value
  if (current && value.value.model && !items.some(item => item.value === current)) {
    items.unshift({ title: value.value.model, subtitle: value.value.provider ?? '', value: current })
  }
  return items
})

function pickModel(code: string | null) {
  const picked = props.models.find(m => m.code === code)
  if (!picked || code === currentCode.value) return
  value.value = { ...value.value, provider: picked.provider, model: picked.model }
}

const promptMissing = computed(() => {
  const code = value.value.system_prompt
  return !!code && props.promptsLoaded && !props.prompts.some(p => p.code === code)
})

const promptItems = computed(() => {
  const items = promptChoices(props.groups, props.prompts)
  const code = value.value.system_prompt
  if (code && promptMissing.value) {
    items.unshift({ title: code, subtitle: t('llm_providers.chats.settings.prompt_gone'), value: code })
  }
  return items
})

function pickPrompt(code: string | null) {
  const next = code || null
  if (next === value.value.system_prompt) return
  value.value = { ...value.value, system_prompt: next }
}

/** A field's text → a number, `null` for an empty one (the default) or `undefined` — not valid. */
function parse(text: string, min: number, max: number, integer: boolean): number | null | undefined {
  const trimmed = String(text ?? '').trim().replace(',', '.')
  if (!trimmed) return null
  const number = Number(trimmed)
  if (!Number.isFinite(number) || number < min || number > max) return undefined
  if (integer && !Number.isInteger(number)) return undefined
  return number
}

const parseTemperature = (text: string) => parse(text, TEMPERATURE_MIN, TEMPERATURE_MAX, false)
const parseMaxTokens = (text: string) => parse(text, MAX_TOKENS_MIN, MAX_TOKENS_MAX, true)

watch(
  [temperatureText, maxTokensText],
  ([temperature, maxTokens]) => {
    valid.value = parseTemperature(temperature) !== undefined && parseMaxTokens(maxTokens) !== undefined
  },
  { immediate: true },
)

const temperatureRule = (text: string) =>
  parseTemperature(text) !== undefined
  || t('llm_providers.chats.settings.temperature_range', { min: TEMPERATURE_MIN, max: TEMPERATURE_MAX })
const maxTokensRule = (text: string) =>
  parseMaxTokens(text) !== undefined
  || t('llm_providers.chats.settings.max_tokens_range', { min: MAX_TOKENS_MIN, max: MAX_TOKENS_MAX })

function commitTemperature() {
  const parsed = parseTemperature(temperatureText.value)
  if (parsed === undefined || parsed === value.value.temperature) return
  value.value = { ...value.value, temperature: parsed }
}

function commitMaxTokens() {
  const parsed = parseMaxTokens(maxTokensText.value)
  if (parsed === undefined || parsed === value.value.max_tokens) return
  value.value = { ...value.value, max_tokens: parsed }
}
</script>

<template>
  <div class="chat-settings-fields">
    <!-- The selection slot is not decoration: without it Vuetify puts the chosen model's label into
         the search line on focus, the typed text is appended to it, and the search finds nothing. -->
    <VAutocomplete
      :model-value="currentCode"
      :items="modelItems"
      :label="t('llm_providers.chats.settings.model')"
      :loading="loading"
      :disabled="disabled"
      :no-data-text="t('llm_providers.chats.settings.no_models')"
      :chips="false"
      item-props
      hide-details="auto"
      data-field="model"
      @update:model-value="pickModel"
    >
      <template #selection="{ item }">
        <span class="chat-settings-fields__selection" :title="item.title">{{ item.title }}</span>
      </template>
    </VAutocomplete>
    <VAutocomplete
      :model-value="value.system_prompt"
      :items="promptItems"
      :label="t('llm_providers.chats.settings.prompt')"
      :placeholder="t('llm_providers.chats.settings.prompt_none')"
      :hint="t('llm_providers.chats.settings.prompt_hint')"
      :error-messages="promptMissing ? t('llm_providers.chats.settings.prompt_missing', { code: value.system_prompt }) : undefined"
      :loading="promptsLoading"
      :disabled="disabled"
      :no-data-text="t('llm_providers.chats.settings.no_prompts')"
      :chips="false"
      item-props
      clearable
      persistent-placeholder
      hide-details="auto"
      data-field="system-prompt"
      @update:model-value="pickPrompt"
    >
      <template #selection="{ item }">
        <span class="chat-settings-fields__selection" :title="item.title">{{ item.title }}</span>
      </template>
    </VAutocomplete>
    <VTextField
      v-model="temperatureText"
      type="number"
      :step="TEMPERATURE_STEP"
      :min="TEMPERATURE_MIN"
      :max="TEMPERATURE_MAX"
      :label="t('llm_providers.chats.settings.temperature')"
      :placeholder="t('llm_providers.chats.settings.default')"
      :hint="t('llm_providers.chats.settings.temperature_hint')"
      :rules="[temperatureRule]"
      :disabled="disabled"
      persistent-placeholder
      hide-details="auto"
      data-field="temperature"
      @blur="commitTemperature"
      @keydown.enter="commitTemperature"
    />
    <VTextField
      v-model="maxTokensText"
      type="number"
      step="1"
      :min="MAX_TOKENS_MIN"
      :max="MAX_TOKENS_MAX"
      :label="t('llm_providers.chats.settings.max_tokens')"
      :placeholder="t('llm_providers.chats.settings.default')"
      :hint="t('llm_providers.chats.settings.max_tokens_hint')"
      :rules="[maxTokensRule]"
      :disabled="disabled"
      persistent-placeholder
      hide-details="auto"
      data-field="max-tokens"
      @blur="commitMaxTokens"
      @keydown.enter="commitMaxTokens"
    />
  </div>
</template>

<style scoped>
.chat-settings-fields {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* The selection on one line: a long prompt title in a 320 px column wrapped onto three lines and ran
   over the field's label. */
.chat-settings-fields__selection {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
