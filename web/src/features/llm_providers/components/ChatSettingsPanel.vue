<script setup lang="ts">
// The «Chat settings» panel on the chat page. The model, its settings and the system prompt change at
// any moment, and every finished field is saved at once (`PATCH /sessions/{id}`): the next turn goes
// with it. There is no «Save» button — a forgotten save would turn into a turn by the wrong model. A
// refusal returns the fields to what the chat really has.
//
// The prompt library is loaded by the page, not the panel: the feed needs the same library to name
// the prompt in its change marks.
import { onActivated, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { errorText } from '@/api/errorText'
import { pushToast } from '@/composables/useToasts'

import {
  chatSettingsOf,
  listModels,
  updateChatSettings,
  type ChatSession,
  type ChatSettingsUpdate,
  type ChatSettingsValue,
  type LlmModel,
  type PromptGroup,
  type SystemPrompt,
} from '../api'
import ChatSettingsFields from './ChatSettingsFields.vue'

const props = defineProps<{
  session: ChatSession
  prompts: SystemPrompt[]
  groups: PromptGroup[]
  promptsLoaded: boolean
  promptsLoading?: boolean
  disabled?: boolean
}>()

const emit = defineEmits<{ updated: [session: ChatSession] }>()

const { t } = useI18n()

const models = ref<LlmModel[]>([])
const loadingModels = ref(false)
const saving = ref(false)
const value = ref<ChatSettingsValue>(chatSettingsOf(props.session.meta))

watch(
  () => props.session,
  (session) => { value.value = chatSettingsOf(session.meta) },
)

async function loadModels() {
  loadingModels.value = true
  try {
    models.value = await listModels()
  } finally {
    loadingModels.value = false
  }
}

// The panel mounts on an already shown page too (by the «Settings» button on a narrow window), while
// its onActivated fires only when the page itself arrives: the first list comes on mount. The
// registry may have been edited while the page lay in the cache — on return the list is reread; on
// the page's first show onActivated follows onMounted and sends no second request.
onMounted(loadModels)
onActivated(() => {
  if (!loadingModels.value) void loadModels()
})

function changesOf(next: ChatSettingsValue, current: ChatSettingsValue): ChatSettingsUpdate {
  const body: ChatSettingsUpdate = {}
  if (next.model && (next.model !== current.model || next.provider !== current.provider)) {
    body.model = next.model
    if (next.provider) body.provider = next.provider
  }
  if (next.temperature !== current.temperature) body.temperature = next.temperature
  if (next.max_tokens !== current.max_tokens) body.max_tokens = next.max_tokens
  if (next.system_prompt !== current.system_prompt) body.system_prompt = next.system_prompt
  return body
}

async function save(next: ChatSettingsValue) {
  const current = chatSettingsOf(props.session.meta)
  value.value = next
  const body = changesOf(next, current)
  if (Object.keys(body).length === 0) return
  saving.value = true
  try {
    emit('updated', await updateChatSettings(props.session.id, body, { report: false }))
  } catch (e) {
    pushToast(errorText(e), 'error')
    value.value = current
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <VCard variant="outlined" rounded="lg" class="chat-settings" data-panel="chat-settings">
    <div class="chat-settings__head">
      <span class="chat-settings__title">{{ t('llm_providers.chats.settings.title') }}</span>
      <VProgressCircular v-if="saving" indeterminate size="14" width="2" />
    </div>
    <ChatSettingsFields
      :model-value="value"
      :models="models"
      :prompts="prompts"
      :groups="groups"
      :prompts-loaded="promptsLoaded"
      :loading="loadingModels"
      :prompts-loading="promptsLoading"
      :disabled="disabled || saving"
      @update:model-value="save"
    />
    <p class="chat-settings__note">{{ t('llm_providers.chats.settings.note') }}</p>
  </VCard>
</template>

<style scoped>
.chat-settings {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 16px;
}

.chat-settings__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 20px;
}

.chat-settings__title {
  font-size: 14px;
  font-weight: 600;
}

.chat-settings__note {
  margin: 0;
  font-size: 12px;
  color: var(--text-faint);
}
</style>
