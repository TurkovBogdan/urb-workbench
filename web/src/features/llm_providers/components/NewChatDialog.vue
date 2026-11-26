<script setup lang="ts">
// The new chat dialog: the model, its settings, the system prompt, the MCP servers and an optional
// title. The model list is the registry's enabled models not said to be non-chat: `null` in
// `supports_chat` means «nobody said», and the person switched such a model on themselves. An empty
// setting is the module's default. Every dialog starts the prompt and the servers empty: a chat's role
// and tools are chosen explicitly, not inherited from the previous dialog. All of it changes later on
// the chat page.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import {
  createChatSession,
  listChatMcpServers,
  listModels,
  listPromptGroups,
  listSystemPrompts,
  type ChatMcpServer,
  type ChatSession,
  type ChatSettingsValue,
  type LlmModel,
  type PromptGroup,
  type SystemPrompt,
} from '../api'
import { CHAT_TITLE_MAX } from '../constants'
import ChatMcpFields from './ChatMcpFields.vue'
import ChatSettingsFields from './ChatSettingsFields.vue'

const open = defineModel<boolean>({ required: true })

const emit = defineEmits<{ created: [session: ChatSession] }>()

const { t } = useI18n()

const models = ref<LlmModel[]>([])
const loadingModels = ref(false)
const settings = ref<ChatSettingsValue>({
  provider: null,
  model: null,
  temperature: null,
  max_tokens: null,
  system_prompt: null,
})
const settingsValid = ref(true)
const title = ref('')
const saving = ref(false)
const error = ref<string | null>(null)
const servers = ref<ChatMcpServer[]>([])
const loadingServers = ref(false)
const mcpServers = ref<string[]>([])
const serversError = ref<string | null>(null)
const prompts = ref<SystemPrompt[]>([])
const promptGroups = ref<PromptGroup[]>([])
const loadingPrompts = ref(false)
const promptsLoaded = ref(false)

// The servers do not hold the dialog up: a server without a connection is a reason to create the chat
// without it, not a refusal.
async function loadServers() {
  loadingServers.value = true
  serversError.value = null
  try {
    servers.value = await listChatMcpServers({ report: false })
  } catch (e) {
    serversError.value = errorText(e)
  } finally {
    loadingServers.value = false
  }
}

// Nor does the library: if it did not arrive, the chat is created without a prompt, and the toast
// told of the refusal.
async function loadPrompts() {
  loadingPrompts.value = true
  try {
    ;[promptGroups.value, prompts.value] = await Promise.all([listPromptGroups(), listSystemPrompts()])
    promptsLoaded.value = true
  } catch {
    promptsLoaded.value = false
  } finally {
    loadingPrompts.value = false
  }
}

const chatModels = computed(() =>
  models.value
    .filter(m => m.enabled && m.supports_chat !== false)
    .sort((a, b) => a.provider.localeCompare(b.provider) || a.model.localeCompare(b.model)),
)

const canCreate = computed(() => !!settings.value.model && settingsValid.value)

watch(open, async (isOpen) => {
  if (!isOpen) return
  title.value = ''
  error.value = null
  mcpServers.value = []
  settings.value = { ...settings.value, system_prompt: null }
  void loadServers()
  void loadPrompts()
  loadingModels.value = true
  try {
    models.value = await listModels()
    const { provider, model } = settings.value
    if (!chatModels.value.some(m => m.provider === provider && m.model === model)) {
      const first = chatModels.value[0]
      settings.value = { ...settings.value, provider: first?.provider ?? null, model: first?.model ?? null }
    }
  } catch (e) {
    error.value = errorText(e)
  } finally {
    loadingModels.value = false
  }
}, { immediate: true })

async function create() {
  const { provider, model, temperature, max_tokens, system_prompt } = settings.value
  if (!provider || !model || !settingsValid.value || saving.value) return
  saving.value = true
  error.value = null
  try {
    const session = await createChatSession(
      {
        provider,
        model,
        title: title.value.trim() || null,
        temperature,
        max_tokens,
        system_prompt,
        mcp_servers: mcpServers.value,
      },
      { report: false },
    )
    open.value = false
    emit('created', session)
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
    :title="t('llm_providers.chats.form.title')"
    size="base"
    :persistent="saving"
    :close-disabled="saving"
  >
    <form class="new-chat" @submit.prevent="create">
      <ChatSettingsFields
        v-model="settings"
        v-model:valid="settingsValid"
        :models="models"
        :prompts="prompts"
        :groups="promptGroups"
        :prompts-loaded="promptsLoaded"
        :loading="loadingModels"
        :prompts-loading="loadingPrompts"
      />

      <VAlert
        v-if="!loadingModels && chatModels.length === 0"
        type="info"
        variant="tonal"
        density="compact"
      >
        {{ t('llm_providers.chats.form.no_models') }}
      </VAlert>

      <VTextField
        v-model="title"
        :label="t('llm_providers.chats.form.name')"
        :hint="t('llm_providers.chats.form.name_hint')"
        :maxlength="CHAT_TITLE_MAX"
        persistent-hint
      />

      <div class="new-chat__mcp" data-section="mcp">
        <div class="new-chat__mcp-head">
          <span class="new-chat__mcp-title">{{ t('llm_providers.chats.mcp.title') }}</span>
          <span class="new-chat__mcp-hint">{{ t('llm_providers.chats.form.mcp_hint') }}</span>
        </div>
        <VAlert v-if="serversError" type="warning" variant="tonal" density="compact">{{ serversError }}</VAlert>
        <ChatMcpFields v-model="mcpServers" :servers="servers" :loading="loadingServers" :disabled="saving" />
      </div>

      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
      <button type="submit" hidden />
    </form>

    <template #actions>
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="primary" variant="flat" :loading="saving" :disabled="!canCreate" @click="create">
        {{ t('llm_providers.chats.form.create') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.new-chat {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.new-chat__mcp {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.new-chat__mcp-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.new-chat__mcp-title {
  font-size: 14px;
  font-weight: 600;
}

.new-chat__mcp-hint {
  font-size: 12px;
  color: var(--text-faint);
}
</style>
