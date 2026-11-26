import type { RouteRecordRaw } from 'vue-router'

export const llmProvidersRoutes: RouteRecordRaw[] = [
  {
    path: '/llm/chats',
    name: 'llm-chats',
    component: () => import('./views/ChatsView.vue'),
    meta: { scroll: 'y', title: 'llm_providers.chats.page.title' },
  },
  {
    // The chat's feed scrolls itself and pins the composer to the bottom — the page needs no scroll.
    path: '/llm/chats/:id(\\d+)',
    name: 'llm-chat',
    component: () => import('./views/ChatView.vue'),
    meta: { scroll: 'none', title: 'llm_providers.chats.page.chat' },
  },
  {
    path: '/llm/models',
    name: 'llm-models',
    component: () => import('./views/LlmModelsView.vue'),
    meta: { scroll: 'y', title: 'llm_providers.page.title' },
  },
  {
    path: '/llm/system-prompts',
    name: 'llm-system-prompts',
    component: () => import('./views/SystemPromptsView.vue'),
    meta: { scroll: 'y', title: 'llm_providers.prompts.page.title' },
  },
]
