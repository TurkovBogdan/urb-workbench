<script setup lang="ts">
// The new session dialog: the working directory is required, the rest starts from the module's
// defaults. The CLI's version is shown at the top: without a found `claude` a session would only
// collect errors.
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import AppDialog from '@/components/AppDialog.vue'
import { errorText } from '@/api/errorText'

import {
  createAgentSession,
  getCliStatus,
  getSessionOptions,
  type AgentSession,
  type CliStatus,
  type SessionOptions,
  type SessionSettings,
} from '../api'
import SessionFields from './SessionFields.vue'

const open = defineModel<boolean>({ required: true })

const emit = defineEmits<{ created: [session: AgentSession] }>()

const { t } = useI18n()

const options = ref<SessionOptions | null>(null)
const cli = ref<CliStatus | null>(null)
const saving = ref(false)
const error = ref<string | null>(null)
const settings = ref<SessionSettings>(blank())

function blank(): SessionSettings {
  return {
    title: '',
    cwd: '',
    model: null,
    permission_mode: 'default',
    system_prompt_append: '',
    mcp_servers: [],
    inherit_mcp: false,
    workspace: null,
  }
}

const canCreate = computed(() => settings.value.cwd.trim().length > 0 && !saving.value)

watch(open, async (isOpen) => {
  if (!isOpen) return
  error.value = null
  settings.value = { ...blank(), cwd: settings.value.cwd }
  try {
    const [loaded, status] = await Promise.all([getSessionOptions(), getCliStatus({ report: false })])
    options.value = loaded
    cli.value = status
    settings.value = {
      ...settings.value,
      model: loaded.default_model || null,
      permission_mode: loaded.default_permission_mode,
    }
  } catch (e) {
    error.value = errorText(e)
  }
}, { immediate: true })

async function create() {
  if (!canCreate.value) return
  saving.value = true
  error.value = null
  try {
    const session = await createAgentSession({ ...settings.value, cwd: settings.value.cwd.trim() }, { report: false })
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
    :title="t('claude_code.sessions.form.title')"
    size="base"
    :persistent="saving"
    :close-disabled="saving"
  >
    <form class="new-session" @submit.prevent="create">
      <VAlert v-if="cli && !cli.version" type="warning" variant="tonal" density="compact" data-cli="missing">
        {{ t('claude_code.cli.missing', { error: cli.error ?? '' }) }}
      </VAlert>
      <div v-else-if="cli" class="new-session__cli" data-cli="found">
        {{ t('claude_code.cli.found', { version: cli.version, path: cli.path }) }}
      </div>

      <SessionFields v-model="settings" :options="options" :disabled="saving" />

      <VAlert v-if="error" type="error" variant="tonal" density="compact">{{ error }}</VAlert>
      <button type="submit" hidden />
    </form>

    <template #actions>
      <VBtn variant="text" :disabled="saving" @click="open = false">
        {{ t('common.action.cancel') }}
      </VBtn>
      <VBtn color="primary" variant="flat" :loading="saving" :disabled="!canCreate" data-action="create" @click="create">
        {{ t('claude_code.sessions.form.create') }}
      </VBtn>
    </template>
  </AppDialog>
</template>

<style scoped>
.new-session {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.new-session__cli {
  font-size: 12px;
  color: var(--text-faint);
  font-family: var(--font-mono);
}
</style>
