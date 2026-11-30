<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import {
  IconAdjustments,
  IconAppWindow,
  IconBook2,
  IconCategory,
  IconChecklist,
  IconClock,
  IconDatabaseImport,
  IconInfoCircle,
  IconLayoutGrid,
  IconPlugConnected,
  IconSearch,
  IconServerBolt,
  IconServerCog,
  IconTelescope,
  IconTool,
  IconTypography,
  IconWorldWww,
} from '@tabler/icons-vue'

import PageLayout from '@/layout/templates/PageLayout.vue'
import type { TablerIcon } from '@/shared/nav'

const { t } = useI18n()

interface HomeLink {
  path: string
  labelKey: string
  icon: TablerIcon
}

interface HomeGroup {
  /** The menu section's code: the card is titled `common.nav.<key>` and described by `common.home.groups.<key>`. */
  key: 'tasks' | 'handbook' | 'research' | 'web_search' | 'app'
  icon: TablerIcon
  links: HomeLink[]
  /** Takes the whole row. */
  wide?: boolean
}

// One card per group of the product, in the menu's order. A card is titled by its menu section, and
// its links are the section's pages with the menu's words and icons: the page and the menu read as
// one map. The application's card takes the whole row — it gathers the service around the work.
const groups: HomeGroup[] = [
  {
    key: 'tasks',
    icon: IconChecklist,
    links: [
      { path: '/tasks/list', labelKey: 'tasks.nav_tasks', icon: IconChecklist },
      { path: '/tasks/groups', labelKey: 'tasks.nav_groups', icon: IconCategory },
      { path: '/workspaces', labelKey: 'workspace.nav', icon: IconLayoutGrid },
    ],
  },
  {
    key: 'handbook',
    icon: IconBook2,
    links: [
      { path: '/handbook/materials', labelKey: 'handbook.nav_materials', icon: IconBook2 },
      { path: '/handbook/available', labelKey: 'handbook.nav_available', icon: IconAdjustments },
    ],
  },
  {
    key: 'research',
    icon: IconTelescope,
    links: [
      { path: '/research/researches', labelKey: 'research.nav', icon: IconTelescope },
      { path: '/research/groups', labelKey: 'research.nav_groups', icon: IconCategory },
    ],
  },
  {
    key: 'web_search',
    icon: IconSearch,
    links: [
      { path: '/web-search/searches', labelKey: 'web_search.nav_searches', icon: IconSearch },
      { path: '/web-search/pages', labelKey: 'web_search.nav_pages', icon: IconWorldWww },
    ],
  },
  {
    key: 'app',
    icon: IconAppWindow,
    wide: true,
    links: [
      { path: '/mcp-servers', labelKey: 'core_mcp.nav', icon: IconServerBolt },
      { path: '/integrations', labelKey: 'core_connectors.nav', icon: IconPlugConnected },
      { path: '/settings/interface', labelKey: 'settings.interface.nav', icon: IconTypography },
      { path: '/settings/modules', labelKey: 'settings.nav_modules', icon: IconAdjustments },
      { path: '/monitoring', labelKey: 'core_monitoring.nav', icon: IconClock },
      { path: '/settings/migration', labelKey: 'data_migration.nav', icon: IconDatabaseImport },
      { path: '/settings/core', labelKey: 'setup.nav', icon: IconServerCog },
      { path: '/settings/content-repair', labelKey: 'content_repair.nav', icon: IconTool },
      { path: '/about', labelKey: 'about.nav', icon: IconInfoCircle },
    ],
  },
]
</script>

<template>
  <PageLayout>
    <div class="home">
      <div class="home__hero">
        <span class="home__badge">{{ t('common.home.badge') }}</span>
        <div class="home__brand">
          <span class="home__glyph">◈</span>
          <h1 class="home__title">{{ t('common.home.title') }}</h1>
        </div>
        <p class="home__lead">{{ t('common.home.lead') }}</p>
      </div>

      <div class="home__grid">
        <VCard
          v-for="group in groups"
          :key="group.key"
          variant="outlined"
          rounded="lg"
          class="home__card"
          :class="{ 'home__card--wide': group.wide }"
        >
          <div class="home__card-head">
            <component :is="group.icon" class="home__card-icon" :size="22" :stroke-width="1.6" />
            <h2 class="home__card-title">{{ t(`common.nav.${group.key}`) }}</h2>
          </div>
          <p class="home__card-text">{{ t(`common.home.groups.${group.key}`) }}</p>
          <div class="home__links">
            <VBtn
              v-for="link in group.links"
              :key="link.path"
              :to="link.path"
              variant="text"
              size="small"
            >
              <template #prepend><component :is="link.icon" :size="16" /></template>
              {{ t(link.labelKey) }}
            </VBtn>
          </div>
        </VCard>
      </div>
    </div>
  </PageLayout>
</template>

<style scoped>
.home {
  max-width: 880px;
  margin: 0 auto;
  padding: 24px 0 8px;
}

.home__hero {
  text-align: center;
  margin-bottom: 32px;
}

.home__badge {
  display: inline-block;
  padding: 4px 12px;
  border: 1px solid var(--border-soft);
  border-radius: 999px;
  font-size: 12px;
  font-weight: 500;
  letter-spacing: 0.02em;
  color: var(--accent);
  background: var(--accent-soft);
}

.home__brand {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 18px;
}

.home__glyph {
  font-size: 34px;
  color: var(--accent);
  line-height: 1;
}

.home__title {
  margin: 0;
  font-size: 30px;
  font-weight: 600;
  letter-spacing: -0.02em;
  color: var(--text);
}

.home__lead {
  margin: 16px auto 0;
  max-width: 660px;
  font-size: 15px;
  line-height: 1.65;
  color: var(--text-muted);
}

.home__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

/* A card is a column, and its links sit at the bottom: cards of one row are as tall as the tallest,
   and the links of neighbours stay on one line whatever the length of the text above them. */
.home__card {
  display: flex;
  flex-direction: column;
  padding: 20px;
}

.home__card--wide {
  grid-column: 1 / -1;
}

.home__card-head {
  display: flex;
  align-items: center;
  gap: 10px;
}

.home__card-icon {
  color: var(--accent);
  flex-shrink: 0;
}

.home__card-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--text);
}

.home__card-text {
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.55;
  color: var(--text-muted);
}

/* The negative margin takes a text button's own padding out of the line: the first link's icon
   stands under the text above, the hover background sticks out past the edge, like a button's. */
.home__links {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: auto -10px 0;
  padding-top: 14px;
}

@media (max-width: 720px) {
  .home__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
