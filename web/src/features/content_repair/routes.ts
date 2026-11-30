import type { RouteRecordRaw } from 'vue-router'

export const contentRepairRoutes: RouteRecordRaw[] = [
  {
    path: '/settings/content-repair',
    name: 'settings-content-repair',
    component: () => import('./views/ContentRepairView.vue'),
    meta: { scroll: 'y', title: 'content_repair.page.title' },
  },
]
