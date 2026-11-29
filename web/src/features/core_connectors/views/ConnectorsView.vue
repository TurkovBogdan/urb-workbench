<script setup lang="ts">
// The module's only screen: a card for every integration — the service's state, its balance, the
// check — and the connection's setup in a modal on a click on the card. A service not connected
// takes a card too: «not connected» must be seen where everything else is, not on a page of its
// own.
//
// The cards are always laid out by the groups of the reference: a group answers «what kind of
// service is this», and its order is set by the backend. An unknown or empty group is folded into
// «Other» — a foreign module with its own group need not be known to this screen.
//
// A service may have several connections; the card shows the first one — the modules go through
// it unless their settings pick another — and the names of all in the footer. Editing lives in
// the modal.
//
// The page comes in two steps. The cards are drawn at once from the plain list — services, groups,
// records — and then every card asks its own state: the balance, which is a call to the external
// service, and the status the poll gives. A slow service holds only its own card.
//
// Under the global KeepAlive: the second step runs on the first showing, by «Refresh» and for a card
// changed in the dialog, while a return to the page re-reads only the records.
import { computed, onActivated, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { IconPlugConnected, IconRefresh, IconSettings } from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import PageHeader from '@/layout/components/PageHeader.vue'
import SectionError from '@/components/SectionError.vue'
import MarkdownRenderer from '@/components/markdown/renderer/MarkdownRenderer.vue'
import { errorText } from '@/api/errorText'
import { pushToast } from '@/composables/useToasts'
import { ICON_FALLBACK, iconByName } from '@/shared/icons'
import type { TablerIcon } from '@/shared/nav'
import ConnectorBalance from '../components/ConnectorBalance.vue'
import AccessStatusChip from '../components/AccessStatusChip.vue'
import AccessFormDialog from '../components/AccessFormDialog.vue'
import {
  useConnectionLabels,
  useDiagnosisLabels,
  useGroupLabels,
  usePassportLabels,
  useStatusLabels,
} from '../labels'
import {
  checkAccess,
  fetchAccessState,
  fetchAccesses,
  fetchConnectorGroups,
  fetchConnectors,
  type AccessRow,
  type AccessView,
  type ConnectorBalance as Balance,
  type ConnectorGroup,
  type ConnectorPassport,
} from '../api'

const { t } = useI18n()
const { groupLabel } = useGroupLabels()
const { connectionLabel } = useConnectionLabels()
const { connectorDescription } = usePassportLabels()
const { statusHint } = useStatusLabels()
const { diagnosisText } = useDiagnosisLabels()

const passports = ref<ConnectorPassport[]>([])
const accesses = ref<AccessView[]>([])
const groups = ref<ConnectorGroup[]>([])
const checking = ref<number | null>(null)
const loading = ref(true)
const refreshing = ref(false)
const error = ref<unknown>(null)

interface Card {
  passport: ConnectorPassport
  // All the service's connections in the order of creation.
  accesses: AccessView[]
  // The first connection; the card draws its status and balance.
  access: AccessView | null
}

interface Shelf {
  code: string
  title: string
  description: string
  icon: TablerIcon
  cards: Card[]
}

const editingService = ref<string | null>(null)
const formOpen = ref(false)

// Loads may overlap — «Refresh», a return to the page, a save in the dialog — and they finish in any
// order. Only the latest one started writes the page, its card states included: an older answer read
// the rows before the newer change and would bring back the card as it was.
let lastLoad = 0

interface LoadOptions {
  // The first showing and «Refresh» forget the balances read before and ask every card anew.
  fresh: boolean
  // The second step — the state of every card that has none; a return to the page goes without it.
  poll: boolean
}

async function load({ fresh, poll }: LoadOptions) {
  const current = ++lastLoad
  refreshing.value = true
  error.value = null
  try {
    const [connectors, rows, reference] = await Promise.all([
      fetchConnectors({ report: false }),
      fetchAccesses({ report: false }),
      fetchConnectorGroups({ report: false }),
    ])
    if (current !== lastLoad) return
    passports.value = connectors
    accesses.value = fresh ? rows : withKnownBalances(rows)
    groups.value = reference
    loading.value = false
    if (poll) await pollStates(current)
  } catch (e) {
    if (current === lastLoad) error.value = e
  } finally {
    if (current === lastLoad) {
      loading.value = false
      refreshing.value = false
    }
  }
}

// A card waits for its state while its shown connection is ready, can report a balance and has not
// got one yet: only the poll turns that into a balance, a diagnosis or «Error».
function awaitsState(access: AccessView | null): access is AccessView {
  return access !== null && access.has_balance && access.status.status === 'ok' && access.balance === null
}

async function pollStates(current: number) {
  const waiting = cards.value.map(card => card.access).filter(awaitsState)
  await Promise.all(waiting.map(access => pollState(access, current)))
}

async function pollState(access: AccessView, current: number) {
  let state: AccessView
  try {
    state = await fetchAccessState(access.id, { report: false })
  } catch (e) {
    state = withFailedRequest(access, errorText(e))
  }
  if (current !== lastLoad) return
  accesses.value = accesses.value.map(row => (row.id === state.id ? state : row))
}

// The request failed, not the service — a service's failure comes as a diagnosis. The card says so in
// its own place rather than waiting on, and the neighbours are not touched.
function withFailedRequest(access: AccessView, text: string): AccessView {
  const balance: Balance = {
    service: access.connector,
    name: access.connector_name,
    metrics: [],
    error: text,
    error_code: '',
    error_params: {},
    unlimited: false,
  }
  return { ...access, status: { status: 'error', detail: text }, balance }
}

// Re-reading without polling keeps the balance read before — and the error status it gave — for a
// record that has not changed since; a changed or not-ready record shows its fresh state.
function withKnownBalances(rows: AccessView[]): AccessView[] {
  const before = new Map(accesses.value.map(row => [row.id, row]))
  return rows.map(row => {
    const known = before.get(row.id)
    if (!known || known.updated_at !== row.updated_at || row.status.status !== 'ok') return row
    return { ...row, balance: known.balance, status: known.status }
  })
}

const refresh = () => load({ fresh: true, poll: true })

// A write in the dialog shows at once: the record the server confirmed goes into the list, then the
// list is re-read and only the cards left without a state ask it again — a write to one service does
// not poll the others. The re-read also drops every load started before the write, so none of them
// brings the old record back.
const afterWrite = () => load({ fresh: false, poll: true })

function applyRemoved(id: number) {
  accesses.value = accesses.value.filter(row => row.id !== id)
  void afterWrite()
}

// An edited record drops its balance — its key may have changed — and its card shows the loading until
// the new state comes. A new record goes last: the list is in the order of creation.
function applySaved(row: AccessRow) {
  const known = accesses.value.find(existing => existing.id === row.id)
  if (known) {
    accesses.value = accesses.value.map(existing =>
      existing === known ? { ...known, ...row, balance: null } : existing,
    )
  } else {
    const passport = passports.value.find(candidate => candidate.service === row.connector)
    accesses.value = [...accesses.value, { ...row, has_balance: passport?.has_balance ?? false, balance: null }]
  }
  void afterWrite()
}

onMounted(refresh)
// A return while a load is still running leaves it alone: a re-read on top of the second step would
// end the spinner early and drop the states it is bringing.
onActivated(() => {
  if (!loading.value && !refreshing.value) void load({ fresh: false, poll: false })
})

const cards = computed<Card[]>(() =>
  passports.value.map(passport => {
    const own = accesses.value.filter(row => row.connector === passport.service)
    return { passport, accesses: own, access: own[0] ?? null }
  }),
)

// The dialog follows the page's list, not the card it was opened from: it stays open after a removal
// and must not offer the connection that is gone.
const editing = computed(() => cards.value.find(card => card.passport.service === editingService.value) ?? null)

const UNGROUPED = ''

// The shelves are built from the reference, not from the cards: the backend sets the order of the
// groups, and an empty group must not leave a heading without content on the page.
const shelves = computed<Shelf[]>(() => {
  const known = new Set(groups.value.map(group => group.code))
  const byGroup = new Map<string, Card[]>()
  for (const card of cards.value) {
    const code = known.has(card.passport.group) ? card.passport.group : UNGROUPED
    byGroup.set(code, [...(byGroup.get(code) ?? []), card])
  }
  const shelves: Shelf[] = groups.value
    .filter(group => byGroup.has(group.code))
    .map(group => ({
      code: group.code,
      title: groupLabel(group, 'name'),
      description: groupLabel(group, 'description'),
      icon: iconByName(group.icon),
      cards: byGroup.get(group.code) as Card[],
    }))
  const ungrouped = byGroup.get(UNGROUPED)
  if (ungrouped) {
    shelves.push({
      code: UNGROUPED,
      title: t('core_connectors.group.other.name'),
      description: t('core_connectors.group.other.description'),
      icon: ICON_FALLBACK,
      cards: ungrouped,
    })
  }
  return shelves
})

// The stub in place of the balance explains WHY there is none: the service is not connected, is
// switched off, cannot report a balance, or its balance is unknown — different reasons that must not
// be confused. An unknown balance (xAI without its management key) comes as a diagnosis while the
// record stays «ok»: the access works, so it is a quiet note here, not the red error line.
function balancePlaceholder(card: Card): string {
  if (!card.access) return t('core_connectors.balance.unconfigured')
  if (!card.passport.has_balance) return t('core_connectors.balance.unsupported')
  if (card.access.status.status !== 'ok') return statusHint(card.access.status)
  if (card.access.balance?.error) return diagnosisText(card.access.balance)
  return t('core_connectors.balance.unsupported')
}

// Only a poll that failed is an error of the card — the backend marks it by the record's status.
function balanceError(card: Card): string | null {
  const balance = card.access?.balance
  return balance?.error && card.access?.status.status === 'error' ? diagnosisText(balance) : null
}

function edit(card: Card) {
  editingService.value = card.passport.service
  formOpen.value = true
}

// A link in a card's description (the scraper's repository) sits inside the card's body, which
// opens the settings: its click and its keys stop at the description, so following the link does
// not open the dialog as well.
function keepToLink(event: Event) {
  if ((event.target as Element).closest('a')) event.stopPropagation()
}

// The settings are named by the state: no connection yet — it is created, there is one — it is
// edited. One label for both entries into the modal (the gear in the corner and the card's body),
// so a screen reader reads them the same.
function settingsLabel(card: Card): string {
  const name = card.passport.name
  return card.access === null
    ? t('core_connectors.action.connect_service', { name })
    : t('core_connectors.action.configure_service', { name })
}

function checkLabel(card: Card): string {
  return t('core_connectors.action.check_service', { name: card.passport.name })
}

function connectionsLabel(card: Card): string {
  const count = t('core_connectors.connection.count', { n: card.accesses.length })
  const names = card.accesses.map(access => connectionLabel(access, card.accesses))
  return `${count} — ${names.join(', ')}`
}

// The outcome of a check is news for a few seconds, not a state of the card: keeping a permanent
// strip for it would put emptiness into every card for the sake of a line that appears on a press
// and is of no interest a minute later.
async function runCheck(card: Card) {
  const access = card.access
  if (access === null) return
  checking.value = access.id
  try {
    const check = await checkAccess(access.id, { report: false })
    const outcome = check.ok
      ? t('core_connectors.check.ok', { ms: check.latency_ms ?? 0 })
      : diagnosisText(check) || t('core_connectors.check.failed')
    pushToast(`${card.passport.name}: ${outcome}`, check.ok ? 'success' : 'error')
  } catch (e) {
    pushToast(`${card.passport.name}: ${errorText(e)}`, 'error')
  } finally {
    checking.value = null
  }
}
</script>

<template>
  <PageLayout>
    <PageHeader
      :title="t('core_connectors.page.title')"
      :description="t('core_connectors.page.description')"
    >
      <template #actions>
        <VBtn variant="text" :disabled="refreshing" @click="refresh">
          <template #prepend><IconRefresh :size="16" :class="{ 'icon-spin': refreshing }" /></template>
          {{ t('core_connectors.action.refresh') }}
        </VBtn>
      </template>
    </PageHeader>

    <div v-if="loading" class="conn-grid">
      <VCard v-for="c in 3" :key="c" variant="flat" class="conn-card skel-card">
        <VSkeletonLoader type="heading, text, text, text" />
      </VCard>
    </div>

    <SectionError v-else-if="error" :error="error" />
    <VAlert v-else-if="cards.length === 0" type="info" variant="tonal">
      {{ t('core_connectors.empty') }}
    </VAlert>

    <template v-else>
      <section v-for="shelf in shelves" :key="shelf.code" class="conn-shelf">
        <header class="shelf-heading">
          <span class="shelf-heading__icon">
            <component :is="shelf.icon" :size="16" :stroke-width="1.7" />
          </span>
          <div class="shelf-heading__text">
            <h2 class="shelf-heading__title">{{ shelf.title }}</h2>
            <p class="shelf-heading__description">{{ shelf.description }}</p>
          </div>
        </header>
        <VDivider class="mb-3" />

        <div class="conn-grid">
          <VCard
            v-for="card in shelf.cards"
            :key="card.passport.service"
            variant="flat"
            class="conn-card"
            :class="{ 'conn-card--off': card.access?.status.status !== 'ok' }"
          >
            <!-- The settings button is the card's body, not the whole card: a button inside a button
                 breaks the keyboard and the screen reader, so the actions live next to it in the
                 footer. -->
            <div
              class="conn-card__body"
              role="button"
              tabindex="0"
              :aria-label="settingsLabel(card)"
              @click="edit(card)"
              @keydown.enter="edit(card)"
              @keydown.space.prevent="edit(card)"
            >
              <header class="conn-card__header">
                <h3 class="conn-card__title">{{ card.passport.name }}</h3>
                <AccessStatusChip
                  :status="card.access?.status ?? null"
                  :loading="refreshing && awaitsState(card.access)"
                />
              </header>

              <!-- Markdown, like the dialog's description: it may end with a link (the scraper's
                   repository). -->
              <div class="conn-card__desc" @click="keepToLink" @keydown="keepToLink">
                <MarkdownRenderer :text="connectorDescription(card.passport)" compact />
              </div>

              <div class="conn-card__balance">
                <ConnectorBalance
                  :metrics="card.access?.balance?.metrics ?? []"
                  :error="balanceError(card)"
                  :unlimited="card.access?.balance?.unlimited ?? false"
                  :placeholder="balancePlaceholder(card)"
                  :loading="refreshing && awaitsState(card.access)"
                />
              </div>
            </div>

            <!-- The header holds only what is read at first glance: the name and the status. The
                 connections and the actions are in the footer. The check exists only for a
                 connection that is set up: there is nothing to check before it exists; the gear is
                 always there and makes visible the entry into the settings that otherwise lives
                 only in a click on the card's body. -->
            <footer class="conn-card__footer">
              <span
                v-if="card.accesses.length > 1"
                class="conn-card__connections"
                :title="connectionsLabel(card)"
                :aria-label="connectionsLabel(card)"
              >
                <IconPlugConnected :size="13" :stroke-width="1.8" class="conn-card__connections-icon" />
                <span v-for="access in card.accesses" :key="access.id" class="conn-card__connection">
                  {{ connectionLabel(access, card.accesses) }}
                </span>
              </span>

              <div class="conn-card__actions">
                <VBtn
                  v-if="card.access"
                  icon
                  variant="text"
                  size="small"
                  density="comfortable"
                  :ripple="false"
                  class="conn-card__action"
                  :loading="checking !== null && checking === card.access.id"
                  :aria-label="checkLabel(card)"
                  :title="checkLabel(card)"
                  @click="runCheck(card)"
                >
                  <IconRefresh :size="17" />
                  <!-- A loader of its own: VBtn's stock one is a fixed 23px and sticks out of the
                       icon it replaces. -->
                  <template #loader>
                    <VProgressCircular indeterminate :size="17" :width="1.5" />
                  </template>
                </VBtn>

                <VBtn
                  icon
                  variant="text"
                  size="small"
                  density="comfortable"
                  :ripple="false"
                  class="conn-card__action"
                  :aria-label="settingsLabel(card)"
                  :title="settingsLabel(card)"
                  @click="edit(card)"
                >
                  <IconSettings :size="17" />
                </VBtn>
              </div>
            </footer>
          </VCard>
        </div>
      </section>
    </template>

    <AccessFormDialog
      v-if="editing"
      v-model="formOpen"
      :passport="editing.passport"
      :accesses="editing.accesses"
      @saved="applySaved"
      @removed="applyRemoved"
    />
  </PageLayout>
