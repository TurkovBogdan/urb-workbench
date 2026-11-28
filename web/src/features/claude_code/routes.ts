import type { RouteRecordRaw } from 'vue-router'

export const claudeCodeRoutes: RouteRecordRaw[] = [
  {
    path: '/agents/sessions',
    name: 'agents-sessions',
    component: () => import('./views/SessionsView.vue'),
    meta: { scroll: 'y', title: 'claude_code.sessions.page.title' },
  },
  {
    // The feed scrolls itself and pins the composer to the bottom — the page needs no scroll.
    path: '/agents/sessions/:id(\\d+)',
    name: 'agents-session',
    component: () => import('./views/SessionView.vue'),
    meta: { scroll: 'none', title: 'claude_code.session.page.title' },
  },
]
