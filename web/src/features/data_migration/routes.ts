import type { RouteRecordRaw } from 'vue-router'

export const dataMigrationRoutes: RouteRecordRaw[] = [
  {
    path: '/settings/migration',
    name: 'settings-data-migration',
    component: () => import('./views/DataMigrationView.vue'),
    meta: { scroll: 'y', title: 'data_migration.page.title' },
  },
]