</template>

<style scoped>
/* The shelves follow one another in the page's single flow: a top margin separates them, not a
   frame — a frame would argue with the frames of the cards themselves. */
.conn-shelf + .conn-shelf { margin-top: 28px; }

/* A shelf's heading: the group's icon, and next to it the name with its explanation on the line
   below. Both lines start from one edge, so the explanation reads as part of the heading rather than
   as text under the icon. */
.shelf-heading {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  margin-bottom: 8px;
}

.shelf-heading__text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.shelf-heading__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: 8px;
  flex: none;
  color: var(--accent);
  background: var(--accent-soft);
}

.shelf-heading__title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.4;
  color: var(--text);
  white-space: nowrap;
}

.shelf-heading__description {
  margin: 0;
  font-size: 12px;
  line-height: 1.4;
  color: var(--text-muted);
}

/* One height for all the cards, not per row: without `1fr` a row with two balance metrics is taller
   than a row with one, and the grid goes in steps. Inside a card the balance plate takes the
   difference, so a card with one metric gets an empty reserve under it.
   `min(…, 100%)`: a column never asks for more than the grid has — on a phone narrower than the
   card's minimum the card shrinks instead of running past the screen's edge. The grid is a size
   container for the one-column rule of the description below. */
.conn-grid {
  container-type: inline-size;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(340px, 100%), 1fr));
  grid-auto-rows: 1fr;
  gap: 12px;
}

