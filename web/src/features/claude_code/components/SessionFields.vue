<script setup lang="ts">
// A session's settings as form fields — the same set in the new session dialog and in the session's
// panel. The workspace list comes from the base `workspace` module: the `workbench` server starts
// bound to the chosen one, and without a choice the agent picks a workspace itself.
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'

import { useWorkspaceContextStore } from '@/features/workspace/stores/workspace-context.store'

import type { SessionOptions, SessionSettings } from '../api'
import { MODEL_MAX, MODEL_SUGGESTIONS, SYSTEM_PROMPT_APPEND_MAX, TITLE_MAX } from '../constants'

const settings = defineModel<SessionSettings>({ required: true })

const props = defineProps<{
  options: SessionOptions | null
  disabled?: boolean
}>()

const { t } = useI18n()
const workspaces = useWorkspaceContextStore()

onMounted(() => void workspaces.ensure())

const modeItems = computed(() =>
  (props.options?.permission_modes ?? []).map(mode => ({ title: t(`claude_code.mode.${mode}`), value: mode })),
)
const workspaceItems = computed(() => workspaces.items.map(item => ({ title: item.title, value: item.code })))
const usesWorkbench = computed(() => settings.value.mcp_servers.includes('workbench'))

function patch(changes: Partial<SessionSettings>) {
  settings.value = { ...settings.value, ...changes }
}

function toggleServer(code: string, on: boolean | null) {
  const set = new Set(settings.value.mcp_servers)
  if (on) set.add(code)
  else set.delete(code)
  patch({ mcp_servers: [...set] })
}
</script>

<template>
  <div class="session-fields">
    <VTextField
      :model-value="settings.title"
      :label="t('claude_code.fields.title')"
      :hint="t('claude_code.fields.title_hint')"
      :maxlength="TITLE_MAX"
      :disabled="disabled"
      persistent-hint
      @update:model-value="patch({ title: $event ?? '' })"
    />
    <VTextField
      :model-value="settings.cwd"
      :label="t('claude_code.fields.cwd')"
      :hint="t('claude_code.fields.cwd_hint')"
      :disabled="disabled"
      persistent-hint
      class="session-fields__mono"
      data-field="cwd"
      @update:model-value="patch({ cwd: $event ?? '' })"
    />
    <VCombobox
      :model-value="settings.model"
      :items="MODEL_SUGGESTIONS"
      :label="t('claude_code.fields.model')"
      :hint="t('claude_code.fields.model_hint')"
      :counter="MODEL_MAX"
      :disabled="disabled"
      clearable
      persistent-hint
      @update:model-value="patch({ model: ($event as string | null) || null })"
    />
    <VSelect
      :model-value="settings.permission_mode"
      :items="modeItems"
      :label="t('claude_code.fields.permission_mode')"
      :hint="t(`claude_code.mode_hint.${settings.permission_mode}`)"
      :disabled="disabled"
      persistent-hint
      @update:model-value="patch({ permission_mode: $event })"
    />

    <div class="session-fields__group" data-section="mcp">
      <div class="session-fields__group-title">{{ t('claude_code.fields.mcp') }}</div>
      <div class="session-fields__group-hint">{{ t('claude_code.fields.mcp_hint') }}</div>
      <div v-if="!options?.servers.length" class="session-fields__group-hint">{{ t('claude_code.fields.mcp_none') }}</div>
      <VCheckbox
        v-for="code in options?.servers ?? []"
        :key="code"
        :model-value="settings.mcp_servers.includes(code)"
        :label="code"
        :disabled="disabled"
        density="compact"
        hide-details
        :data-server="code"
        @update:model-value="toggleServer(code, $event)"
      />
      <VCheckbox
        :model-value="settings.inherit_mcp"
        :label="t('claude_code.fields.inherit_mcp')"
        :hint="t('claude_code.fields.inherit_mcp_hint')"
        :disabled="disabled"
        density="compact"
        persistent-hint
        data-field="inherit-mcp"
        class="mt-1"
        @update:model-value="patch({ inherit_mcp: $event === true })"
      />
      <VSelect
        v-if="usesWorkbench"
        :model-value="settings.workspace"
        :items="workspaceItems"
        :label="t('claude_code.fields.workspace')"
        :hint="t('claude_code.fields.workspace_hint')"
        :disabled="disabled"
        clearable
        persistent-hint
        class="mt-2"
        @update:model-value="patch({ workspace: $event ?? null })"
      />
    </div>

    <VTextarea
      :model-value="settings.system_prompt_append"
      :label="t('claude_code.fields.system_prompt_append')"
      :hint="t('claude_code.fields.system_prompt_append_hint')"
      :counter="SYSTEM_PROMPT_APPEND_MAX"
      :disabled="disabled"
      rows="2"
      auto-grow
      persistent-hint
      @update:model-value="patch({ system_prompt_append: $event ?? '' })"
    />
  </div>
</template>

<style scoped>
.session-fields {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.session-fields__mono :deep(input) {
  font-family: var(--font-mono);
  font-size: 13px;
}

.session-fields__group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.session-fields__group-title {
  font-size: 14px;
  font-weight: 600;
}

.session-fields__group-hint {
  font-size: 12px;
  color: var(--text-faint);
  margin-bottom: 4px;
}
</style>
