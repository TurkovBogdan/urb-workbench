import type { RouteRecordRaw } from 'vue-router'

// A detail lives under its list's prefix: the menu lights its item by path prefix without
// `activeOn`. The backend builds the same addresses for the previews of `SEARCH@` and `PAGE@`
// (`content_search/lookup.py`).
export const contentSearchRoutes: RouteRecordRaw[] = [
  {
    path: '/content-search/queries',
    name: 'content-search-queries',
    component: () => import('./views/QueriesView.vue'),
    meta: { scroll: 'y', title: 'content_search.nav_queries' },
  },
  {
    path: '/content-search/queries/:code',
    name: 'content-search-query',
    component: () => import('./views/QueryView.vue'),
    meta: { scroll: 'y', title: 'content_search.nav_queries' },
  },
  {
    path: '/content-search/pages',
    name: 'content-search-pages',
    component: () => import('./views/PagesView.vue'),
    meta: { scroll: 'y', title: 'content_search.nav_pages' },
  },
  {
    path: '/content-search/pages/:code',
    name: 'content-search-page',
    component: () => import('./views/PageView.vue'),
    meta: { scroll: 'y', title: 'content_search.nav_pages' },
  },
]
