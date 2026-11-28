import{bX as h,e7 as S,dt as C,bK as x,eA as a,bJ as s,bS as n,dR as o,dJ as l,bQ as d,bM as k,dw as w,F as T,br as U,du as c,dh as b,bq as B}from"./index-CNE6B31a.js";import{P as O}from"./PageHeader-DRXrVdjY.js";import{S as r}from"./Spoiler-Bj5czFSb.js";import{C as z}from"./CodeBlock-CMC22Ld3.js";import{V as A}from"./VChip-C78PX1PH.js";import"./SectionHeader-Cm0fYZep.js";import"./VSkeletonLoader-C5J2pgIi.js";import"./IconCopy-2suc3EC4.js";const D={class:"ds-page"},F={class:"ds-section"},I={class:"mb-3"},N={class:"ds-stack"},E={class:"ds-section"},H={class:"mb-3"},J={class:"ds-card"},M={class:"ds-tag"},P={class:"ds-controls"},Q={class:"ds-spec"},$={class:"ds-section"},j={class:"mb-3"},q={class:"ds-stack"},K={class:"ds-section"},L={class:"mb-3"},R={class:"ds-card"},X={class:"ds-row"},G={class:"ds-controls"},W={class:"ds-row"},Y={class:"ds-controls"},Z={class:"ds-section"},ss={class:"mb-3"},es={class:"ds-card"},ts={class:"ds-row"},os={class:"ds-controls"},is={class:"ds-row"},ls={class:"ds-controls"},as={class:"ds-section"},ns={class:"mb-3"},ds=`<script setup lang="ts">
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

  <!-- Dense — tighter header and content for stacks of small spoilers -->
  <Spoiler title="Arguments" dense>
    <pre>{ "path": "src/app.py" }</pre>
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
</template>`,rs=h({__name:"SpoilerView",setup(cs){const{t}=S(),p=c(!1),m=c(!0),u=c(!1),v=c(!1),_=c(!1),g=["default","minimal","card"],f=C(Object.fromEntries(g.map(y=>[y,!1])));return(y,e)=>(b(),x(U,null,{default:a(()=>[s("div",D,[n(O,{title:o(t)("design-system.page.spoiler.title"),description:o(t)("design-system.page.spoiler.description"),"back-to":"/design-system"},null,8,["title","description"]),s("section",F,[s("h6",I,l(o(t)("design-system.section.spoiler.basic")),1),s("div",N,[n(r,{modelValue:p.value,"onUpdate:modelValue":e[0]||(e[0]=i=>p.value=i),title:o(t)("design-system.section.spoiler.sample.title")},{default:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"]),n(r,{modelValue:m.value,"onUpdate:modelValue":e[1]||(e[1]=i=>m.value=i),title:o(t)("design-system.section.spoiler.sample.openTitle")},{default:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])])]),s("section",E,[s("h6",H,l(o(t)("design-system.section.spoiler.variants")),1),s("div",J,[(b(),k(T,null,w(g,i=>s("div",{key:i,class:"ds-row"},[s("span",M,l(i),1),s("div",P,[n(r,{modelValue:f[i],"onUpdate:modelValue":V=>f[i]=V,variant:i,title:o(t)(`design-system.section.spoiler.variantSample.${i}`)},{default:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","onUpdate:modelValue","variant","title"])]),s("span",Q,'variant="'+l(i)+'"',1)])),64))])]),s("section",$,[s("h6",j,l(o(t)("design-system.section.spoiler.slots")),1),s("div",q,[n(r,{variant:"card"},{title:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.attachments")),1)]),actions:a(()=>[n(A,{size:"x-small",variant:"tonal"},{default:a(()=>[...e[5]||(e[5]=[d("3",-1)])]),_:1})]),default:a(()=>[d(" "+l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1})])]),s("section",K,[s("h6",L,l(o(t)("design-system.section.spoiler.states")),1),s("div",R,[s("div",X,[e[6]||(e[6]=s("span",{class:"ds-tag"},"disabled",-1)),s("div",G,[n(r,{modelValue:u.value,"onUpdate:modelValue":e[2]||(e[2]=i=>u.value=i),disabled:"",title:o(t)("design-system.section.spoiler.sample.disabledTitle")},{default:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),e[7]||(e[7]=s("span",{class:"ds-spec"},"disabled",-1))]),s("div",W,[e[8]||(e[8]=s("span",{class:"ds-tag"},"dense",-1)),s("div",Y,[n(r,{modelValue:v.value,"onUpdate:modelValue":e[3]||(e[3]=i=>v.value=i),dense:"",title:o(t)("design-system.section.spoiler.sample.title")},{default:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),e[9]||(e[9]=s("span",{class:"ds-spec"},"dense",-1))])])]),s("section",Z,[s("h6",ss,l(o(t)("design-system.section.spoiler.colors")),1),s("div",es,[s("div",ts,[e[10]||(e[10]=s("span",{class:"ds-tag"},"accent",-1)),s("div",os,[n(r,{modelValue:_.value,"onUpdate:modelValue":e[4]||(e[4]=i=>_.value=i),variant:"minimal",color:"var(--text-faint)","active-color":"var(--accent)",title:o(t)("design-system.section.spoiler.sample.colorTitle")},{default:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["modelValue","title"])]),e[11]||(e[11]=s("span",{class:"ds-spec"},"color / active-color",-1))]),s("div",is,[e[12]||(e[12]=s("span",{class:"ds-tag"},"error",-1)),s("div",ls,[n(r,{variant:"minimal",color:"var(--text-faint)","active-color":"var(--error)",title:o(t)("design-system.section.spoiler.sample.dangerTitle")},{default:a(()=>[d(l(o(t)("design-system.section.spoiler.sample.body")),1)]),_:1},8,["title"])]),e[13]||(e[13]=s("span",{class:"ds-spec"},'active-color="var(--error)"',-1))])])]),s("section",as,[s("h6",ns,l(o(t)("design-system.section.spoiler.usage")),1),n(z,{code:ds,lang:"vue"})])])]),_:1}))}}),bs=B(rs,[["__scopeId","data-v-3468c9d1"]]);export{bs as default};
