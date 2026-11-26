<script setup lang="ts">
// A chat's page: the open chat's feed and the composer under it — from the shared `components/chat`,
// the same ones the design system shows — and on the right the «Chat settings» and «MCP servers»
// panels: the model, its settings, the system prompt and the servers change at any moment, and the
// next model call goes with them.
//
// A prompt changed mid-conversation acts from the next message: earlier answers stay under the earlier
// one. So the feed puts a mark where the prompt recorded by the calls changed, and above the feed, next
// to the model, stands the chat's prompt now. The titles come from the library the page loads itself;
// a deleted prompt is shown by its code.
//
// The feed is built from the session journal, not from local state (`timeline.ts`): blocks — the
// person's messages, the model's answers and its tool calls with results; failed calls — `completions`
// rows with `status=error`. So after a reload, mid-failure included, the screen shows exactly what was.
// Only the turn in flight lives locally: the message shows at once, and while the turn runs the journal
// is reread — tool calls appear as they run.
//
// Pictures are attached by a paste from the clipboard (Ctrl+V anywhere in the conversation), by a drop
// onto the conversation and by the paperclip. Until sending they live in the browser
// (`URL.createObjectURL`), go with the text in one request, and the feed shows them from the storage.
// The conversation is a drop zone of the window's file guard (`useFileDropZone`): without it the guard
// would refuse the drop.
import {
  computed,
  nextTick,
  onActivated,
  onBeforeUnmount,
  onDeactivated,
  onMounted,
  ref,
  type ComponentPublicInstance,
} from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useDisplay } from 'vuetify'
import {
  IconAdjustments,
  IconPaperclip,
  IconPhotoUp,
  IconRobot,
  IconScript,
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
import ImageLightbox, { type LightboxImage } from '@/components/ImageLightbox.vue'
import MarkdownRenderer from '@/components/markdown/renderer/MarkdownRenderer.vue'
import SectionError from '@/components/SectionError.vue'
import Spoiler from '@/components/Spoiler.vue'
import { errorText } from '@/api/errorText'
import { useFileDropZone } from '@/composables/useFileDrop'
import { pushToast } from '@/composables/useToasts'
import { fmtDateTime, fmtTime } from '@/shared/utils/date'

import ChatMcpPanel from '../components/ChatMcpPanel.vue'
import ChatSettingsPanel from '../components/ChatSettingsPanel.vue'
import {
  useImageAttachments,
  type ImageAttachment,
  type ImageAttachmentRefusal,
} from '../composables/useImageAttachments'
import {
  deleteChatSession,
  getChatLimits,
  getChatSession,
  listPromptGroups,
  listSystemPrompts,
  sendChatTurn,
  type ChatLimits,
  type ChatSession,
  type ChatSessionDetail,
  type PromptGroup,
  type SystemPrompt,
} from '../api'
import { CHAT_TYPE_CHAT, TURN_POLL_MS, TURN_STOPPED_LIMIT } from '../constants'
import { buildTimeline, prettyText } from '../timeline'

defineOptions({ inheritAttrs: false })

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const { width } = useDisplay()

// Narrower than this the settings panel does not stand beside the feed: it opens by a button in the
// header and lies above the feed.
const PANEL_BESIDE_MIN_WIDTH = 1280
const beside = computed(() => width.value >= PANEL_BESIDE_MIN_WIDTH)
const panelOpen = ref(false)

const chatId = ref<number | null>(null)
const detail = ref<ChatSessionDetail | null>(null)
const detailLoading = ref(false)
const detailError = ref<unknown>(null)
const pendingText = ref<string | null>(null)
const draft = ref('')

const pendingImages = ref<ImageAttachment[]>([])
// Until the backend answers — its own defaults; the real limits arrive when the screen shows.
const limits = ref<ChatLimits>({ image_max_per_message: 4, image_upload_max_mb: 20 })
const lightbox = ref<string | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const conversation = ref<ComponentPublicInstance | null>(null)

const deleteOpen = ref(false)
const deleteBusy = ref(false)

const prompts = ref<SystemPrompt[]>([])
const promptGroups = ref<PromptGroup[]>([])
const promptsLoading = ref(false)
const promptsLoaded = ref(false)

const feed = ref<InstanceType<typeof ChatFeed> | null>(null)
const composer = ref<InstanceType<typeof ChatComposer> | null>(null)

// Under the shared KeepAlive one page serves every chat: another chat's data is not shown until the
// answer about the right one has come.
const session = computed<ChatSession | null>(() =>
  detail.value && detail.value.session.id === chatId.value ? detail.value.session : null,
)
const sending = computed(() => pendingText.value !== null)
// Only a chat takes turns; a session of another type (written by a module this installation lacks) is
// shown read-only.
const writable = computed(() => session.value?.type === CHAT_TYPE_CHAT)

const canAttach = computed(() => writable.value && !sending.value)

function refusalText(refusal: ImageAttachmentRefusal): string {
  if (refusal.kind === 'not_image') return t('llm_providers.chats.attach.not_image', { name: refusal.name })
  if (refusal.kind === 'too_many') return t('llm_providers.chats.attach.too_many', { max: refusal.max })
  return t('llm_providers.chats.attach.too_big', { name: refusal.name, max: refusal.maxMb })
}

const {
  attachments,
  addFiles,
  remove,
  clear: clearAttachments,
  take: takeAttachments,
  restore: restoreAttachments,
  revoke: revokeAttachments,
  onPaste,
  onDrop: dropFiles,
} = useImageAttachments({
  limits: computed(() => ({
    maxCount: limits.value.image_max_per_message,
    maxMb: limits.value.image_upload_max_mb,
  })),
  enabled: () => canAttach.value,
  onRefused: refusal => pushToast(refusalText(refusal), 'warn'),
})

const dropZone = useFileDropZone(conversation, () => canAttach.value)

// The feed — from the journal, the rules of order and the places of refusals — in `timeline.ts`. While
// a turn runs, the feed's tail does not count as interrupted: the calls of its last step still run.
const timeline = computed(() =>
  detail.value ? buildTimeline(detail.value, { running: sending.value }) : [],
)

// The pictures of the whole chat, for paging in the viewer.
const lightboxImages = computed<LightboxImage[]>(() =>
  timeline.value.flatMap(item => (item.kind === 'user' ? item.images.map(image => ({ src: image.url, title: image.name })) : [])),
)

// The last model turn in flight: its calls without a result read «running», not «not recorded».
const runningKey = computed(() => {
  if (!sending.value) return null
  const last = timeline.value[timeline.value.length - 1]
  return last?.kind === 'assistant' ? last.key : null
})

// The in-flight turn's message shows at once and appears in the journal with the first reread: from
// then on the feed shows it, and the local copy hides.
const turnsBeforeSend = ref(0)
const pendingInJournal = computed(() => sending.value && userTurns() > turnsBeforeSend.value)

const chatModel = computed(() => session.value?.meta.model ?? null)
const chatPrompt = computed(() => session.value?.meta.system_prompt || null)
const chatPromptGone = computed(
  () => !!chatPrompt.value && promptsLoaded.value && !prompts.value.some(p => p.code === chatPrompt.value),
)

/** A prompt's title by its code; one deleted from the library — the code itself. */
function promptTitle(code: string): string {
  return prompts.value.find(p => p.code === code)?.title ?? code
}

const costLine = computed(() => {
  const cost = session.value ? detail.value?.cost : null
  if (!cost || cost.completions === 0) return null
  return {
    total: cost.total_cost === null ? '—' : `$${cost.total_cost.toFixed(4)}`,
    tokens: t('llm_providers.chats.cost.tokens', {
      input: cost.input_tokens,
      cached: cost.cached_input_tokens,
      output: cost.output_tokens,
    }),
  }
})

const title = computed(() =>
  session.value ? session.value.title || t('llm_providers.chats.list.untitled') : t('llm_providers.chats.page.chat'),
)
const description = computed(() => {
  const current = session.value
  if (!current) return undefined
  return [current.meta.model ?? t('llm_providers.chats.feed.no_model'), costLine.value?.total]
    .filter(Boolean)
    .join(' · ')
})

function idOf(raw: unknown): number | null {
  const id = Number(raw)
  return Number.isInteger(id) && id > 0 ? id : null
}

let requestSeq = 0

async function loadDetail(id: number, { quiet = false } = {}) {
  const seq = ++requestSeq
  if (!quiet) detailLoading.value = true
  try {
    const loaded = await getChatSession(id, { report: false })
    if (seq !== requestSeq || chatId.value !== id) return
    detail.value = loaded
    detailError.value = null
  } catch (e) {
    if (seq !== requestSeq || chatId.value !== id) return
    detailError.value = e
  } finally {
    if (seq === requestSeq) detailLoading.value = false
  }
}

/** Open a chat: another one — with a clean feed and composer, the same one — by a quiet reread. */
async function open(id: number | null) {
  const same = id !== null && id === chatId.value && session.value !== null
  chatId.value = id
  if (!same) {
    stopPolling()
    detail.value = null
    detailError.value = null
    pendingText.value = null
    pendingImages.value = []
    draft.value = ''
    panelOpen.value = false
    clearAttachments()
  }
  if (id === null) return
  await loadDetail(id, { quiet: same })
  if (same) return
  await nextTick()
  feed.value?.scrollToBottom()
  if (writable.value) composer.value?.focus()
}

// The library may have been edited while the page lay in the cache — it is reread on every show. If it
// did not arrive, the panel and the feed make do with codes; the client's toast told of the refusal.
async function loadPrompts() {
  promptsLoading.value = true
  try {
    ;[promptGroups.value, prompts.value] = await Promise.all([listPromptGroups(), listSystemPrompts()])
    promptsLoaded.value = true
  } catch {
    // the client showed a toast
  } finally {
    promptsLoading.value = false
  }
}

// The chat's key comes from the page's own hooks, not a watcher of `route.params`: a page hidden under
// KeepAlive would see other routes' params too. The first onActivated comes right after onMounted.
let mounting = true

onMounted(() => void open(idOf(route.params.id)))

onActivated(() => {
  getChatLimits().then((loaded) => { limits.value = loaded }).catch(() => {})
  void loadPrompts()
  if (mounting) {
    mounting = false
    return
  }
  void open(idOf(route.params.id))
})

onBeforeRouteUpdate((to, from) => {
  if (to.params.id !== from.params.id) void open(idOf(to.params.id))
})

function onSettingsUpdated(updated: ChatSession) {
  if (detail.value && detail.value.session.id === updated.id) {
    detail.value = { ...detail.value, session: updated }
  }
}

function userTurns(): number {
  return timeline.value.filter(item => item.kind === 'user').length
}

let pollTimer: ReturnType<typeof setInterval> | null = null

function stopPolling() {
  if (pollTimer !== null) clearInterval(pollTimer)
  pollTimer = null
}

// While a turn runs, the journal is reread: tool calls and their results appear in the feed as they run,
// not all at once at the end of the turn.
function startPolling(id: number) {
  stopPolling()
  pollTimer = setInterval(() => {
    if (chatId.value === id) void loadDetail(id, { quiet: true })
  }, TURN_POLL_MS)
}

onDeactivated(stopPolling)
onBeforeUnmount(stopPolling)

async function send(text: string) {
  const id = chatId.value
  if (id === null || !writable.value || sending.value) return
  const images = takeAttachments()
  pendingText.value = text
  pendingImages.value = images
  await nextTick()
  feed.value?.scrollToBottom()
  const turnsBefore = userTurns()
  turnsBeforeSend.value = turnsBefore
  startPolling(id)
  let failed = false
  try {
    const answer = await sendChatTurn(id, text, images.map(image => image.file))
    if (answer.stopped === TURN_STOPPED_LIMIT) {
      pushToast(t('llm_providers.chats.tools.stopped_limit', { n: answer.iterations }), 'warn')
    }
  } catch (e) {
    failed = true
    pushToast(errorText(e), 'error')
  } finally {
    // The person may have opened another chat while the turn ran: the feed, the composer and the
    // polling are that chat's then, and of this turn only its pictures are left to let go. The check
    // repeats after the reread: it is awaited, and the person may leave during it too.
    const here = () => chatId.value === id
    if (here()) {
      stopPolling()
      // A successful turn and a provider's refusal both lie in the journal — the feed is reread in
      // both cases.
      await loadDetail(id, { quiet: true })
    }
    if (!here()) {
      revokeAttachments(images)
    } else {
      // A refusal before the journal (an extra picture, a chat without a model, an unrepeatable
      // history) did not keep the message: the text and the pictures go back to the composer,
      // otherwise what was typed would be lost.
      if (failed && userTurns() === turnsBefore) {
        draft.value = text
        restoreAttachments(images)
      } else {
        revokeAttachments(images)
      }
      pendingText.value = null
      pendingImages.value = []
      await nextTick()
      feed.value?.scrollToBottom()
      composer.value?.focus()
    }
  }
}

// ── Attachments ──────────────────────────────────────────────────────────
// The rules are in `useImageAttachments`; here only what the screen does after an action.

function removeAttachment(id: number) {
  remove(id)
  composer.value?.focus()
}

// Only a drop of files is cancelled: text dragged into the composer is the field's to insert.
function onDrop(event: DragEvent) {
  if (!dropFiles(event)) return
  event.preventDefault()
  composer.value?.focus()
}

function pickFiles() {
  fileInput.value?.click()
}

function onPicked(event: Event) {
  const input = event.target as HTMLInputElement
  addFiles(input.files ?? [])
  input.value = ''
  composer.value?.focus()
}

async function confirmDelete() {
  const target = chatId.value
  if (target === null) return
  deleteBusy.value = true
  try {
    await deleteChatSession(target)
    deleteOpen.value = false
    void router.replace({ name: 'llm-chats' })
  } finally {
    deleteBusy.value = false
  }
}
</script>

<template>
  <PageLayout>
    <div class="chats">
      <PageHeader
        :title="title"
        :description="description"
        :loading="detailLoading && !session"
        :back-to="{ name: 'llm-chats' }"
      >
        <template #actions>
          <VBtn
            v-if="writable && !beside"
            variant="text"
            :prepend-icon="IconAdjustments"
            :active="panelOpen"
            data-action="settings"
            @click="panelOpen = !panelOpen"
          >
            {{ t('llm_providers.chats.action.settings') }}
          </VBtn>
          <VBtn
            variant="text"
            :prepend-icon="IconTrash"
            :disabled="!session"
            data-action="delete"
            @click="deleteOpen = true"
          >
            {{ t('llm_providers.chats.action.delete') }}
          </VBtn>
        </template>
      </PageHeader>

      <VCard v-if="detailError && !session" variant="outlined" rounded="lg">
        <SectionError :error="detailError" />
      </VCard>

      <div v-else class="chats__body" :class="{ 'chats__body--stacked': !beside }">
        <div v-if="session && writable && (beside || panelOpen)" class="chats__side">
          <ChatSettingsPanel
            :session="session"
            :prompts="prompts"
            :groups="promptGroups"
            :prompts-loaded="promptsLoaded"
            :prompts-loading="promptsLoading"
            :disabled="sending"
            @updated="onSettingsUpdated"
          />
          <ChatMcpPanel :session="session" @updated="onSettingsUpdated" />
        </div>

        <VCard
          ref="conversation"
          variant="outlined"
          rounded="lg"
          class="chats__conversation"
          @paste="onPaste"
          @drop="onDrop"
        >
          <div v-if="dropZone.over.value" class="chats__drop">
            <VIcon :icon="IconPhotoUp" size="32" />
            {{ t('llm_providers.chats.attach.drop') }}
          </div>

          <ChatFeed
            ref="feed"
            :loading="detailLoading && !session"
            :empty="timeline.length === 0 && !sending"
            :empty-text="t('llm_providers.chats.feed.empty')"
          >
            <template #toolbar>
              <VChip size="small" variant="tonal" color="primary" :prepend-icon="IconRobot" class="chats__model">
                {{ chatModel ?? t('llm_providers.chats.feed.no_model') }}
              </VChip>
              <VChip
                v-if="chatPrompt"
                size="small"
                variant="tonal"
                :color="chatPromptGone ? 'warning' : undefined"
                :prepend-icon="IconScript"
                :title="chatPromptGone ? t('llm_providers.chats.feed.prompt_gone', { code: chatPrompt }) : chatPrompt"
                class="chats__prompt"
                data-chip="system-prompt"
              >
                <span class="chats__prompt-text">{{ promptTitle(chatPrompt) }}</span>
              </VChip>
              <VSpacer />
              <span v-if="costLine" class="chats__cost" :title="costLine.tokens">
                {{ costLine.total }}
              </span>
            </template>

            <template v-for="item in timeline" :key="item.key">
              <ChatMessage
                v-if="item.kind === 'user'"
                side="right"
                tone="accent"
                :author="t('llm_providers.chats.feed.you')"
                :author-icon="IconUser"
                :time="fmtTime(item.at)"
                :time-title="fmtDateTime(item.at)"
              >
                <div v-if="item.text">{{ item.text }}</div>
                <div v-if="item.images.length" class="chats__images">
                  <button
                    v-for="image in item.images"
                    :key="image.key"
                    type="button"
                    class="chats__image"
                    :title="image.name"
                    @click="lightbox = image.url"
                  >
                    <img :src="image.url" :alt="image.name || t('llm_providers.chats.feed.image')" loading="lazy">
                  </button>
                </div>
              </ChatMessage>
              <ChatMessage
                v-else-if="item.kind === 'assistant'"
                side="left"
                tone="muted"
                :author="item.model || chatModel || ''"
                :author-icon="IconRobot"
                :time="fmtTime(item.at)"
                :time-title="fmtDateTime(item.at)"
              >
                <Spoiler v-if="item.reasoning" :title="t('llm_providers.chats.feed.reasoning')" class="chats__reasoning">
                  <div class="chats__reasoning-text">{{ item.reasoning }}</div>
                </Spoiler>
                <div v-if="item.text" class="chats__markdown">
                  <MarkdownRenderer :text="item.text" compact />
                </div>
                <div v-if="item.calls.length" class="chats__calls">
                  <div
                    v-for="call in item.calls"
                    :key="call.key"
                    class="chats__call"
                    :class="{ 'chats__call--error': call.result?.is_error }"
                    :data-call="call.name"
                  >
                    <div class="chats__call-head">
                      <VIcon :icon="IconTool" size="14" />
                      <span class="chats__call-name">{{ call.name }}</span>
                      <span v-if="call.result?.duration_ms != null" class="chats__call-ms">
                        {{ t('llm_providers.chats.tools.duration', { ms: call.result.duration_ms }) }}
                      </span>
                      <VSpacer />
                      <VChip v-if="call.result?.is_error" size="x-small" color="error" variant="tonal">
                        {{ t('llm_providers.chats.tools.error') }}
                      </VChip>
                      <span v-else-if="!call.result && runningKey === item.key" class="chats__call-state">
                        <VProgressCircular indeterminate size="12" width="2" />
                        {{ t('llm_providers.chats.tools.running') }}
                      </span>
                      <span v-else-if="!call.result" class="chats__call-state">
                        {{ t('llm_providers.chats.tools.no_result') }}
                      </span>
                    </div>
                    <Spoiler :title="t('llm_providers.chats.tools.arguments')" class="chats__call-part">
                      <pre class="chats__call-pre">{{ prettyText(call.input) }}</pre>
                    </Spoiler>
                    <Spoiler v-if="call.result" :title="t('llm_providers.chats.tools.result')" class="chats__call-part">
                      <pre class="chats__call-pre">{{ prettyText(call.result.content) }}</pre>
                    </Spoiler>
                  </div>
                </div>
              </ChatMessage>
              <ChatEvent v-else-if="item.kind === 'interrupted'" :time="fmtTime(item.at)" class="chats__interrupted">
                {{ t('llm_providers.chats.tools.interrupted') }}
              </ChatEvent>
              <ChatEvent
                v-else-if="item.kind === 'prompt'"
                :time="fmtTime(item.at)"
                class="chats__prompt-change"
                :data-prompt="item.code"
              >
                {{ item.code
                  ? t('llm_providers.chats.feed.prompt_set', { title: promptTitle(item.code) })
                  : t('llm_providers.chats.feed.prompt_cleared') }}
              </ChatEvent>
              <ChatEvent v-else :time="fmtTime(item.at)" class="chats__failed">
                {{ t('llm_providers.chats.feed.failed', { error: item.error }) }}
              </ChatEvent>
            </template>

            <template v-if="pendingText !== null">
              <ChatMessage
                v-if="!pendingInJournal"
                side="right"
                tone="accent"
                :author="t('llm_providers.chats.feed.you')"
                :author-icon="IconUser"
              >
                <div v-if="pendingText">{{ pendingText }}</div>
                <div v-if="pendingImages.length" class="chats__images">
                  <span v-for="image in pendingImages" :key="image.id" class="chats__image">
                    <img :src="image.url" :alt="image.file.name">
                  </span>
                </div>
              </ChatMessage>
              <ChatMessage side="left" tone="muted" :author="chatModel ?? ''" :author-icon="IconRobot">
                <span class="chats__thinking">
                  <VProgressCircular indeterminate size="14" width="2" />
                  {{ t('llm_providers.chats.feed.thinking') }}
                </span>
              </ChatMessage>
            </template>

            <template v-if="writable" #composer>
              <ChatComposer
                ref="composer"
                v-model="draft"
                :disabled="sending"
                :has-attachments="attachments.length > 0"
                @send="send"
              >
                <template v-if="attachments.length" #top>
                  <div class="chats__attachments">
                    <div v-for="item in attachments" :key="item.id" class="chats__attachment">
                      <img :src="item.url" :alt="item.file.name" :title="item.file.name">
                      <VBtn
                        :icon="IconX"
                        size="x-small"
                        variant="flat"
                        class="chats__attachment-remove"
                        :aria-label="t('llm_providers.chats.attach.remove')"
                        @click="removeAttachment(item.id)"
                      />
                    </div>
                  </div>
                </template>
                <template #leading>
                  <VBtn
                    :icon="IconPaperclip"
                    variant="text"
                    class="chats__attach"
                    :disabled="!canAttach || attachments.length >= limits.image_max_per_message"
                    :aria-label="t('llm_providers.chats.attach.button')"
                    :title="t('llm_providers.chats.attach.button')"
                    @click="pickFiles"
                  />
                  <input
                    ref="fileInput"
                    type="file"
                    accept="image/*"
                    multiple
                    hidden
                    @change="onPicked"
                  >
                </template>
              </ChatComposer>
            </template>
            <template v-else-if="session" #composer>
              <div class="chats__readonly" data-readonly>{{ t('llm_providers.chats.feed.readonly') }}</div>
            </template>
          </ChatFeed>
        </VCard>
      </div>
    </div>

    <ImageLightbox v-model="lightbox" :images="lightboxImages" />

    <ConfirmDialog
      v-model="deleteOpen"
      :title="t('llm_providers.chats.delete.title')"
      :text="t('llm_providers.chats.delete.text', { title })"
      :confirm-label="t('llm_providers.chats.action.delete_confirm')"
      :loading="deleteBusy"
      @confirm="confirmDelete"
    />
  </PageLayout>
</template>

<style scoped>
.chats {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.chats__body {
  flex: 1 1 auto;
  min-height: 0;
  display: flex;
  gap: 16px;
}

/* The panels stand in the markup before the feed, to lie above it on a narrow window; on a wide one
   they go to the right by order, not by markup. */
.chats__side {
  order: 2;
  flex: 0 0 320px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-height: 100%;
  overflow-y: auto;
}

/* The cards keep their height and the column scrolls: a card squeezed by flex would cut off its lower
   fields. */
.chats__side > * {
  flex: 0 0 auto;
}

.chats__body--stacked {
  flex-direction: column;
}

/* Above the feed the panels stand in a row and take no more than half the screen: the conversation is
   below. */
.chats__body--stacked .chats__side {
  order: 0;
  flex: 0 0 auto;
  flex-flow: row wrap;
  align-items: flex-start;
  max-height: 45vh;
}

.chats__body--stacked .chats__side > * {
  flex: 1 1 280px;
}

.chats__readonly {
  padding: 12px 4px;
  font-size: 13px;
  color: var(--text-muted);
  text-align: center;
}

.chats__conversation {
  position: relative;
  flex: 1 1 0;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* The drop zone over the whole conversation. It does not catch the pointer: otherwise dragleave would
   come as it appears under the cursor, and the highlight would flicker. */
.chats__drop {
  position: absolute;
  inset: 8px;
  z-index: 5;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  border: 2px dashed rgb(var(--v-theme-primary));
  border-radius: 12px;
  /* An almost opaque backing: the feed's pictures are busy under it, and a label on a transparent one
     got lost. */
  background: rgba(var(--v-theme-surface), 0.9);
  color: rgb(var(--v-theme-primary));
  font-size: 14px;
  pointer-events: none;
}

.chats__images {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
  white-space: normal;
}

.chats__images:first-child {
  margin-top: 0;
}

.chats__image {
  display: block;
  padding: 0;
  border: 0;
  border-radius: 8px;
  overflow: hidden;
  background: rgba(var(--v-theme-on-surface), 0.06);
  cursor: zoom-in;
}

.chats__image img {
  display: block;
  max-width: 220px;
  max-height: 180px;
  object-fit: contain;
}

span.chats__image {
  cursor: default;
  opacity: 0.7;
}

.chats__attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.chats__attachment {
  position: relative;
  width: 72px;
  height: 72px;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid var(--border-soft);
}

.chats__attachment img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.chats__attachment-remove {
  position: absolute;
  top: 3px;
  right: 3px;
  width: 20px;
  height: 20px;
  --v-btn-height: 20px;
}

/* The paperclip is a square of a one-line field's height, like the send button on the right. */
.chats__attach {
  flex-shrink: 0;
  width: 48px;
  height: 48px;
  border-radius: 8px;
}

.chats__model {
  flex-shrink: 0;
}

/* A prompt's title may be long: the chip shrinks with an ellipsis, the model next to it stays whole. */
.chats__prompt {
  min-width: 0;
  max-width: 40%;
}

/* The chip's content is a flex, and an ellipsis works only on a block: the text is in its own `span`. */
.chats__prompt :deep(.v-chip__content) {
  min-width: 0;
}

.chats__prompt-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chats__prompt-change {
  color: var(--text-muted);
}

.chats__cost {
  font-size: 12px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

/* The bubble's body keeps `pre-wrap` for plain text; markup would get extra line breaks between tags
   from it. */
.chats__markdown {
  white-space: normal;
}

.chats__reasoning {
  margin-bottom: 6px;
  white-space: normal;
}

.chats__reasoning-text {
  font-size: 12px;
  color: var(--text-muted);
  white-space: pre-wrap;
}

.chats__thinking {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--text-muted);
}

.chats__failed {
  color: rgb(var(--v-theme-error));
}

.chats__interrupted {
  color: rgb(var(--v-theme-warning));
}

.chats__calls {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 6px;
  white-space: normal;
}

.chats__call {
  padding: 6px 8px;
  border: 1px solid var(--border-soft);
  border-radius: var(--radius);
  background: var(--surface);
}

.chats__call--error {
  border-color: color-mix(in srgb, rgb(var(--v-theme-error)) 45%, var(--border-soft));
}

.chats__call-head {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 12px;
}

.chats__call-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-mono, monospace);
}

.chats__call-ms,
.chats__call-state {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  color: var(--text-faint);
}

.chats__call-part {
  margin-top: 4px;
}

.chats__call-pre {
  margin: 0;
  max-height: 320px;
  overflow: auto;
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
