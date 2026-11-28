<script setup lang="ts">
// One agent session: the feed of its stored events, the composer, the permission questions and
// the session's settings.
//
// A message answers at once and the turn runs on the backend; while the session is busy the page
// rereads the events after the last one it holds. One page serves every session under the shared
// KeepAlive, so every answer is checked against the session still on screen before it is applied.
import { computed, nextTick, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref } from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useDisplay } from 'vuetify'
import {
  IconAdjustments,
  IconCheck,
  IconHandStop,
  IconPlayerStop,
  IconRobot,
  IconShieldQuestion,
  IconTool,
  IconTrash,
  IconUser,
  IconX,
} from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import ChatFeed from '@/components/chat/ChatFeed.vue'
import ChatMessage from '@/components/chat/ChatMessage.vue'
import ChatEvent from '@/components/chat/ChatEvent.vue'
import ChatComposer from '@/components/chat/ChatComposer.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import MarkdownRenderer from '@/components/markdown/renderer/MarkdownRenderer.vue'
import SectionError from '@/components/SectionError.vue'
import Spoiler from '@/components/Spoiler.vue'
import { errorText } from '@/api/errorText'
import { pushToast } from '@/composables/useToasts'
import { fmtDateTime, fmtTime } from '@/shared/utils/date'

import SessionFields from '../components/SessionFields.vue'
import {
  answerPermission,
  deleteAgentSession,
  getAgentSession,
  getSessionOptions,
  interruptAgentTurn,
  listSessionEvents,
  sendAgentTurn,
  stopAgentProcess,
  updateAgentSession,
  type AgentEvent,
  type AgentSession,
  type AgentTurn,
  type PendingPermission,
  type SessionOptions,
  type SessionSettings,
} from '../api'
import { EVENTS_POLL_MS } from '../constants'
import { buildFeed, pretty } from '../feed'

defineOptions({ inheritAttrs: false })

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const { width } = useDisplay()

const PANEL_BESIDE_MIN_WIDTH = 1280
const beside = computed(() => width.value >= PANEL_BESIDE_MIN_WIDTH)
const panelOpen = ref(false)

const sessionId = ref<number | null>(null)
const session = ref<AgentSession | null>(null)
const turns = ref<AgentTurn[]>([])
const events = ref<AgentEvent[]>([])
const pending = ref<PendingPermission[]>([])
const loading = ref(false)
const loadError = ref<unknown>(null)
const options = ref<SessionOptions | null>(null)

const draft = ref('')
const sending = ref(false)
const settings = ref<SessionSettings | null>(null)
const saving = ref(false)
const deleteOpen = ref(false)
const deleteBusy = ref(false)

const feed = ref<InstanceType<typeof ChatFeed> | null>(null)
const composer = ref<InstanceType<typeof ChatComposer> | null>(null)

const items = computed(() => buildFeed(events.value, turns.value))
const busy = computed(() => !!session.value && (session.value.running || session.value.status === 'running' || session.value.status === 'waiting'))
const pendingIds = computed(() => new Set(pending.value.map(item => item.request_id)))
const lastEventId = computed(() => events.value[events.value.length - 1]?.id ?? 0)
const totalCost = computed(() => turns.value.reduce((sum, turn) => sum + (turn.total_cost_usd ?? 0), 0))

const title = computed(() =>
  session.value ? session.value.title || t('claude_code.sessions.list.untitled') : t('claude_code.session.page.title'),
)
const description = computed(() => {
  const current = session.value
  if (!current) return undefined
  return [current.cwd, current.model || t('claude_code.session.default_model'), t(`claude_code.status.${current.status}`)].join(' · ')
})

function idOf(raw: unknown): number | null {
  const id = Number(raw)
  return Number.isInteger(id) && id > 0 ? id : null
}

function settingsOf(current: AgentSession): SessionSettings {
  return {
    title: current.title,
    cwd: current.cwd,
    model: current.model,
    permission_mode: current.permission_mode,
    system_prompt_append: current.system_prompt_append,
    mcp_servers: [...current.mcp_servers],
    inherit_mcp: current.inherit_mcp,
    workspace: current.workspace,
  }
}

