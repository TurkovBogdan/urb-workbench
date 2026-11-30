import{bV as V,e1 as h,dn as S,bJ as C,eu as a,bI as s,bQ as n,dL as o,dE as i,bO as d,bL as x,dr as k,F as w,br as T,dp as c,dc as b,bq as U}from"./index-CFQEk4eT.js";import{P as B}from"./PageHeader-D_vTOMEO.js";import{S as r}from"./Spoiler-BMPvNBlS.js";import{C as O}from"./CodeBlock-BMcPGGKG.js";import{V as I}from"./VChip-DA1UyvkZ.js";import"./SectionHeader-C69ONf9a.js";import"./VSkeletonLoader-BYKTo1IS.js";import"./IconCopy-BozHrpUP.js";const z={class:"ds-page"},E={class:"ds-section"},F={class:"mb-3"},L={class:"ds-stack"},N={class:"ds-section"},D={class:"mb-3"},H={class:"ds-card"},P={class:"ds-tag"},Q={class:"ds-controls"},$={class:"ds-spec"},j={class:"ds-section"},q={class:"mb-3"},A={class:"ds-stack"},J={class:"ds-section"},M={class:"mb-3"},G={class:"ds-card"},K={class:"ds-row"},R={class:"ds-controls"},W={class:"ds-section"},X={class:"mb-3"},Y={class:"ds-card"},Z={class:"ds-row"},ss={class:"ds-controls"},es={class:"ds-row"},ts={class:"ds-controls"},os={class:"ds-section"},is={class:"mb-3"},ls=`<script setup lang="ts">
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
</template>`,as=V({__name:"SpoilerView",setup(ns){const{t:e}=h(),p=c(!1),m=c(!0),u=c(!1),_=c(!1),v=["default","minimal","card"],g=S(Object.fromEntries(v.map(f=>[f,!1])));return(f,t)=>(b(),C(T,null,{default:a(()=>[s("div",z,[n(B,{title:o(e)("design-system.page.spoiler.title"),description:o(e)("design-system.page.spoiler.description"),"back-to":"/design-system"},null,8,["title","description"]),s("section",E,[s("h6",F,i(o(e)("design-system.section.spoiler.basic")),1),s("div",L,[n(r,{modelValue:p.value,"onUpdate:modelValue":t[0]||(t[0]=l=>p.value=l),title:o(e)("design-system.section.spoiler.sample.title")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"]),n(r,{modelValue:m.value,"onUpdate:modelValue":t[1]||(t[1]=l=>m.value=l),title:o(e)("design-system.section.spoiler.sample.openTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])])]),s("section",N,[s("h6",D,i(o(e)("design-system.section.spoiler.variants")),1),s("div",H,[(b(),x(w,null,k(v,l=>s("div",{key:l,class:"ds-row"},[s("span",P,i(l),1),s("div",Q,[n(r,{modelValue:g[l],"onUpdate:modelValue":y=>g[l]=y,variant:l,title:o(e)(`design-system.section.spoiler.variantSample.${l}`)},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","onUpdate:modelValue","variant","title"])]),s("span",$,'variant="'+i(l)+'"',1)])),64))])]),s("section",j,[s("h6",q,i(o(e)("design-system.section.spoiler.slots")),1),s("div",A,[n(r,{variant:"card"},{title:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.attachments")),1)]),actions:a(()=>[n(I,{size:"x-small",variant:"tonal"},{default:a(()=>[...t[4]||(t[4]=[d("3",-1)])]),_:1})]),default:a(()=>[d(" "+i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1})])]),s("section",J,[s("h6",M,i(o(e)("design-system.section.spoiler.states")),1),s("div",G,[s("div",K,[t[5]||(t[5]=s("span",{class:"ds-tag"},"disabled",-1)),s("div",R,[n(r,{modelValue:u.value,"onUpdate:modelValue":t[2]||(t[2]=l=>u.value=l),disabled:"",title:o(e)("design-system.section.spoiler.sample.disabledTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),t[6]||(t[6]=s("span",{class:"ds-spec"},"disabled",-1))])])]),s("section",W,[s("h6",X,i(o(e)("design-system.section.spoiler.colors")),1),s("div",Y,[s("div",Z,[t[7]||(t[7]=s("span",{class:"ds-tag"},"accent",-1)),s("div",ss,[n(r,{modelValue:_.value,"onUpdate:modelValue":t[3]||(t[3]=l=>_.value=l),variant:"minimal",color:"var(--text-faint)","active-color":"var(--accent)",title:o(e)("design-system.section.spoiler.sample.colorTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),t[8]||(t[8]=s("span",{class:"ds-spec"},"color / active-color",-1))]),s("div",es,[t[9]||(t[9]=s("span",{class:"ds-tag"},"error",-1)),s("div",ts,[n(r,{variant:"minimal",color:"var(--text-faint)","active-color":"var(--error)",title:o(e)("design-system.section.spoiler.sample.dangerTitle")},{default:a(()=>[d(i(o(e)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["title"])]),t[10]||(t[10]=s("span",{class:"ds-spec"},'active-color="var(--error)"',-1))])])]),s("section",os,[s("h6",is,i(o(e)("design-system.section.spoiler.usage")),1),n(O,{code:ls,lang:"vue"})])])]),_:1}))}}),gs=U(as,[["__scopeId","data-v-dbb4df64"]]);export{gs as default};
