import{bU as h,e0 as V,dm as S,bI as C,et as a,bH as s,bP as n,dK as o,dD as i,bN as d,bK as x,dq as k,F as w,bq as T,dn as c,db as b,bp as U}from"./index-B-KGmYP7.js";import{P as B}from"./PageHeader-l-E_J9Zi.js";import{S as r}from"./Spoiler-Bq4LWusd.js";import{C as I}from"./CodeBlock-D4frZfuF.js";import{V as N}from"./VChip-BElqzQOx.js";import"./SectionHeader-C8jx1K7z.js";import"./VSkeletonLoader-D21hs-oI.js";import"./IconCopy-hvmUYjpr.js";const O={class:"ds-page"},z={class:"ds-section"},D={class:"mb-3"},F={class:"ds-stack"},H={class:"ds-section"},P={class:"mb-3"},q={class:"ds-card"},E={class:"ds-tag"},K={class:"ds-controls"},$={class:"ds-spec"},j={class:"ds-section"},A={class:"mb-3"},L={class:"ds-stack"},M={class:"ds-section"},Q={class:"mb-3"},G={class:"ds-card"},J={class:"ds-row"},R={class:"ds-controls"},W={class:"ds-section"},X={class:"mb-3"},Y={class:"ds-card"},Z={class:"ds-row"},ss={class:"ds-controls"},es={class:"ds-row"},ts={class:"ds-controls"},os={class:"ds-section"},is={class:"mb-3"},ls=`<script setup lang="ts">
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
</template>`,as=h({__name:"SpoilerView",setup(ns){const{t:e}=V(),p=c(!1),m=c(!0),u=c(!1),_=c(!1),v=["default","minimal","card"],g=S(Object.fromEntries(v.map(f=>[f,!1])));return(f,t)=>(b(),C(T,null,{default:a(()=>[s("div",O,[n(B,{title:o(e)("design-system.page.spoiler.title"),description:o(e)("design-system.page.spoiler.description"),"back-to":"/design-system"},null,8,["title","description"]),s("section",z,[s("h6",D,i(o(e)("design-system.section.spoiler.basic")),1),s("div",F,[n(r,{modelValue:p.value,"onUpdate:modelValue":t[0]||(t[0]=l=>p.value=l),title:o(e)("design-system.section.spoiler.sample.title")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"]),n(r,{modelValue:m.value,"onUpdate:modelValue":t[1]||(t[1]=l=>m.value=l),title:o(e)("design-system.section.spoiler.sample.openTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])])]),s("section",H,[s("h6",P,i(o(e)("design-system.section.spoiler.variants")),1),s("div",q,[(b(),x(w,null,k(v,l=>s("div",{key:l,class:"ds-row"},[s("span",E,i(l),1),s("div",K,[n(r,{modelValue:g[l],"onUpdate:modelValue":y=>g[l]=y,variant:l,title:o(e)(`design-system.section.spoiler.variantSample.${l}`)},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","onUpdate:modelValue","variant","title"])]),s("span",$,'variant="'+i(l)+'"',1)])),64))])]),s("section",j,[s("h6",A,i(o(e)("design-system.section.spoiler.slots")),1),s("div",L,[n(r,{variant:"card"},{title:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.attachments")),1)]),actions:a(()=>[n(N,{size:"x-small",variant:"tonal"},{default:a(()=>[...t[4]||(t[4]=[d("3",-1)])]),_:1})]),default:a(()=>[d(" "+i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1})])]),s("section",M,[s("h6",Q,i(o(e)("design-system.section.spoiler.states")),1),s("div",G,[s("div",J,[t[5]||(t[5]=s("span",{class:"ds-tag"},"disabled",-1)),s("div",R,[n(r,{modelValue:u.value,"onUpdate:modelValue":t[2]||(t[2]=l=>u.value=l),disabled:"",title:o(e)("design-system.section.spoiler.sample.disabledTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),t[6]||(t[6]=s("span",{class:"ds-spec"},"disabled",-1))])])]),s("section",W,[s("h6",X,i(o(e)("design-system.section.spoiler.colors")),1),s("div",Y,[s("div",Z,[t[7]||(t[7]=s("span",{class:"ds-tag"},"accent",-1)),s("div",ss,[n(r,{modelValue:_.value,"onUpdate:modelValue":t[3]||(t[3]=l=>_.value=l),variant:"minimal",color:"var(--text-faint)","active-color":"var(--accent)",title:o(e)("design-system.section.spoiler.sample.colorTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),t[8]||(t[8]=s("span",{class:"ds-spec"},"color / active-color",-1))]),s("div",es,[t[9]||(t[9]=s("span",{class:"ds-tag"},"error",-1)),s("div",ts,[n(r,{variant:"minimal",color:"var(--text-faint)","active-color":"var(--error)",title:o(e)("design-system.section.spoiler.sample.dangerTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["title"])]),t[10]||(t[10]=s("span",{class:"ds-spec"},'active-color="var(--error)"',-1))])])]),s("section",os,[s("h6",is,i(o(e)("design-system.section.spoiler.usage")),1),n(I,{code:ls,lang:"vue"})])])]),_:1}))}}),gs=U(as,[["__scopeId","data-v-dbb4df64"]]);export{gs as default};