let pollTimer: ReturnType<typeof setTimeout> | null = null

function stopPolling() {
  if (pollTimer !== null) clearTimeout(pollTimer)
  pollTimer = null
}

function schedulePoll(id: number) {
  stopPolling()
  pollTimer = setTimeout(() => void poll(id), EVENTS_POLL_MS)
}

async function poll(id: number) {
  pollTimer = null
  if (sessionId.value !== id) return
  try {
    const page = await listSessionEvents(id, lastEventId.value, { report: false })
    if (sessionId.value !== id) return
    const known = new Set(events.value.map(event => event.id))
    const fresh = page.events.filter(event => !known.has(event.id))
    if (fresh.length) {
      events.value = [...events.value, ...fresh]
      await nextTick()
      feed.value?.scrollToBottom()
    }
    session.value = page.session
    turns.value = page.turns
    pending.value = page.pending
  } catch {
    // The next tick tries again; a page that cannot read stays as it was.
  }
  if (sessionId.value === id && busy.value) schedulePoll(id)
}

async function open(id: number | null) {
  stopPolling()
  sessionId.value = id
  session.value = null
  events.value = []
  turns.value = []
  pending.value = []
  draft.value = ''
  loadError.value = null
  if (id === null) return
  loading.value = true
  try {
    const detail = await getAgentSession(id, { report: false })
    if (sessionId.value !== id) return
    session.value = detail.session
    turns.value = detail.turns
    events.value = detail.events
    pending.value = detail.pending
    settings.value = settingsOf(detail.session)
    await nextTick()
    feed.value?.scrollToBottom()
    if (busy.value) schedulePoll(id)
    else composer.value?.focus()
  } catch (e) {
    if (sessionId.value === id) loadError.value = e
  } finally {
    if (sessionId.value === id) loading.value = false
  }
}

let mounting = true

onMounted(() => void open(idOf(route.params.id)))

onActivated(() => {
  getSessionOptions().then((loaded) => { options.value = loaded }).catch(() => {})
  if (mounting) {
    mounting = false
    return
  }
  void open(idOf(route.params.id))
})

onBeforeRouteUpdate((to, from) => {
  if (to.params.id !== from.params.id) void open(idOf(to.params.id))
})

onDeactivated(stopPolling)
onBeforeUnmount(stopPolling)

async function send(text: string) {
  const id = sessionId.value
  if (id === null || !text.trim() || busy.value || sending.value) return
  sending.value = true
  try {
    await sendAgentTurn(id, text, { report: false })
    if (sessionId.value !== id) return
    if (session.value) session.value = { ...session.value, running: true, status: 'running' }
    void poll(id)
  } catch (e) {
    if (sessionId.value === id) draft.value = text
    pushToast(errorText(e), 'error')
  } finally {
    sending.value = false
  }
}

async function answer(requestId: string, allow: boolean) {
  const id = sessionId.value
  if (id === null) return
  try {
    await answerPermission(id, requestId, allow, { report: false })
  } catch (e) {
    pushToast(errorText(e), 'error')
  }
  if (sessionId.value === id) void poll(id)
}

async function interrupt() {
  const id = sessionId.value
  if (id === null) return
  try {
    await interruptAgentTurn(id, { report: false })
  } catch (e) {
    pushToast(errorText(e), 'error')
  }
  if (sessionId.value === id) void poll(id)
}

async function stopProcess() {
  const id = sessionId.value
  if (id === null) return
  try {
    await stopAgentProcess(id)
  } finally {
    if (sessionId.value === id) await open(id)
  }
}

async function saveSettings() {
  const id = sessionId.value
  if (id === null || !settings.value || saving.value) return
  saving.value = true
  try {
    const updated = await updateAgentSession(id, settings.value, { report: false })
    if (sessionId.value !== id) return
    session.value = updated
    settings.value = settingsOf(updated)
    pushToast(t('claude_code.session.settings_saved'), 'success')
  } catch (e) {
    pushToast(errorText(e), 'error')
  } finally {
    saving.value = false
  }
}