.skel-card { min-height: 180px; padding: var(--card-pad); }
.skel-card :deep(.v-skeleton-loader) { width: 100%; padding: 0; }

/* The padding is kept not by the card but by each of its parts: the lower one is painted with its
   own background and must reach the edges. The plate's height is a reserve, not a ceiling: a fixed
   height let OpenRouter's second metric slide under the footer. The divider still stands at one
   level, because everything above it — one line of the name, a set number of description lines —
   is of one height in every card. */
.conn-card {
  --card-pad: 18px;
  --balance-height: 104px;

  display: flex;
  flex-direction: column;
  padding: 0;
}

/* The footer is separated by the same line as the balance: the connections on the left, the
   actions on the right. Its height does not depend on whether there is a line of connections —
   otherwise the footers in a row would go out of step. */
.conn-card__footer {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 0 8px 0 var(--card-pad);
  border-top: 1px solid var(--border);
}

.conn-card__connections {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 12px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.conn-card__connections-icon { flex: none; color: var(--text-faint); }

.conn-card__connection + .conn-card__connection::before {
  content: '·';
  margin-right: 6px;
  color: var(--text-faint);
}

/* The actions are toned down: the card is about the state and the balance, not about the buttons,
   so both the backing and the hover speak in an undertone. */
.conn-card__actions {
  display: flex;
  align-items: center;
  gap: 2px;
  margin-left: auto;
}

.conn-card__action {
  --v-hover-opacity: 0.03;

  color: var(--text-faint);
  transition: color 140ms ease;
}

.conn-card__action:hover { color: var(--text-muted); }

.conn-card__action :deep(.v-progress-circular) { opacity: 0.7; }

.conn-card--off { opacity: 0.7; }

/* The clickable part is stretched over all the free height, so the action strip is pressed to the
   bottom and the cards in a row stay of one height. */
.conn-card__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 14px;
  padding: var(--card-pad) var(--card-pad) 0;
  cursor: pointer;
}

