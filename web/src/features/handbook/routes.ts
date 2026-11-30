import type { RouteRecordRaw } from 'vue-router'

import { HANDBOOK_AVAILABLE, HANDBOOK_MATERIALS } from './paths'

// The handbook section (TEST IMPLEMENTATION, TASK@8EAB179834): the materials — the canvas of the
// current workspace and its editor, one address for a handbook and a page since they share the
// HANDBOOK@ prefix (the view `interface_open(HANDBOOK@…)` opens) — and the available handbooks,
// every one of them.
export const handbookRoutes: RouteRecordRaw[] = [
  { path: '/handbook', redirect: HANDBOOK_MATERIALS },
  // A record alone on a sheet, outside the app's frame: the "PDF" button prints this address in a
  // hidden frame. Two segments after the materials, so the editor's optional one never takes it.
  {
    path: `${HANDBOOK_MATERIALS}/:code/print`,
    name: 'handbook-print',
    component: () => import('./views/HandbookPrintView.vue'),
    meta: { scroll: 'none', fullscreen: true, transition: 'none', title: 'common.print.title' },
  },
  {
    path: `${HANDBOOK_MATERIALS}/:code?`,
    name: 'handbook-editor',
    component: () => import('./views/HandbookEditorView.vue'),
    meta: { scroll: 'y', title: 'handbook.nav_materials' },
  },
  {
    path: HANDBOOK_AVAILABLE,
    name: 'handbook-list',
    component: () => import('./views/HandbookListView.vue'),
    // The page's full name, not the menu's short "Manage": a tab title stands without its section.
    meta: { scroll: 'y', title: 'handbook.list.title' },
  },
]