async function confirmDelete() {
  const id = sessionId.value
  if (id === null) return
  deleteBusy.value = true
  try {
    await deleteAgentSession(id)
    deleteOpen.value = false
    void router.replace({ name: 'agents-sessions' })
  } finally {
    deleteBusy.value = false
  }
}

function money(value: number | null): string {
  return value === null ? '—' : `$${value.toFixed(4)}`
}

function seconds(ms: number | null): string {
  return ms === null ? '—' : t('claude_code.feed.seconds', { s: (ms / 1000).toFixed(1) })
}
</script>

<template>
  <PageLayout>
    <div class="agent">
      <PageHeader
        :title="title"
        :description="description"
        :loading="loading && !session"
        :back-to="{ name: 'agents-sessions' }"
      >
        <template #actions>
          <VBtn
            v-if="session && !beside"
            variant="text"
            :prepend-icon="IconAdjustments"
            :active="panelOpen"
            data-action="settings"
            @click="panelOpen = !panelOpen"
          >
            {{ t('claude_code.session.action.settings') }}
          </VBtn>
          <VBtn
            v-if="session?.live"
            variant="text"
            :prepend-icon="IconPlayerStop"
            data-action="stop"
            @click="stopProcess"
          >
            {{ t('claude_code.session.action.stop') }}
          </VBtn>
          <VBtn variant="text" :prepend-icon="IconTrash" :disabled="!session" data-action="delete" @click="deleteOpen = true">
            {{ t('claude_code.session.action.delete') }}
          </VBtn>
        </template>
      </PageHeader>

      <VCard v-if="loadError && !session" variant="outlined" rounded="lg">
        <SectionError :error="loadError" />
      </VCard>

      <div v-else class="agent__body" :class="{ 'agent__body--stacked': !beside }">
        <VCard v-if="session && settings && (beside || panelOpen)" variant="outlined" rounded="lg" class="agent__side">
          <VCardTitle class="agent__side-title">{{ t('claude_code.session.settings') }}</VCardTitle>
          <VCardText>
            <SessionFields v-model="settings" :options="options" :disabled="saving || busy" />
            <div class="agent__side-hint">{{ t('claude_code.session.settings_hint') }}</div>
          </VCardText>
          <VCardActions>
            <VSpacer />
            <VBtn color="primary" variant="flat" :loading="saving" :disabled="busy" data-action="save-settings" @click="saveSettings">
              {{ t('common.action.save') }}
            </VBtn>
          </VCardActions>
        </VCard>

        <VCard variant="outlined" rounded="lg" class="agent__conversation">
          <ChatFeed
            ref="feed"
            :loading="loading && !session"
            :empty="items.length === 0"
            :empty-text="t('claude_code.feed.empty')"
          >
            <template #toolbar>
              <VChip size="small" variant="tonal" color="primary" :prepend-icon="IconRobot">
                {{ session?.model || t('claude_code.session.default_model') }}
              </VChip>
              <VChip size="small" variant="tonal">{{ t(`claude_code.mode.${session?.permission_mode ?? 'default'}`) }}</VChip>
              <VChip v-if="session?.live" size="small" variant="tonal" color="success" data-chip="live">
                {{ t('claude_code.session.live') }}
              </VChip>
              <VSpacer />
              <span v-if="turns.length" class="agent__cost">{{ money(totalCost) }}</span>
            </template>

            <template v-for="item in items" :key="item.key">
              <ChatMessage
                v-if="item.kind === 'prompt'"
                side="right"
                tone="accent"
                :author="t('claude_code.feed.you')"
                :author-icon="IconUser"
                :time="fmtTime(item.at)"
                :time-title="fmtDateTime(item.at)"
              >
                <div class="agent__prompt">{{ item.text }}</div>
              </ChatMessage>

              <ChatMessage
                v-else-if="item.kind === 'assistant'"
                side="left"
                tone="muted"
                :author="item.parent ? t('claude_code.feed.subagent', { model: item.model }) : item.model"
                :author-icon="IconRobot"
                :time="fmtTime(item.at)"
                :time-title="fmtDateTime(item.at)"
                :class="{ 'agent__sub': item.parent }"
              >
                <template v-for="(block, index) in item.blocks" :key="index">
                  <Spoiler v-if="block.kind === 'thinking'" :title="t('claude_code.feed.thinking')" class="agent__thinking">
                    <div class="agent__thinking-text">{{ block.text }}</div>
                  </Spoiler>
                  <div v-else-if="block.kind === 'text'" class="agent__markdown">
                    <MarkdownRenderer :text="block.text" compact />
                  </div>
                  <div
                    v-else
                    class="agent__call"
                    :class="{ 'agent__call--error': block.call.result?.is_error }"
                    :data-call="block.call.name"
                  >
                    <div class="agent__call-head">
                      <VIcon :icon="IconTool" size="14" />
                      <span class="agent__call-name">{{ block.call.name }}</span>
                      <VSpacer />
                      <VChip v-if="block.call.result?.is_error" size="x-small" color="error" variant="tonal">
                        {{ t('claude_code.feed.tool_error') }}
                      </VChip>
                      <span v-else-if="!block.call.result && busy" class="agent__call-state">
                        <VProgressCircular indeterminate size="12" width="2" />
                      </span>
                    </div>
                    <Spoiler :title="t('claude_code.feed.arguments')" dense class="agent__call-part">
                      <pre class="agent__pre">{{ pretty(block.call.input) }}</pre>
                    </Spoiler>
                    <Spoiler v-if="block.call.result" :title="t('claude_code.feed.result')" dense class="agent__call-part">
                      <pre class="agent__pre">{{ pretty(block.call.result.content) }}</pre>
                    </Spoiler>
                  </div>
                </template>
              </ChatMessage>

              <ChatEvent v-else-if="item.kind === 'note'" :time="fmtTime(item.at)" class="agent__note">
                <template v-if="item.parent">{{ t('claude_code.feed.subagent_task') }}: </template>{{ item.text }}
              </ChatEvent>

              <ChatMessage
                v-else-if="item.kind === 'permission'"
                side="left"
                tone="warning"
                :author="t('claude_code.feed.permission')"
                :author-icon="IconShieldQuestion"
                :time="fmtTime(item.at)"
                :data-permission="item.requestId"
              >
                <div class="agent__permission-title">{{ item.title || t('claude_code.feed.permission_tool', { tool: item.tool }) }}</div>
                <pre class="agent__pre">{{ pretty(item.input) }}</pre>
                <div v-if="item.decision === null && pendingIds.has(item.requestId)" class="agent__permission-actions">
                  <VBtn size="small" color="primary" variant="flat" :prepend-icon="IconCheck" data-action="allow" @click="answer(item.requestId, true)">
                    {{ t('claude_code.feed.allow') }}
                  </VBtn>
                  <VBtn size="small" variant="tonal" :prepend-icon="IconX" data-action="deny" @click="answer(item.requestId, false)">
                    {{ t('claude_code.feed.deny') }}
                  </VBtn>
                </div>
                <VChip v-else-if="item.decision" size="x-small" variant="tonal" :color="item.decision === 'allow' ? 'success' : 'error'">
                  {{ item.decision === 'allow' ? t('claude_code.feed.allowed') : t('claude_code.feed.denied') }}
                </VChip>
                <VChip v-else size="x-small" variant="tonal">{{ t('claude_code.feed.unanswered') }}</VChip>
              </ChatMessage>

              <ChatEvent
                v-else-if="item.kind === 'result'"
                :time="fmtTime(item.at)"
                :class="item.isError && !item.interrupted ? 'agent__failed' : 'agent__result'"
              >
                <template v-if="item.interrupted">{{ t('claude_code.feed.result_interrupted') }}</template>
                <template v-else-if="item.isError">{{ t('claude_code.feed.result_error', { subtype: item.subtype ?? '' }) }}<template v-if="item.text">: {{ item.text }}</template></template>
                <template v-else>{{ t('claude_code.feed.result_done', { cost: money(item.cost), time: seconds(item.durationMs), steps: item.turns ?? '—' }) }}</template>
              </ChatEvent>

              <ChatEvent v-else-if="item.kind === 'error'" :time="fmtTime(item.at)" class="agent__failed">
                <pre class="agent__error">{{ item.text }}</pre>
              </ChatEvent>

              <ChatEvent v-else :time="fmtTime(item.at)" class="agent__system">
                {{ t('claude_code.feed.started', { details: item.text }) }}
              </ChatEvent>
            </template>

            <ChatMessage v-if="busy && !pending.length" side="left" tone="muted" :author="session?.model || ''" :author-icon="IconRobot">
              <span class="agent__working">
                <VProgressCircular indeterminate size="14" width="2" />
                {{ t('claude_code.feed.working') }}
              </span>
            </ChatMessage>

            <template #composer>
              <div v-if="busy" class="agent__busy">
                <VBtn variant="tonal" color="warning" :prepend-icon="IconHandStop" data-action="interrupt" @click="interrupt">
                  {{ t('claude_code.session.action.interrupt') }}
                </VBtn>
              </div>
              <ChatComposer
                ref="composer"
                v-model="draft"
                :disabled="busy || sending || !session"
                :placeholder="t('claude_code.feed.placeholder')"
                @send="send"
              />
            </template>
          </ChatFeed>
        </VCard>
      </div>
    </div>

    <ConfirmDialog
      v-model="deleteOpen"
      :title="t('claude_code.session.delete.title')"
      :text="t('claude_code.session.delete.text', { title })"
      :confirm-label="t('claude_code.session.action.delete')"
      :loading="deleteBusy"
      @confirm="confirmDelete"
    />
  </PageLayout>
