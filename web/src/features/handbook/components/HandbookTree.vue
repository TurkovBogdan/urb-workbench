<script setup lang="ts">
// The file navigation of the handbook materials: one level of the canvas tree, rendering its
// children with itself. The roots are the handbooks mounted into the workspace; below them their
// pages, at most four levels in all. A click opens a row; a double click on a row with children
// folds or unfolds it — and only that, it does not open it (see `onRowClick`). The chevron folds
// too. Which rows are folded is the editor's (`collapsed`), so it outlives a re-read of the tree.
//
// Every row has its menu: add a page under it (not on the fourth level), move a page up or down
// among its siblings, move it under another parent, delete it. A handbook row has only "add": the
// handbook itself is edited, unmounted and deleted among the available handbooks.
//
// DRAGGING. A page is dragged by its whole row — a handle would cost every page row its width in
// a narrow navigation; a short movement stays a click (`fallbackTolerance`), and the row's buttons
// never start a gesture. Each level is its own sortable container, all in one group, so a page
// moves among its siblings, under another parent and into another handbook. The handbooks
// themselves stay put: the top level neither gives nor takes. A container lets in only what the
// tree's rules allow (`accepts`) — a move bound to be refused is never offered. A handbook row also
// takes a page (`HandbookDropZone`): a handbook with no pages, or a folded one, has no row of pages
// to drop into.
//
// The gesture is built on Pointer Events (`forceFallback`), as in the task list: native DnD sends
// nothing for a finger and gives no control over the preview.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useDraggable } from 'vue-draggable-plus'
import {
  IconArrowDown,
  IconArrowUp,
  IconArrowsMove,
  IconBook2,
  IconCheck,
  IconChevronRight,
  IconCopy,
  IconFileExport,
  IconFileText,
  IconFolder,
  IconFolderOpen,
  IconPlus,
  IconRestore,
  IconTrash,
} from '@tabler/icons-vue'

import ActionMenu, { type ActionMenuItem } from '@/components/ActionMenu.vue'
import { startDownload } from '@/components/files/download'
import IconSwatch from '@/components/IconSwatch.vue'
import { useClipboard } from '@/composables/useClipboard'
import { colorVarsByName } from '@/shared/colors'

import HandbookDropZone from './HandbookDropZone.vue'
import { handbookExportUrl, type TreeNode } from '../api'
import { anchorAfterDrop, type PageDrop } from '../drag'
import { HANDBOOK_DEPTH_MAX } from '../labels'

/** Duration of the sibling reorder animation — the library's stock FLIP, as in the task list. */
const ANIMATION_MS = 150
/** On a touch screen a hold, not a movement, starts the gesture — otherwise it steals scrolling. */
const TOUCH_HOLD_MS = 250

const props = withDefaults(
  defineProps<{
    nodes: TreeNode[]
    selected: string
    collapsed: Set<string>
    depth?: number
    /** The handbook or page these nodes hang under; empty on the top level, the handbooks. */
    parentCode?: string
    /**
     * Pages can be dragged. Off on a filtered tree: it shows a selection, not the layout, and a
     * place next to a visible neighbour would mean something other than what the person sees.
     */
    reorderable?: boolean
    /** Whether a page may land under a parent — the tree's rules, asked before a drop is offered. */
    accepts: (parent: string, code: string) => boolean
    /**
     * The color of the handbook these pages belong to. Empty on the top level and for a handbook
     * without a color — then everything falls back to the app accent.
     */
    tone?: string
  }>(),
  { depth: 1, parentCode: '', reorderable: true, tone: '' },
)

// Each tree item carries its handbook's color as `.color-tones` vars, and everything inside reads
// them: the folder and file icons, the selected row, the drag placeholder, the preview — even the
// preview cloned onto `<body>` keeps them, since they sit inline on the item it clones. A handbook
// item takes its own color, a page its handbook's.
const toneOf = (node: TreeNode) => (props.depth === 1 ? node.color : props.tone)

const emit = defineEmits<{
  select: [node: TreeNode]
  toggle: [node: TreeNode]
  add: [node: TreeNode]
  move: [node: TreeNode]
  up: [node: TreeNode]
  down: [node: TreeNode]
  remove: [node: TreeNode]
  restore: [node: TreeNode]
  drop: [drop: PageDrop]
  dragging: [on: boolean]
}>()

const { t } = useI18n()
const { copy, isCopied } = useClipboard()
const openMenu = ref<string | null>(null)

const container = ref<HTMLElement | null>(null)

// The list the library moves around; the tree renders `nodes`, which stay the source of truth.
const codes = ref<string[]>([])

