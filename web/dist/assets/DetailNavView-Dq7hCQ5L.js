import{bT as l,d_ as c,bH as p,er as i,bG as s,bO as n,dI as t,dB as o,b6 as m,b8 as h,bM as _,bo as v,d9 as g,bn as u}from"./index-DtNVkHOS.js";import{I as f}from"./IconFolderPlus-Cz6UehhO.js";import{P as y}from"./PageHeader-CO63qNrs.js";import{D as b}from"./DetailNav-BbpdvgaR.js";import{D as w}from"./DetailHead-BHcEKb2S.js";import{C as d}from"./CodeBlock-C9jNIkB6.js";import"./SectionHeader-CN6tCHOq.js";import"./VSkeletonLoader-2vHFSP6g.js";import"./IconCopy-C9jnv_f3.js";import"./useClipboard-DTp63MZ-.js";import"./SwitchPanel-D_lXxUlu.js";import"./VSwitch-0Yh0b7wG.js";import"./VSelectionControl-Cn11MUU3.js";import"./VSelectStepper-B7LQ5SVw.js";import"./VSelect-DIlT8gX-.js";import"./VChip-CUmicAUf.js";import"./useAppearanceOptions-zBJQwQLT.js";import"./IconDotsVertical-DSwNRSUY.js";import"./CopyCodeButton-DFAbMZvj.js";const D={class:"ds-page"},V={class:"ds-section"},k={class:"mb-3"},C={class:"ds-note"},E={class:"ds-section"},P={class:"mb-3"},S={class:"ds-note"},x={class:"ds-frame ds-rail"},H={class:"ds-section"},N={class:"mb-3"},T={class:"ds-note"},A={class:"ds-frame"},I={class:"ds-shelf"},L={class:"ds-title"},R={class:"ds-section"},B={class:"mb-3"},M={class:"ds-card"},q={class:"ds-row"},G={class:"ds-part"},O={class:"ds-row"},$={class:"ds-part"},F={class:"ds-row"},j={class:"ds-part"},z={class:"ds-row"},J={class:"ds-part"},K={class:"ds-row"},Q={class:"ds-part"},U={class:"ds-row"},W={class:"ds-part"},X={class:"ds-row"},Y={class:"ds-part"},Z={class:"ds-row"},ss={class:"ds-part"},es={class:"ds-section"},ts={class:"mb-3"},r="RESEARCH@bc854947af58733bd93c3d",as=`// routes.ts — detail pages are children of the shared shell
{
  path: '/research',
  component: () => import('@/layout/templates/DetailShell.vue'),
  children: [
    { path: 'researches/:code', name: 'research-detail', component: … },
    { path: 'areas/:code',      name: 'research-area',   component: … },
  ],
}

// ResearchView.vue
useDetailRail(() => ({
  parent: PARENT_PATH,
  label: t('research.back.researches'),
  code: store.research?.code ?? '',
  appearance: true,
  sections: navSections.value,
  search: {
    label: t('research.research.detail.search'),
    value: store.search,
    update: (query) => { store.search = query },
    summary: store.searching ? t('research.research.detail.found', { n: store.matchCount }) : '',
  },
}))`,os=`<template>
  <div>
    <SectionError v-if="store.error" :error="store.error" />

    <!-- The artifact's name belongs to the artifact, so it sits above the content, not in the rail.
         Actions sit at the right edge of the same row, in the same place on every detail page. -->
    <DetailHead :code="store.research.code" :loading="store.loading" @refresh="reload">
      <template #above><GroupLink v-bind="shelf" /></template>
      <TitleEditor variant="title" :heading="1" :title="store.research.title" … />
    </DetailHead>

    <VCard variant="outlined" rounded="lg">…</VCard>
  </div>
</template>`,ns="const parentPath = computed(() =>\n  source.value ? `/research/areas/${source.value.area_code}` : '/research/researches',\n)",is="/design-system/detail-nav",ds=l({__name:"DetailNavView",setup(rs){const{t:a}=c();return(ls,e)=>(g(),p(v,null,{default:i(()=>[s("div",D,[n(y,{title:t(a)("design-system.page.detail-nav.title"),description:t(a)("design-system.page.detail-nav.description"),"back-to":"/design-system"},null,8,["title","description"]),s("section",V,[s("h6",k,o(t(a)("design-system.section.detail-nav.rule")),1),s("p",C,o(t(a)("design-system.section.detail-nav.rule_note")),1)]),s("section",E,[s("h6",P,o(t(a)("design-system.section.detail-nav.panel")),1),s("p",S,o(t(a)("design-system.section.detail-nav.panel_note")),1),s("div",x,[n(b,{parent:is,label:t(a)("design-system.section.detail-nav.sample.exit"),code:r,appearance:""},null,8,["label"])]),n(d,{code:ns,lang:"ts"})]),s("section",H,[s("h6",N,o(t(a)("design-system.section.detail-nav.head")),1),s("p",T,o(t(a)("design-system.section.detail-nav.head_note")),1),s("div",A,[n(w,{code:r},{more:i(()=>[n(m,{"prepend-icon":t(f)},{default:i(()=>[n(h,null,{default:i(()=>[_(o(t(a)("design-system.section.detail-nav.sample.move_group")),1)]),_:1})]),_:1},8,["prepend-icon"])]),above:i(()=>[s("span",I,o(t(a)("design-system.section.detail-nav.sample.shelf")),1)]),default:i(()=>[s("h1",L,o(t(a)("design-system.section.detail-nav.sample.title")),1)]),_:1})])]),s("section",R,[s("h6",B,o(t(a)("design-system.section.detail-nav.parts")),1),s("div",M,[s("div",q,[e[0]||(e[0]=s("span",{class:"ds-tag"},"DetailLayout",-1)),s("p",G,o(t(a)("design-system.section.detail-nav.part.layout")),1),e[1]||(e[1]=s("span",{class:"ds-spec"},"320px + minmax(0, 1fr)",-1))]),s("div",O,[e[2]||(e[2]=s("span",{class:"ds-tag"},"back",-1)),s("p",$,o(t(a)("design-system.section.detail-nav.part.back")),1),e[3]||(e[3]=s("span",{class:"ds-spec"},"history → parent",-1))]),s("div",F,[e[4]||(e[4]=s("span",{class:"ds-tag"},"appearance",-1)),s("p",j,o(t(a)("design-system.section.detail-nav.part.appearance")),1),e[5]||(e[5]=s("span",{class:"ds-spec"},"card under the panel",-1))]),s("div",z,[e[6]||(e[6]=s("span",{class:"ds-tag"},"parent",-1)),s("p",J,o(t(a)("design-system.section.detail-nav.part.parent")),1),e[7]||(e[7]=s("span",{class:"ds-spec"},"one level up",-1))]),s("div",K,[e[8]||(e[8]=s("span",{class:"ds-tag"},"code",-1)),s("p",Q,o(t(a)("design-system.section.detail-nav.part.code")),1),e[9]||(e[9]=s("span",{class:"ds-spec"},"head + rail",-1))]),s("div",U,[e[10]||(e[10]=s("span",{class:"ds-tag"},"DetailHead",-1)),s("p",W,o(t(a)("design-system.section.detail-nav.part.head")),1),e[11]||(e[11]=s("span",{class:"ds-spec"},"label above cards",-1))]),s("div",X,[e[12]||(e[12]=s("span",{class:"ds-tag"},"refresh",-1)),s("p",Y,o(t(a)("design-system.section.detail-nav.part.refresh")),1),e[13]||(e[13]=s("span",{class:"ds-spec"},"right edge of the first row",-1))]),s("div",Z,[e[14]||(e[14]=s("span",{class:"ds-tag"},"more",-1)),s("p",ss,o(t(a)("design-system.section.detail-nav.part.more")),1),e[15]||(e[15]=s("span",{class:"ds-spec"},"slot, otherwise no button",-1))])])]),s("section",es,[s("h6",ts,o(t(a)("design-system.section.detail-nav.markup")),1),n(d,{code:as,lang:"ts"}),n(d,{code:os,lang:"vue"})])])]),_:1}))}}),xs=u(ds,[["__scopeId","data-v-d7021689"]]);export{xs as default};
