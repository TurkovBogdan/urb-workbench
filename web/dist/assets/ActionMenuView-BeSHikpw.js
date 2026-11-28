import{bX as _,e7 as g,bK as h,eA as f,bJ as t,bS as m,dR as n,dJ as s,d4 as b,bQ as v,br as k,du as d,bG as A,dh as w,aa as I,v as C,t as x,bq as M}from"./index-CNE6B31a.js";import{I as T}from"./IconTrash-BuI-hz76.js";import{P as D}from"./PageHeader-DRXrVdjY.js";import{A as E}from"./ActionMenu-CfNsmdbY.js";import{C as P}from"./CodeBlock-CMC22Ld3.js";import"./SectionHeader-Cm0fYZep.js";import"./VSkeletonLoader-C5J2pgIi.js";import"./IconCopy-2suc3EC4.js";import"./IconDotsVertical-D5p9iHJn.js";import"./useClipboard-BXr-9T69.js";const V={class:"ds-page"},B={class:"ds-section"},O={class:"mb-1"},S={class:"ds-note"},N={class:"ds-card"},J={class:"ds-sample__title"},K={class:"ds-last"},U={class:"ds-section"},$={class:"mb-3"},q=`<script setup lang="ts">
import { computed, ref } from 'vue'
import { IconPencil, IconTrash } from '@tabler/icons-vue'
import ActionMenu, { type ActionMenuItem } from '@/components/ActionMenu.vue'

const menu = ref<InstanceType<typeof ActionMenu>>()
const menuOpen = ref(false)

// The key is a field of the item: the menu draws it and runs the item on it.
// Letters by meaning — E edit, D delete; C is the menu's own "Copy code"; a digit only where one was asked for
const items = computed<ActionMenuItem[]>(() => [
  { key: 'edit', icon: IconPencil, label: 'Edit', hotkey: 'E', run: edit },
  { key: 'delete', icon: IconTrash, label: 'Delete', danger: true, hotkey: 'D', run: remove },
])
<\/script>

<template>
  <!-- A right click anywhere on the row opens the same menu at the pointer -->
  <div class="row" :class="{ 'row--menu': menuOpen }" @contextmenu="menu?.openAt($event)">
    {{ entity.title }}
    <ActionMenu
      ref="menu"
      v-model:open="menuOpen"
      :items="items"
      :code="entity.code"
      label="Actions"
    />
  </div>
</template>`,z=_({__name:"ActionMenuView",setup(F){const{t:e}=g(),l=d(),c=d(!1),u=d("");function o(r){u.value=r}const y=A(()=>[{key:"edit",icon:I,label:e("design-system.section.action-menu.edit"),hotkey:"E",run:()=>o(e("design-system.section.action-menu.edit"))},{key:"delete",icon:T,label:e("design-system.section.action-menu.delete"),danger:!0,hotkey:"D",run:()=>o(e("design-system.section.action-menu.delete"))},{key:"up",icon:C,label:e("design-system.section.action-menu.up"),disabled:!0,divider:!0,hotkey:"W",run:()=>o(e("design-system.section.action-menu.up"))},{key:"down",icon:x,label:e("design-system.section.action-menu.down"),hotkey:"S",run:()=>o(e("design-system.section.action-menu.down"))}]);return(r,i)=>(w(),h(k,null,{default:f(()=>[t("div",V,[m(D,{title:n(e)("design-system.page.action-menu.title"),description:n(e)("design-system.page.action-menu.description"),"back-to":"/design-system"},null,8,["title","description"]),t("section",B,[t("h6",O,s(n(e)("design-system.section.action-menu.in_context")),1),t("p",S,s(n(e)("design-system.section.action-menu.in_context_note")),1),t("div",N,[t("div",{class:b(["ds-sample",{"ds-sample--menu":c.value}]),onContextmenu:i[1]||(i[1]=a=>{var p;return(p=l.value)==null?void 0:p.openAt(a)})},[t("span",J,s(n(e)("design-system.section.action-menu.row_title")),1),m(E,{ref_key:"menu",ref:l,open:c.value,"onUpdate:open":i[0]||(i[0]=a=>c.value=a),items:y.value,code:"TASK@F3CE1C4436",label:n(e)("design-system.section.action-menu.actions")},null,8,["open","items","label"])],34),t("p",K,[v(s(n(e)("design-system.section.action-menu.last_action"))+": ",1),t("strong",null,s(u.value||n(e)("design-system.section.action-menu.none")),1)])])]),t("section",U,[t("h6",$,s(n(e)("design-system.section.action-menu.usage")),1),m(P,{code:q,lang:"vue"})])])]),_:1}))}}),ee=M(z,[["__scopeId","data-v-ae201549"]]);export{ee as default};
