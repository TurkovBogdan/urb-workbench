import{bV as _,e0 as g,bJ as f,et as h,bI as t,bQ as m,dK as n,dD as s,c$ as b,bO as v,bq as k,dn as d,bF as w,db as A,aa as I,v as C,t as x,bp as M}from"./index-B1lbLb4-.js";import{I as D}from"./IconTrash-C_3tfa1Z.js";import{P as T}from"./PageHeader-BTSYe5pT.js";import{A as V}from"./ActionMenu-BoZgKqkh.js";import{C as E}from"./CodeBlock-Bg76mOwQ.js";import"./SectionHeader-CJDoW-eu.js";import"./VSkeletonLoader-Cg6D0HeT.js";import"./IconCopy-BcXEoUMW.js";import"./IconDotsVertical-CKjwdRlm.js";import"./useClipboard-CN1Ko9In.js";const O={class:"ds-page"},P={class:"ds-section"},B={class:"mb-1"},N={class:"ds-note"},S={class:"ds-card"},$={class:"ds-sample__title"},F={class:"ds-last"},K={class:"ds-section"},U={class:"mb-3"},q=`<script setup lang="ts">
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
</template>`,z=_({__name:"ActionMenuView",setup(H){const{t:e}=g(),l=d(),c=d(!1),u=d("");function o(r){u.value=r}const y=w(()=>[{key:"edit",icon:I,label:e("design-system.section.action-menu.edit"),hotkey:"E",run:()=>o(e("design-system.section.action-menu.edit"))},{key:"delete",icon:D,label:e("design-system.section.action-menu.delete"),danger:!0,hotkey:"D",run:()=>o(e("design-system.section.action-menu.delete"))},{key:"up",icon:C,label:e("design-system.section.action-menu.up"),disabled:!0,divider:!0,hotkey:"W",run:()=>o(e("design-system.section.action-menu.up"))},{key:"down",icon:x,label:e("design-system.section.action-menu.down"),hotkey:"S",run:()=>o(e("design-system.section.action-menu.down"))}]);return(r,i)=>(A(),f(k,null,{default:h(()=>[t("div",O,[m(T,{title:n(e)("design-system.page.action-menu.title"),description:n(e)("design-system.page.action-menu.description"),"back-to":"/design-system"},null,8,["title","description"]),t("section",P,[t("h6",B,s(n(e)("design-system.section.action-menu.in_context")),1),t("p",N,s(n(e)("design-system.section.action-menu.in_context_note")),1),t("div",S,[t("div",{class:b(["ds-sample",{"ds-sample--menu":c.value}]),onContextmenu:i[1]||(i[1]=a=>{var p;return(p=l.value)==null?void 0:p.openAt(a)})},[t("span",$,s(n(e)("design-system.section.action-menu.row_title")),1),m(V,{ref_key:"menu",ref:l,open:c.value,"onUpdate:open":i[0]||(i[0]=a=>c.value=a),items:y.value,code:"TASK@F3CE1C4436",label:n(e)("design-system.section.action-menu.actions")},null,8,["open","items","label"])],34),t("p",F,[v(s(n(e)("design-system.section.action-menu.last_action"))+": ",1),t("strong",null,s(u.value||n(e)("design-system.section.action-menu.none")),1)])])]),t("section",K,[t("h6",U,s(n(e)("design-system.section.action-menu.usage")),1),m(E,{code:q,lang:"vue"})])])]),_:1}))}}),ee=M(z,[["__scopeId","data-v-ae201549"]]);export{ee as default};