watch(
  () => props.nodes,
  (nodes) => { codes.value = nodes.map((node) => node.code) },
  { immediate: true },
)

const isTopLevel = props.depth === 1

const sortable = useDraggable(container, codes, {
  group: {
    name: 'handbook-pages',
    pull: !isTopLevel,
    put: isTopLevel
      ? false
      : (_to, _from, dragged) => {
          const code = (dragged as HTMLElement).dataset.code
          return !!code && props.accepts(props.parentCode, code)
        },
  },
  sort: !isTopLevel,
  draggable: '.handbook-tree__item--page',
  // A row belongs to THE container it sits in — without this every enclosing level starts the
  // gesture too, and nothing moves. The row's own buttons are filtered out as well: a press on the
  // chevron, "add" or the menu is never the start of a drag.
  filter: (event: Event) => {
    const target = event.target as HTMLElement | null
    return target?.closest('.handbook-tree') !== container.value || !!target?.closest('button, .v-btn')
  },
  preventOnFilter: false,
  animation: ANIMATION_MS,
  forceFallback: true,
  fallbackOnBody: true,
  fallbackTolerance: 4,
  delay: TOUCH_HOLD_MS,
  delayOnTouchOnly: true,
  ghostClass: 'handbook-drag--ghost',
  chosenClass: 'handbook-drag--chosen',
  fallbackClass: 'handbook-drag--preview',
  scroll: true,
  scrollSensitivity: 60,
  onStart: () => emit('dragging', true),
  onEnd: (event) => {
    emit('dragging', false)
    const code = (event.item as HTMLElement).dataset.code
    const to = event.to as HTMLElement
    const parent = to.dataset.parent
    if (!code || !parent) return
    // Lifted and put back, or dropped on the row of the handbook it already tops: nothing moved,
    // and "after the neighbour above" for an untouched page would be a reorder nobody asked for.
    if (to === event.from && event.oldIndex === event.newIndex) return
    if (to.dataset.drop === 'end' && parent === props.parentCode) return
    emit('drop', { code, parent, after: anchorAfterDrop(to, code, event.newIndex) })
  },
})

watch(
  () => props.reorderable && !isTopLevel,
  (on) => { if (on) sortable.resume(); else sortable.pause() },
  { immediate: true },
)

/** The last live top-level page of a handbook — where a page dropped on its row lands after. */
function lastChild(node: TreeNode): string | null {
  const live = node.children.filter((child) => !child.deleted)
  return live[live.length - 1]?.code ?? null
}

// A deleted page (shown on request) has one action — coming back where it stood, with whatever
// left with it. Up and down count live siblings only: a deleted one holds no place in the row.
const liveNodes = computed(() => props.nodes.filter((node) => !node.deleted))

function items(node: TreeNode): ActionMenuItem[] {
  if (node.deleted) {
    return [{ key: 'restore', icon: IconRestore, label: t('handbook.list.restore'), run: () => emit('restore', node) }]
  }
  const list: ActionMenuItem[] = []
  if (props.depth < HANDBOOK_DEPTH_MAX) {
    list.push({ key: 'add', icon: IconPlus, label: t('handbook.tree.add'), hotkey: 'N', run: () => emit('add', node) })
  }
  // A handbook row: its archive is the whole handbook; the browser takes it, the server names the
  // file.
  if (props.depth === 1) {
    list.push({
      key: 'export',
      icon: IconFileExport,
      label: t('handbook.transfer.export'),
      divider: true,
      run: () => startDownload(handbookExportUrl(node.code), ''),
    })
    return list
  }
  const at = liveNodes.value.indexOf(node)
  list.push(
    { key: 'up', icon: IconArrowUp, label: t('handbook.tree.up'), disabled: at === 0, run: () => emit('up', node) },
    { key: 'down', icon: IconArrowDown, label: t('handbook.tree.down'), disabled: at === liveNodes.value.length - 1, run: () => emit('down', node) },
    { key: 'move', icon: IconArrowsMove, label: t('handbook.tree.move'), run: () => emit('move', node) },
    { key: 'delete', icon: IconTrash, label: t('handbook.tree.delete'), danger: true, hotkey: 'D', run: () => emit('remove', node) },
  )
  return list
}

const isOpen = (node: TreeNode) => node.children.length > 0 && !props.collapsed.has(node.code)

// ── Click and double click ────────────────────────────────────────────────────
// A double click arrives as two clicks first, so the first one of a pair would open the row before
// the double click could fold it. A row with children therefore waits out the double-click window
// before it opens, and a second click inside the window cancels the open. A row without children
// has nothing to fold — it opens at once.
const DOUBLE_CLICK_MS = 200
let pendingOpen: ReturnType<typeof setTimeout> | null = null

