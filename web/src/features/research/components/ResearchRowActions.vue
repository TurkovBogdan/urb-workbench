<script setup lang="ts">
// The actions on a research — its row's menu: both layouts of the list, the table row and the tile,
// offer exactly the same set. The component only asks: the dialogs are the list's, one per action
// rather than one per row.
//
// The app's letters: E opens (a research is edited on its page), T opens in a new tab, D sends to
// the trash — and on a research already there D deletes it for good; both ask first. C is the
// menu's own "Copy code".
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  IconCategory,
  IconExternalLink,
  IconFileText,
  IconFlame,
  IconFolderPlus,
  IconFolderX,
  IconPencil,
  IconRestore,
  IconTrash,
} from '@tabler/icons-vue'

import ActionMenu, { type ActionMenuItem } from '@/components/ActionMenu.vue'

import type { ResearchListRow } from '../api'

const props = defineProps<{ research: ResearchListRow }>()

const open = defineModel<boolean>('open', { default: false })

const emit = defineEmits<{
  rename: []
  group: []
  detach: []
  remove: []
  restore: []
  purge: []
}>()

const { t } = useI18n()
const router = useRouter()

const menu = ref<InstanceType<typeof ActionMenu> | null>(null)

// One segment for both codes: `RESEARCH@` opens the research, `RESEARCH_GROUP@` the group's list.
const researchesPath = (code: string) => `/research/researches/${code}`

function openInNewTab(path: string) {
  window.open(router.resolve(path).href, '_blank', 'noopener')
}

// A research in the trash is not edited (the backend refuses), so its menu offers only to read it,
// to restore it and to delete it for good — an item bound to fail would make the button lie.
const items = computed<ActionMenuItem[]>(() => {
  const row = props.research
  const groupCode = row.group_code
  const opening: ActionMenuItem[] = [
    { key: 'open', icon: IconFileText, label: t('research.research.action.open'), hotkey: 'E', run: () => router.push(researchesPath(row.code)) },
    { key: 'open-tab', icon: IconExternalLink, label: t('research.action.open_new_tab'), hotkey: 'T', run: () => openInNewTab(researchesPath(row.code)) },
  ]
  if (row.deleted_at) {
    return [
      ...opening,
      { key: 'restore', icon: IconRestore, label: t('research.trash.restore'), divider: true, run: () => emit('restore') },
      { key: 'purge', icon: IconFlame, label: t('research.trash.purge'), danger: true, hotkey: 'D', run: () => emit('purge') },
    ]
  }
  return [
    ...opening,
    {
      key: 'open-group',
      icon: IconCategory,
      label: t('research.research.action.open_group'),
      disabled: !groupCode,
      run: () => { if (groupCode) router.push(researchesPath(groupCode)) },
    },
    { key: 'rename', icon: IconPencil, label: t('research.action.rename'), divider: true, run: () => emit('rename') },
    // Putting into a group and moving to another are one dialog: one field, only the title differs.
    {
      key: 'group',
      icon: IconFolderPlus,
      label: groupCode ? t('research.research.action.move_group') : t('research.research.action.set_group'),
      run: () => emit('group'),
    },
    ...(groupCode
      ? [{ key: 'detach', icon: IconFolderX, label: t('research.research.action.unset_group'), run: () => emit('detach') }]
      : []),
    { key: 'delete', icon: IconTrash, label: t('research.research.action.delete'), danger: true, hotkey: 'D', divider: true, run: () => emit('remove') },
  ]
})

defineExpose({ openAt: (event: MouseEvent) => menu.value?.openAt(event) })
</script>

<template>
  <ActionMenu
    ref="menu"
    v-model:open="open"
    :items="items"
    :code="props.research.code"
    :label="t('research.research.action.actions')"
  />
</template>
