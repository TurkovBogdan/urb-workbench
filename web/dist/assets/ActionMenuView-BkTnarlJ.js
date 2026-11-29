import{bT as _,d_ as g,bH as f,er as h,bG as t,bO as m,dI as n,dB as s,cZ as b,bM as v,bo as k,dl as d,bD as w,d9 as A,a8 as I,u as C,s as M,bn as x}from"./index-DtNVkHOS.js";import{I as T}from"./IconTrash-DgSXIYME.js";import{P as D}from"./PageHeader-CO63qNrs.js";import{A as B}from"./ActionMenu-wC3JdZX6.js";import{C as E}from"./CodeBlock-C9jNIkB6.js";import"./SectionHeader-CN6tCHOq.js";import"./VSkeletonLoader-2vHFSP6g.js";import"./IconCopy-C9jnv_f3.js";import"./IconDotsVertical-DSwNRSUY.js";import"./useClipboard-DTp63MZ-.js";const O={class:"ds-page"},P={class:"ds-section"},V={class:"mb-1"},N={class:"ds-note"},S={class:"ds-card"},H={class:"ds-sample__title"},U={class:"ds-last"},$={class:"ds-section"},z={class:"mb-3"},F=`<script setup lang="ts">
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
</template>`,G=_({__name:"ActionMenuView",setup(K){const{t:e}=g(),l=d(),c=d(!1),u=d("");function o(r){u.value=r}const y=w(()=>[{key:"edit",icon:I,label:e("design-system.section.action-menu.edit"),hotkey:"E",run:()=>o(e("design-system.section.action-menu.edit"))},{key:"delete",icon:T,label:e("design-system.section.action-menu.delete"),danger:!0,hotkey:"D",run:()=>o(e("design-system.section.action-menu.delete"))},{key:"up",icon:C,label:e("design-system.section.action-menu.up"),disabled:!0,divider:!0,hotkey:"W",run:()=>o(e("design-system.section.action-menu.up"))},{key:"down",icon:M,label:e("design-system.section.action-menu.down"),hotkey:"S",run:()=>o(e("design-system.section.action-menu.down"))}]);return(r,i)=>(A(),f(k,null,{default:h(()=>[t("div",O,[m(D,{title:n(e)("design-system.page.action-menu.title"),description:n(e)("design-system.page.action-menu.description"),"back-to":"/design-system"},null,8,["title","description"]),t("section",P,[t("h6",V,s(n(e)("design-system.section.action-menu.in_context")),1),t("p",N,s(n(e)("design-system.section.action-menu.in_context_note")),1),t("div",S,[t("div",{class:b(["ds-sample",{"ds-sample--menu":c.value}]),onContextmenu:i[1]||(i[1]=a=>{var p;return(p=l.value)==null?void 0:p.openAt(a)})},[t("span",H,s(n(e)("design-system.section.action-menu.row_title")),1),m(B,{ref_key:"menu",ref:l,open:c.value,"onUpdate:open":i[0]||(i[0]=a=>c.value=a),items:y.value,code:"TASK@F3CE1C4436",label:n(e)("design-system.section.action-menu.actions")},null,8,["open","items","label"])],34),t("p",U,[v(s(n(e)("design-system.section.action-menu.last_action"))+": ",1),t("strong",null,s(u.value||n(e)("design-system.section.action-menu.none")),1)])])]),t("section",$,[t("h6",z,s(n(e)("design-system.section.action-menu.usage")),1),m(E,{code:F,lang:"vue"})])])]),_:1}))}}),ee=x(G,[["__scopeId","data-v-ae201549"]]);export{ee as default};