.conn-card__body:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 4px;
}

.conn-card__header {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* The name is exactly one line: a long one would otherwise wrap and grow the header. */
.conn-card__title {
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
  margin: 0;
  line-height: 1.3;
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* The description is exactly as many lines as set, not «up to»: a short one reserves the height, a
   long one is cut with an ellipsis. The height is fixed (`height`, not `min-height`) and computed
   from one number of lines, so the cut and the reserve do not drift apart. */
.conn-card__desc {
  --desc-lines: 2;
  font-size: 12px;
  line-height: 1.5;
  margin: -6px 0 0;
  height: calc(1.5em * var(--desc-lines));
  overflow: hidden;
}

/* The cut sits on the paragraph the markdown renders: a line clamp counts the lines of its own
   inline text, not of a nested block. Size and colour go on the paragraph too — the bare `p` rule
   of main.scss beats what it would inherit. */
.conn-card__desc :deep(.md-body p) {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-muted);
  display: -webkit-box;
  -webkit-line-clamp: var(--desc-lines);
  line-clamp: var(--desc-lines);
  -webkit-box-orient: vertical;
  overflow: hidden;
}

/* One card per row — the grid is narrower than two 340px columns and their gap: there is no
   neighbour to line the balance up with, so the description takes the lines it needs and its link
   is never cut. */
@container (max-width: 691px) {
  .conn-card__desc {
    height: auto;
  }

  .conn-card__desc :deep(.md-body p) {
    display: block;
  }
}

/* The balance is separated by a line across the card's whole width: the block leaves the body's
   padding by a negative margin and takes it back as its own padding, so the line runs edge to
   edge while the text stays in place. */
.conn-card__balance {
  flex: 1 0 auto;
  min-height: var(--balance-height);
  margin: 0 calc(-1 * var(--card-pad));
  padding: 14px var(--card-pad) 0;
  border-top: 1px solid var(--border);
}
</style>
