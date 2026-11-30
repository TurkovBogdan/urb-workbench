import type { RouteRecordRaw } from 'vue-router'

// The research section. The backend builds the same addresses for the previews of the research
// codes (`research/lookup.py`); the code goes into the path as it is — an encoded `@` (`%40`) would
// not match the group route's pattern.
export const researchRoutes: RouteRecordRaw[] = [
  {
    path: '/research/groups',
    name: 'research-groups',
    component: () => import('./views/GroupsView.vue'),
    meta: { scroll: 'y', title: 'research.nav_groups' },
  },
  {
    path: '/research/researches',
    name: 'research-list',
    component: () => import('./views/ResearchesView.vue'),
    meta: { scroll: 'y', title: 'research.nav' },
  },
  // A group's address shares its segment with a research's and is told apart by the code's word:
  // `RESEARCH_GROUP@…` opens the list of that group, any other code the research itself. The
  // pattern outranks the bare parameter of the detail below.
  {
    path: '/research/researches/:code(RESEARCH_GROUP@.*)',
    name: 'research-group',
    component: () => import('./views/GroupView.vue'),
    meta: { scroll: 'y', title: 'research.group.detail.title' },
  },
  // The research alone on a sheet, outside the app's frame: "Export to PDF" prints this address in
  // a hidden frame. A segment of its own after the research's — the two never compete.
  {
    path: '/research/researches/:code/print',
    name: 'research-print',
    component: () => import('./views/ResearchPrintView.vue'),
    meta: { scroll: 'none', fullscreen: true, transition: 'none', title: 'common.print.title' },
  },
  // The detail pages are children of the shared frame (`DetailShell`): its rail survives going from
  // a research to its area, only the content on the right changes. The section root has no page of
  // its own and leads to the registry.
  {
    path: '/research',
    redirect: '/research/researches',
    component: () => import('@/layout/templates/DetailShell.vue'),
    children: [
      {
        path: 'researches/:code',
        name: 'research-detail',
        component: () => import('./views/ResearchView.vue'),
        meta: { scroll: 'y', title: 'research.research.detail.title' },
      },
      {
        path: 'areas/:code',
        name: 'research-area',
        component: () => import('./views/AreaView.vue'),
        meta: { scroll: 'y', title: 'research.area.detail.title' },
      },
      {
        path: 'queries/:code',
        name: 'research-query',
        component: () => import('./views/QueryView.vue'),
        meta: { scroll: 'y', title: 'research.query.detail.title' },
      },
      {
        path: 'notes/:code',
        name: 'research-note',
        component: () => import('./views/NoteView.vue'),
        meta: { scroll: 'y', title: 'research.note.detail.title' },
      },
      {
        path: 'sources/:code',
        name: 'research-source',
        component: () => import('./views/SourceView.vue'),
        meta: { scroll: 'y', title: 'research.source.detail.title' },
      },
    ],
  },
]
