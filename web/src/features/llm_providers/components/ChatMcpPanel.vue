<script setup lang="ts">
// The «MCP servers» panel on the chat page: the installation's servers are switched on and off at any
// moment, whole, and every switch is saved at once (`PATCH /sessions/{id}` with `mcp_servers`). The
// next model call sees the tools of the new set, and a tool of a server switched off mid-turn does not
// run in this turn either. A refusal returns the switches to what the chat really has.
import { computed, onActivated, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconRefresh } from '@tabler/icons-vue'

import { errorText } from '@/api/errorText'
import { pushToast } from '@/composables/useToasts'

import { listChatMcpServers, updateChatSettings, type ChatMcpServer, type ChatSession } from '../api'
import ChatMcpFields from './ChatMcpFields.vue'

const props = defineProps<{
  session: ChatSession
  disabled?: boolean
}>()

const emit = defineEmits<{ updated: [session: ChatSession] }>()

const { t } = useI18n()

const servers = ref<ChatMcpServer[]>([])
const loading = ref(false)
const saving = ref(false)
const value = ref<string[]>([...(props.session.meta.mcp_servers ?? [])])

watch(
  () => props.session,
  (session) => { value.value = [...(session.meta.mcp_servers ?? [])] },
)

const enabledCount = computed(() => value.value.length)

async function loadServers() {
  loading.value = true
  try {
    servers.value = await listChatMcpServers({ report: false })
  } catch (e) {
    pushToast(errorText(e), 'error')
  } finally {
    loading.value = false
  }
}

// As with the settings panel: the panel mounts on an already shown page too (by the button on a
// narrow window), while onActivated fires only when the page itself arrives. The servers may have
// changed while the page lay in the cache — on return the list is reread.
onMounted(loadServers)
onActivated(() => {
  if (!loading.value) void loadServers()
})

async function save(next: string[]) {
  const current = [...(props.session.meta.mcp_servers ?? [])]
  value.value = next
  saving.value = true
  try {
    emit('updated', await updateChatSettings(props.session.id, { mcp_servers: next }, { report: false }))
  } catch (e) {
    pushToast(errorText(e), 'error')
    value.value = current
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <VCard variant="outlined" rounded="lg" class="chat-mcp" data-panel="chat-mcp">
    <div class="chat-mcp__head">
      <span class="chat-mcp__title">{{ t('llm_providers.chats.mcp.title') }}</span>
      <span v-if="enabledCount" class="chat-mcp__badge">{{ enabledCount }}</span>
      <VSpacer />
      <VProgressCircular v-if="saving" indeterminate size="14" width="2" />
      <VBtn
        v-else
        :icon="IconRefresh"
        size="x-small"
        variant="text"
        :loading="loading"
        :aria-label="t('llm_providers.chats.mcp.refresh')"
        :title="t('llm_providers.chats.mcp.refresh')"
        data-action="mcp-refresh"
        @click="loadServers"
      />
    </div>
    <ChatMcpFields
      :model-value="value"
      :servers="servers"
      :loading="loading"
      :disabled="disabled || saving"
      @update:model-value="save"
    />
    <p class="chat-mcp__note">{{ t('llm_providers.chats.mcp.note') }}</p>
  </VCard>
</template>

<style scoped>
.chat-mcp {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}

.chat-mcp__head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 20px;
}

.chat-mcp__title {
  font-size: 14px;
  font-weight: 600;
}

.chat-mcp__badge {
  min-width: 18px;
  padding: 0 6px;
  border-radius: 9px;
  font-size: 11px;
  line-height: 18px;
  text-align: center;
  color: rgb(var(--v-theme-on-primary));
  background: rgb(var(--v-theme-primary));
}

.chat-mcp__note {
  margin: 0;
  font-size: 12px;
  color: var(--text-faint);
}
</style>