function cancelPendingOpen() {
  if (pendingOpen) clearTimeout(pendingOpen)
  pendingOpen = null
}

function onRowClick(node: TreeNode, event: MouseEvent) {
  cancelPendingOpen()
  // A deleted page is not opened: its editor would only refuse every edit. Its menu restores it.
  if (node.deleted) return
  if (!node.children.length) {
    emit('select', node)
    return
  }
  if (event.detail > 1) return
  pendingOpen = setTimeout(() => {
    pendingOpen = null
    emit('select', node)
  }, DOUBLE_CLICK_MS)
}

function onRowDblclick(node: TreeNode) {
  cancelPendingOpen()
  if (node.children.length) emit('toggle', node)
}

onBeforeUnmount(cancelPendingOpen)
</script>

<template>
  <ul
    ref="container"
    class="handbook-tree"
    :class="{ 'handbook-tree--root': depth === 1 }"
    :data-parent="parentCode || undefined"
  >
    <li
      v-for="node in nodes"
      :key="node.code"
      class="handbook-tree__item"
      :class="{
        'handbook-tree__item--page': depth > 1 && !node.deleted,
        'handbook-tree__item--deleted': node.deleted,
        'color-tones': toneOf(node),
      }"
      :style="toneOf(node) ? colorVarsByName(toneOf(node)) : undefined"
      :data-code="node.code"
    >
      <!-- A handbook row is also a drop target; a page row is wrapped in a plain block. -->
      <component
        :is="depth === 1 ? HandbookDropZone : 'div'"
        v-bind="depth === 1 ? { handbook: node.code, after: lastChild(node), accepts } : {}"
      >
        <div
          class="handbook-tree__row"
          :class="{ 'handbook-tree__row--selected': node.code === selected }"
          @click="onRowClick(node, $event)"
          @dblclick="onRowDblclick(node)"
          @contextmenu.prevent="openMenu = node.code"
        >
          <!-- The chevron keeps its place on a leaf too, so the icons of one level stand in a column. -->
          <button
            v-if="node.children.length"
            type="button"
            class="handbook-tree__chevron"
            :class="{ 'handbook-tree__chevron--open': isOpen(node) }"
            :aria-label="isOpen(node) ? t('handbook.tree.collapse') : t('handbook.tree.expand')"
            :aria-expanded="isOpen(node)"
            @click.stop="emit('toggle', node)"
            @dblclick.stop
          >
            <IconChevronRight :size="14" />
          </button>
          <span v-else class="handbook-tree__chevron handbook-tree__chevron--leaf" />

          <!-- A handbook root wears its look, as its row among the available handbooks does. -->
          <IconSwatch v-if="depth === 1 && node.icon" :icon="node.icon" :color="node.color" :width="18" />
          <IconBook2 v-else-if="depth === 1" :size="16" class="handbook-tree__icon" />
          <!-- A deleted page wears the trash instead of its folder or file — the icon column
               says "deleted" before the struck-through title is read; no handbook color, it is
               out of it. -->
          <IconTrash v-else-if="node.deleted" :size="16" class="handbook-tree__icon" />
          <component
            :is="isOpen(node) ? IconFolderOpen : node.children.length ? IconFolder : IconFileText"
            v-else
            :size="16"
            class="handbook-tree__icon"
            :class="{ 'handbook-tree__icon--toned': tone }"
          />
          <span class="handbook-tree__title">{{ node.title }}</span>
          <!-- The record's HANDBOOK@ code to the clipboard — what a task, a journal entry or the
               agent refers to it by. Adding a page is in the row's menu and the page header. -->
          <VBtn
            icon
            variant="text"
            size="x-small"
            class="handbook-tree__copy"
            :title="t('common.action.copy_code')"
            :aria-label="t('common.action.copy_code')"
            @click.stop="copy(node.code)"
            @dblclick.stop
          >
            <IconCheck v-if="isCopied(node.code)" :size="14" />
            <IconCopy v-else :size="14" />
          </VBtn>
          <ActionMenu
            class="handbook-tree__menu"
            :open="openMenu === node.code"
            :items="items(node)"
            :code="node.code"
            :label="t('handbook.tree.actions')"
            @update:open="(open) => (openMenu = open ? node.code : null)"
            @click.stop
            @dblclick.stop
          />
        </div>
      </component>
      <HandbookTree
        v-if="isOpen(node)"
        :nodes="node.children"
        :selected="selected"
        :collapsed="collapsed"
        :depth="depth + 1"
        :parent-code="node.code"
        :tone="depth === 1 ? node.color : tone"
        :reorderable="reorderable"
        :accepts="accepts"
        @select="(n) => emit('select', n)"
        @toggle="(n) => emit('toggle', n)"
        @add="(n) => emit('add', n)"
        @move="(n) => emit('move', n)"
        @up="(n) => emit('up', n)"
        @down="(n) => emit('down', n)"
        @remove="(n) => emit('remove', n)"
        @restore="(n) => emit('restore', n)"
        @drop="(d) => emit('drop', d)"
        @dragging="(on) => emit('dragging', on)"
      />
    </li>
  </ul>
