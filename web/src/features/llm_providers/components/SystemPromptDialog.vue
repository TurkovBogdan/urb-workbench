<script setup lang="ts">
// The system prompt dialog: the group, the code, the title, the description, the text and the
// position. One for creating and for editing. Changing the group here is the second way to move a
// prompt besides dragging: the prompt leaves with the same `sort`, and that number sets its place in
// the new group.
//
// The code is checked in the form by the same rule as on the backend — the refusal comes before
// «Save», not after. Only the backend knows a taken code: its refusal (409) stays in the dialog next to
// the fields.
//
// A dialog with changes is not closed by Escape or a click outside — the way out is only the × and
// «Cancel»: a prompt's text runs to tens of thousands of characters, and one key took it away whole. A
// text past the limit is not cut but refused by the counter: a cut tail of a long prompt would go
// unnoticed.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import {
  createSystemPrompt,
  updateSystemPrompt,
  type PromptGroup,
  type SystemPrompt,
  type SystemPromptBody,
} from '../api'
import {
  PROMPT_CODE_MAX,
  PROMPT_CODE_PATTERN,
  PROMPT_DESCRIPTION_MAX,
  PROMPT_TEXT_MAX,
  PROMPT_TITLE_MAX,
  SORT_DEFAULT,
} from '../constants'
import { fieldNumber } from '../prompts'

const open = defineModel<boolean>({ required: true })

const props = defineProps<{
  /** Editing an existing prompt; `null` — creating one. */
  prompt: SystemPrompt | null
  /** The new prompt's group — the one whose card «Add» was pressed in. */
  groupId: number | null
  groups: PromptGroup[]
}>()

const emit = defineEmits<{ saved: [] }>()

const { t } = useI18n()

const groupId = ref<number | null>(null)
const code = ref('')
const title = ref('')
const description = ref('')
const text = ref('')
const sort = ref<number | null>(SORT_DEFAULT)
const saving = ref(false)
const error = ref<string | null>(null)

const creating = computed(() => props.prompt === null)
const groupItems = computed(() => props.groups.map((g) => ({ title: g.title, value: g.id })))

const codeValid = computed(() => PROMPT_CODE_PATTERN.test(code.value.trim()))
const textValid = computed(() => text.value.length <= PROMPT_TEXT_MAX)
const valid = computed(
  () => groupId.value !== null && codeValid.value && textValid.value && title.value.trim().length > 0,
)

const codeRule = (value: string) =>
  !value.trim() || PROMPT_CODE_PATTERN.test(value.trim()) || t('llm_providers.prompts.form.code_rule')
const textRule = (value: string) =>
  value.length <= PROMPT_TEXT_MAX || t('llm_providers.prompts.form.text_too_long', { max: PROMPT_TEXT_MAX })

const chatCount = computed(() => props.prompt?.chat_count ?? 0)
const codeHint = computed(() =>
  chatCount.value > 0
    ? t('llm_providers.prompts.form.code_used', chatCount.value)
    : t('llm_providers.prompts.form.code_hint'),
)

const formState = () =>
  JSON.stringify([groupId.value, code.value, title.value, description.value, text.value, sort.value])
const openedState = ref('')
const dirty = computed(() => formState() !== openedState.value)

watch(() => [open.value, props.prompt, props.groupId] as const, ([isOpen, prompt, group]) => {
  if (!isOpen) return
  groupId.value = prompt?.group_id ?? group
  code.value = prompt?.code ?? ''
  title.value = prompt?.title ?? ''
  description.value = prompt?.description ?? ''
  text.value = prompt?.text ?? ''
  sort.value = prompt?.sort ?? SORT_DEFAULT
  error.value = null
  openedState.value = formState()
}, { immediate: true })

async function save() {
  if (!valid.value || saving.value || groupId.value === null) return
  saving.value = true
  error.value = null
  const body: SystemPromptBody = {
    group_id: groupId.value,
    code: code.value.trim(),
    title: title.value.trim(),
    description: description.value.trim(),
    text: text.value,
    sort: fieldNumber(sort.value, SORT_DEFAULT),
  }
  try {
    await (props.prompt
      ? updateSystemPrompt(props.prompt.id, body, { report: false })
      : createSystemPrompt(body, { report: false }))
    open.value = false
    emit('saved')
  } catch (e) {
    error.value = errorText(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AppDialog
    v-model="open"
    :title="creating ? t('llm_providers.prompts.form.create_title') : t('llm_providers.prompts.form.edit_title')"
    :description="props.prompt?.code"
    size="wide"
    scrollable
    :persistent="saving || dirty"
    :close-disabled="saving"
  >
    <form class="prompt-form" @submit.prevent="save">
      <div class="prompt-form__row">
        <VSelect
          v-model="groupId"
          :items="groupItems"
          :label="t('llm_providers.prompts.form.group')"
          :chips="false"
          hide-details
        />
        <VTextField
          v-model="code"
          :label="t('llm_providers.prompts.form.code')"
          :hint="codeHint"
          :rules="[codeRule]"
          :maxlength="PROMPT_CODE_MAX"
          persistent-hint
          class="prompt-form__code"
        />
      </div>

      <VTextField
        v-model="title"
        :label="t('llm_providers.prompts.form.title')"
        :maxlength="PROMPT_TITLE_MAX"
        hide-details
        autofocus
      />

      <VTextarea
        v-model="description"
        :label="t('llm_providers.prompts.form.description')"
        :maxlength="PROMPT_DESCRIPTION_MAX"
        rows="2"
        hide-details
      />

      <!-- A fixed height with scrolling, not `auto-grow`: in this project the global `min-height` of the
           fields beats auto-grow's measured height. -->
      <VTextarea
        v-model="text"
        :label="t('llm_providers.prompts.form.text')"
        :counter="PROMPT_TEXT_MAX"
        :rules="[textRule]"
        persistent-counter
        rows="12"
        hide-details="auto"
        class="prompt-form__text"
      />

      <VNumberInput
        v-model="sort"
        :label="t('llm_providers.prompts.form.sort')"
        :hint="t('llm_providers.prompts.sort_hint')"
        persistent-hint
        :min="0"
        :step="10"
        control-variant="stacked"
        inset
        class="prompt-form__sort"
      />

      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
    </form>

    <template #actions>
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="primary" variant="flat" :loading="saving" :disabled="!valid" @click="save">
        {{ creating ? t('common.action.add') : t('common.action.save') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.prompt-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.prompt-form__row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  align-items: start;
}

.prompt-form__text :deep(textarea) {
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 18px;
}

.prompt-form__sort {
  max-width: 220px;
}
</style>
