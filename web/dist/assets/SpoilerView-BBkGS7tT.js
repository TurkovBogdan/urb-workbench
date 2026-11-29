import{bV as V,e0 as h,dm as S,bJ as C,et as a,bI as s,bQ as n,dK as o,dD as i,bO as d,bL as x,dq as k,F as w,bq as T,dn as c,db as b,bp as U}from"./index-B1lbLb4-.js";import{P as B}from"./PageHeader-BTSYe5pT.js";import{S as r}from"./Spoiler-D32PmuaV.js";import{C as O}from"./CodeBlock-Bg76mOwQ.js";import{V as I}from"./VChip-XCt2Ugnj.js";import"./SectionHeader-CJDoW-eu.js";import"./VSkeletonLoader-Cg6D0HeT.js";import"./IconCopy-BcXEoUMW.js";const z={class:"ds-page"},D={class:"ds-section"},F={class:"mb-3"},N={class:"ds-stack"},q={class:"ds-section"},E={class:"mb-3"},H={class:"ds-card"},L={class:"ds-tag"},P={class:"ds-controls"},Q={class:"ds-spec"},$={class:"ds-section"},j={class:"mb-3"},A={class:"ds-stack"},J={class:"ds-section"},K={class:"mb-3"},M={class:"ds-card"},G={class:"ds-row"},R={class:"ds-controls"},W={class:"ds-section"},X={class:"mb-3"},Y={class:"ds-card"},Z={class:"ds-row"},ss={class:"ds-controls"},es={class:"ds-row"},ts={class:"ds-controls"},os={class:"ds-section"},is={class:"mb-3"},ls=`<script setup lang="ts">
import { ref } from 'vue'
import Spoiler from '@/components/Spoiler.vue'

const open = ref(false)
<\/script>

<template>
  <!-- Title + content, default theme -->
  <Spoiler v-model="open" title="Technical details">
    Hidden content goes here.
  </Spoiler>

  <!-- Minimal theme — borderless uppercase label -->
  <Spoiler title="Quoted history" variant="minimal">
    <p>Older messages…</p>
  </Spoiler>

  <!-- Custom title + trailing actions -->
  <Spoiler variant="card">
    <template #title>Attachments</template>
    <template #actions>
      <VChip size="x-small">3</VChip>
    </template>
    <p>Files…</p>
  </Spoiler>

  <!-- Custom header colours: resting (color) + hover (active-color) -->
  <Spoiler
    variant="minimal"
    title="Danger zone"
    color="var(--text-faint)"
    active-color="var(--error)"
  >
    <p>Irreversible actions…</p>
  </Spoiler>
</template>`,as=V({__name:"SpoilerView",setup(ns){const{t:e}=h(),p=c(!1),m=c(!0),u=c(!1),_=c(!1),v=["default","minimal","card"],g=S(Object.fromEntries(v.map(f=>[f,!1])));return(f,t)=>(b(),C(T,null,{default:a(()=>[s("div",z,[n(B,{title:o(e)("design-system.page.spoiler.title"),description:o(e)("design-system.page.spoiler.description"),"back-to":"/design-system"},null,8,["title","description"]),s("section",D,[s("h6",F,i(o(e)("design-system.section.spoiler.basic")),1),s("div",N,[n(r,{modelValue:p.value,"onUpdate:modelValue":t[0]||(t[0]=l=>p.value=l),title:o(e)("design-system.section.spoiler.sample.title")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"]),n(r,{modelValue:m.value,"onUpdate:modelValue":t[1]||(t[1]=l=>m.value=l),title:o(e)("design-system.section.spoiler.sample.openTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])])]),s("section",q,[s("h6",E,i(o(e)("design-system.section.spoiler.variants")),1),s("div",H,[(b(),x(w,null,k(v,l=>s("div",{key:l,class:"ds-row"},[s("span",L,i(l),1),s("div",P,[n(r,{modelValue:g[l],"onUpdate:modelValue":y=>g[l]=y,variant:l,title:o(e)(`design-system.section.spoiler.variantSample.${l}`)},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","onUpdate:modelValue","variant","title"])]),s("span",Q,'variant="'+i(l)+'"',1)])),64))])]),s("section",$,[s("h6",j,i(o(e)("design-system.section.spoiler.slots")),1),s("div",A,[n(r,{variant:"card"},{title:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.attachments")),1)]),actions:a(()=>[n(I,{size:"x-small",variant:"tonal"},{default:a(()=>[...t[4]||(t[4]=[d("3",-1)])]),_:1})]),default:a(()=>[d(" "+i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1})])]),s("section",J,[s("h6",K,i(o(e)("design-system.section.spoiler.states")),1),s("div",M,[s("div",G,[t[5]||(t[5]=s("span",{class:"ds-tag"},"disabled",-1)),s("div",R,[n(r,{modelValue:u.value,"onUpdate:modelValue":t[2]||(t[2]=l=>u.value=l),disabled:"",title:o(e)("design-system.section.spoiler.sample.disabledTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),t[6]||(t[6]=s("span",{class:"ds-spec"},"disabled",-1))])])]),s("section",W,[s("h6",X,i(o(e)("design-system.section.spoiler.colors")),1),s("div",Y,[s("div",Z,[t[7]||(t[7]=s("span",{class:"ds-tag"},"accent",-1)),s("div",ss,[n(r,{modelValue:_.value,"onUpdate:modelValue":t[3]||(t[3]=l=>_.value=l),variant:"minimal",color:"var(--text-faint)","active-color":"var(--accent)",title:o(e)("design-system.section.spoiler.sample.colorTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),t[8]||(t[8]=s("span",{class:"ds-spec"},"color / active-color",-1))]),s("div",es,[t[9]||(t[9]=s("span",{class:"ds-tag"},"error",-1)),s("div",ts,[n(r,{variant:"minimal",color:"var(--text-faint)","active-color":"var(--error)",title:o(e)("design-system.section.spoiler.sample.dangerTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["title"])]),t[10]||(t[10]=s("span",{class:"ds-spec"},'active-color="var(--error)"',-1))])])]),s("section",os,[s("h6",is,i(o(e)("design-system.section.spoiler.usage")),1),n(O,{code:ls,lang:"vue"})])])]),_:1}))}}),gs=U(as,[["__scopeId","data-v-dbb4df64"]]);export{gs as default};
