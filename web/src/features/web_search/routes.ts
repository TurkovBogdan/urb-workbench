import type { RouteRecordRaw } from 'vue-router'

// A detail lives under its list's prefix: the menu lights its item by path prefix without
// `activeOn`. The backend builds the same addresses for the previews of `WEB_SEARCH@` and
// `WEB_PAGE@` (`web_search/lookup.py`).
export const webSearchRoutes: RouteRecordRaw[] = [
  {
    path: '/web-search/searches',
    name: 'web-search-searches',
    component: () => import('./views/SearchesView.vue'),
    meta: { scroll: 'y', title: 'web_search.nav_searches' },
  },
  {
    path: '/web-search/searches/:code',
    name: 'web-search-search',
    component: () => import('./views/SearchView.vue'),
    meta: { scroll: 'y', title: 'web_search.nav_searches' },
  },
  {
    path: '/web-search/pages',
    name: 'web-search-pages',
    component: () => import('./views/PagesView.vue'),
    meta: { scroll: 'y', title: 'web_search.nav_pages' },
  },
  {
    path: '/web-search/pages/:code',
    name: 'web-search-page',
    component: () => import('./views/PageView.vue'),
    meta: { scroll: 'y', title: 'web_search.nav_pages' },
  },
]
