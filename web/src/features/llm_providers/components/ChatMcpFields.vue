<script setup lang="ts">
// A chat's MCP servers — switches shared by the new chat dialog and the panel on the chat page. A
// chat switches a server on whole: the model sees all its tools, and their names under the switch
// are for reference. The list is the installation's servers (`GET /mcp-servers`), the value — the
// codes of the switched-on ones. A switched-on server the installation does not have right now stands
// among the «unavailable» until it is switched off: otherwise it would hang silently in the chat's set.
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import SwitchPanel from '@/components/SwitchPanel.vue'

import type { ChatMcpServer } from '../api'
import { TOOL_NAME_SEPARATOR } from '../constants'

const props = defineProps<{
  servers: ChatMcpServer[]
  loading?: boolean
  disabled?: boolean
}>()

const value = defineModel<string[]>({ required: true })

const { t } = useI18n()

const enabled = computed(() => new Set(value.value))
const known = computed(() => new Set(props.servers.map(server => server.code)))
// While the server list loads, any switched-on server would look «unavailable».
const missing = computed(() =>
  props.loading ? [] : value.value.filter(code => !known.value.has(code)),
)

function toolNames(server: ChatMcpServer): string {
  const prefix = `${server.code}${TOOL_NAME_SEPARATOR}`
  return server.tools
    .map(tool => (tool.name.startsWith(prefix) ? tool.name.slice(prefix.length) : tool.name))
    .join(', ')
}

function setServer(code: string, on: boolean) {
  const rest = value.value.filter(item => item !== code)
  value.value = on ? [...rest, code] : rest
}
</script>

<template>
  <div class="chat-mcp-fields">
    <div v-if="loading && servers.length === 0" class="chat-mcp-fields__empty">
      <VProgressCircular indeterminate size="16" width="2" />
    </div>
    <p v-else-if="servers.length === 0 && missing.length === 0" class="chat-mcp-fields__empty">
      {{ t('llm_providers.chats.mcp.no_servers') }}
    </p>

    <SwitchPanel
      v-for="server in servers"
      :key="server.code"
      :model-value="enabled.has(server.code)"
      :title="server.code"
      :disabled="disabled"
      :data-server="server.code"
      @update:model-value="setServer(server.code, $event)"
    >
      <span v-if="server.error" class="chat-mcp-fields__error">
        {{ t('llm_providers.chats.mcp.server_error', { error: server.error }) }}
      </span>
      <template v-else>
        <span class="chat-mcp-fields__count">{{ t('llm_providers.chats.mcp.tools', server.tools.length) }}</span>
        <span class="chat-mcp-fields__tools" :title="toolNames(server)">{{ toolNames(server) }}</span>
      </template>
    </SwitchPanel>

    <SwitchPanel
      v-for="code in missing"
      :key="code"
      :model-value="true"
      :title="code"
      :description="t('llm_providers.chats.mcp.missing')"
      :disabled="disabled"
      tone="warning"
      :data-server="code"
      @update:model-value="setServer(code, $event)"
    />
  </div>
</template>

<style scoped>
.chat-mcp-fields {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chat-mcp-fields__empty {
  margin: 0;
  font-size: 13px;
  color: var(--text-faint);
}

.chat-mcp-fields__count {
  display: block;
}

/* The tool names are for reference: two lines, the full list in the tooltip. */
.chat-mcp-fields__tools {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-family: var(--font-mono, monospace);
  font-size: 11px;
}

.chat-mcp-fields__error {
  color: rgb(var(--v-theme-warning));
  word-break: break-word;
}
</style>