</template>

<style scoped>
.agent {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.agent__body {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  gap: 16px;
}

.agent__side {
  order: 2;
  flex: 0 0 340px;
  max-height: 100%;
  overflow-y: auto;
}

.agent__side-title {
  font-size: 15px;
  font-weight: 600;
}

.agent__side-hint {
  margin-top: 12px;
  font-size: 12px;
  color: var(--text-faint);
}

.agent__body--stacked {
  flex-direction: column;
}

.agent__body--stacked .agent__side {
  order: 0;
  flex: 0 0 auto;
  max-height: 45vh;
}

.agent__conversation {
  position: relative;
  flex: 1 1 0;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.agent__cost {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--text-muted);
}

.agent__prompt {
  white-space: pre-wrap;
}

.agent__sub {
  margin-left: 32px;
}

.agent__thinking-text {
  white-space: pre-wrap;
  font-size: 13px;
  color: var(--text-muted);
}

.agent__call {
  margin-top: 6px;
  padding: 6px 8px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}

.agent__call--error {
  border-color: rgb(var(--v-theme-error));
}

.agent__call-head {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
}

.agent__call-name {
  font-family: var(--font-mono);
  font-weight: 500;
}

.agent__call-state {
  display: inline-flex;
  align-items: center;
}

.agent__call-part {
  margin-top: 6px;
}

.agent__pre {
  margin: 4px 0 0;
  max-height: 320px;
  overflow: auto;
  font-family: var(--font-mono);
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-word;
}

.agent__permission-title {
  font-weight: 500;
}

.agent__permission-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}

.agent__result {
  color: var(--text-muted);
}

.agent__failed {
  color: rgb(var(--v-theme-error));
}

.agent__error {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 12px;
  white-space: pre-wrap;
  text-align: left;
}

.agent__system,
.agent__note {
  color: var(--text-faint);
}

.agent__working {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--text-muted);
}

.agent__busy {
  display: flex;
  justify-content: center;
  padding: 8px 0 0;
}
</style>
