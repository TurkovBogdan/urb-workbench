import{bV as _,e1 as g,bJ as f,eu as h,bI as t,bQ as m,dL as n,dE as s,d0 as b,bO as v,br as k,dp as d,bF as w,dc as A,aa as I,v as C,t as x,bq as M}from"./index-CFQEk4eT.js";import{I as T}from"./IconTrash-B2a9xXQl.js";import{P as D}from"./PageHeader-D_vTOMEO.js";import{A as E}from"./ActionMenu-BhAAB-Xw.js";import{C as V}from"./CodeBlock-BMcPGGKG.js";import"./SectionHeader-C69ONf9a.js";import"./VSkeletonLoader-BYKTo1IS.js";import"./IconCopy-BozHrpUP.js";import"./IconDotsVertical-DpJCTHLX.js";import"./useClipboard-zOzemFKC.js";const O={class:"ds-page"},P={class:"ds-section"},B={class:"mb-1"},N={class:"ds-note"},S={class:"ds-card"},F={class:"ds-sample__title"},L={class:"ds-last"},U={class:"ds-section"},$={class:"mb-3"},q=`<script setup lang="ts">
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
</template>`,z=_({__name:"ActionMenuView",setup(H){const{t:e}=g(),l=d(),c=d(!1),u=d("");function o(r){u.value=r}const y=w(()=>[{key:"edit",icon:I,label:e("design-system.section.action-menu.edit"),hotkey:"E",run:()=>o(e("design-system.section.action-menu.edit"))},{key:"delete",icon:T,label:e("design-system.section.action-menu.delete"),danger:!0,hotkey:"D",run:()=>o(e("design-system.section.action-menu.delete"))},{key:"up",icon:C,label:e("design-system.section.action-menu.up"),disabled:!0,divider:!0,hotkey:"W",run:()=>o(e("design-system.section.action-menu.up"))},{key:"down",icon:x,label:e("design-system.section.action-menu.down"),hotkey:"S",run:()=>o(e("design-system.section.action-menu.down"))}]);return(r,i)=>(A(),f(k,null,{default:h(()=>[t("div",O,[m(D,{title:n(e)("design-system.page.action-menu.title"),description:n(e)("design-system.page.action-menu.description"),"back-to":"/design-system"},null,8,["title","description"]),t("section",P,[t("h6",B,s(n(e)("design-system.section.action-menu.in_context")),1),t("p",N,s(n(e)("design-system.section.action-menu.in_context_note")),1),t("div",S,[t("div",{class:b(["ds-sample",{"ds-sample--menu":c.value}]),onContextmenu:i[1]||(i[1]=a=>{var p;return(p=l.value)==null?void 0:p.openAt(a)})},[t("span",F,s(n(e)("design-system.section.action-menu.row_title")),1),m(E,{ref_key:"menu",ref:l,open:c.value,"onUpdate:open":i[0]||(i[0]=a=>c.value=a),items:y.value,code:"TASK@F3CE1C4436",label:n(e)("design-system.section.action-menu.actions")},null,8,["open","items","label"])],34),t("p",L,[v(s(n(e)("design-system.section.action-menu.last_action"))+": ",1),t("strong",null,s(u.value||n(e)("design-system.section.action-menu.none")),1)])])]),t("section",U,[t("h6",$,s(n(e)("design-system.section.action-menu.usage")),1),m(V,{code:q,lang:"vue"})])])]),_:1}))}}),ee=M(z,[["__scopeId","data-v-ae201549"]]);export{ee as default};