</template>

<style scoped>
.handbook-tree {
  list-style: none;
  margin: 0;
  padding: 0 0 0 12px;
}

.handbook-tree--root { padding-left: 0; }

.handbook-tree__row {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 30px;
  padding: 0 4px 0 2px;
  border-radius: 6px;
  /* The app's text token, as the record's cards beside it: inherited, the row took Vuetify's
     surface color, which follows Vuetify's theme rather than ours. */
  color: var(--text);
  cursor: pointer;
  /* A double click folds the row; without this it would also select the title's word. */
  user-select: none;
}

.handbook-tree__row:hover { background: var(--surface-hover, rgba(127, 127, 127, 0.08)); }

/* The open row in its handbook's color; a handbook without one — the app accent. */
.handbook-tree__row--selected {
  background: var(--gc-fill, var(--accent-soft));
  color: var(--gc-ink, var(--accent));
}

.handbook-tree__chevron {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: 4px;
  background: none;
  color: inherit;
  cursor: pointer;
  opacity: 0.7;
  transition: transform 0.12s ease;
}

.handbook-tree__chevron:hover { opacity: 1; }
.handbook-tree__chevron--open { transform: rotate(90deg); }
.handbook-tree__chevron--leaf { cursor: default; }

.handbook-tree__icon { flex: none; opacity: 0.75; }

/* A page's icon in its handbook's color — the readable tone of the active theme, at full strength:
   faded, a hue would read as a muddy grey. */
.handbook-tree__icon--toned {
  color: var(--gc-ink);
  opacity: 1;
}

.handbook-tree__title {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.handbook-tree__menu { flex: none; }

/* A deleted page, shown on request: muted as a whole and struck through, so it never reads as a
   live one; the pointer is the default one — the row does not open. Hover restores it to full
   strength, reading it does not require restoring it. */
.handbook-tree__item--deleted > * > .handbook-tree__row {
  opacity: 0.55;
  cursor: default;
}

.handbook-tree__item--deleted > * > .handbook-tree__row:hover { opacity: 1; }

.handbook-tree__item--deleted > * > .handbook-tree__row .handbook-tree__title {
  text-decoration: line-through;
}

/* "Copy the code" shows on the row under the pointer and on the open one. */
.handbook-tree__copy { flex: none; opacity: 0; }

/* Tight against the menu's dots: the two are one cluster of row actions, and the stock x-small
   button plus the row gap left a hole between them. */
.handbook-tree__copy.v-btn {
  width: 24px;
  min-width: 24px;
  height: 24px;
  margin-inline-end: -4px;
}
.handbook-tree__row:hover .handbook-tree__copy,
.handbook-tree__row--selected .handbook-tree__copy { opacity: 1; }

/* ── Dragging ──────────────────────────────────────────────────────────────────
   The place it will land: the source stays where it was, faded on its handbook's color — where it
   was taken from and where it comes back to if let go nowhere. */
.handbook-drag--ghost > * > .handbook-tree__row {
  opacity: 0.4;
  background: var(--gc-fill, var(--accent-soft));
}
</style>

<!-- Not `scoped`: with `fallbackOnBody` the preview is a clone appended straight to `<body>`, where no
     scope attribute of this component reaches it. The rules keyed on the body's class live here too:
     in a scoped block `:global(body.x) .y` compiles to a bare `body.x` — the rest of the selector is
     dropped, and a rule meant for a row lands on the whole page. -->
<style>
/* While a page is held no row reacts to hover — a highlight would read as "drop here". */
body.handbook-dragging .handbook-tree__row:hover { background: transparent; }
body.handbook-dragging .handbook-tree__copy { opacity: 0; }

/* The preview under the cursor — the page with its whole branch, as it will land — lifted by a
   shadow and edged in its handbook's color. SortableJS writes its opacity and transform inline on
   the clone itself. */
.handbook-drag--preview {
  list-style: none;
  background: var(--surface);
  border: 1px solid var(--gc-ink, var(--accent));
  border-radius: 6px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.28);
  cursor: grabbing;
}
</style>
