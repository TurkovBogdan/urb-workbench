import{bU as l,e0 as c,bI as p,et as i,bH as s,bP as n,dK as t,dD as o,b8 as m,ba as h,bN as _,bq as v,db as g,bp as u}from"./index-qIu53q_s.js";import{I as f}from"./IconFolderPlus-DLAa4jC4.js";import{P as b}from"./PageHeader-CnJCt6ha.js";import{D as y}from"./DetailNav-BOXx-g85.js";import{D as w}from"./DetailHead-D21Ac1Xz.js";import{C as d}from"./CodeBlock-UUApIYYs.js";import"./SectionHeader-B-esg5Bb.js";import"./VSkeletonLoader-BxQEo48y.js";import"./IconCopy-BWj0eOLL.js";import"./useClipboard-z8y7ZroY.js";import"./SwitchPanel-JHxmPJ9F.js";import"./VSwitch-BKfU7pXz.js";import"./VSelectionControl-CVzF60-G.js";import"./VSelectStepper-DR_DDMFA.js";import"./VSelect-JWuXVW6X.js";import"./VChip-BfiEp9-O.js";import"./useAppearanceOptions-gvINIs_-.js";import"./IconDotsVertical-NyQChyVS.js";import"./CopyCodeButton-CMdd37cy.js";const D={class:"ds-page"},P={class:"ds-section"},V={class:"mb-3"},k={class:"ds-note"},C={class:"ds-section"},E={class:"mb-3"},N={class:"ds-note"},S={class:"ds-frame ds-rail"},x={class:"ds-section"},H={class:"mb-3"},A={class:"ds-note"},I={class:"ds-frame"},T={class:"ds-shelf"},L={class:"ds-title"},R={class:"ds-section"},B={class:"mb-3"},q={class:"ds-card"},M={class:"ds-row"},$={class:"ds-part"},F={class:"ds-row"},G={class:"ds-part"},K={class:"ds-row"},O={class:"ds-part"},U={class:"ds-row"},j={class:"ds-part"},z={class:"ds-row"},J={class:"ds-part"},Q={class:"ds-row"},W={class:"ds-part"},X={class:"ds-row"},Y={class:"ds-part"},Z={class:"ds-row"},ss={class:"ds-part"},es={class:"ds-section"},ts={class:"mb-3"},r="RESEARCH@bc854947af58733bd93c3d",as=`// routes.ts — detail pages are children of the shared shell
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
</template>`,ns="const parentPath = computed(() =>\n  source.value ? `/research/areas/${source.value.area_code}` : '/research/researches',\n)",is="/design-system/detail-nav",ds=l({__name:"DetailNavView",setup(rs){const{t:a}=c();return(ls,e)=>(g(),p(v,null,{default:i(()=>[s("div",D,[n(b,{title:t(a)("design-system.page.detail-nav.title"),description:t(a)("design-system.page.detail-nav.description"),"back-to":"/design-system"},null,8,["title","description"]),s("section",P,[s("h6",V,o(t(a)("design-system.section.detail-nav.rule")),1),s("p",k,o(t(a)("design-system.section.detail-nav.rule_note")),1)]),s("section",C,[s("h6",E,o(t(a)("design-system.section.detail-nav.panel")),1),s("p",N,o(t(a)("design-system.section.detail-nav.panel_note")),1),s("div",S,[n(y,{parent:is,label:t(a)("design-system.section.detail-nav.sample.exit"),code:r,appearance:""},null,8,["label"])]),n(d,{code:ns,lang:"ts"})]),s("section",x,[s("h6",H,o(t(a)("design-system.section.detail-nav.head")),1),s("p",A,o(t(a)("design-system.section.detail-nav.head_note")),1),s("div",I,[n(w,{code:r},{more:i(()=>[n(m,{"prepend-icon":t(f)},{default:i(()=>[n(h,null,{default:i(()=>[_(o(t(a)("design-system.section.detail-nav.sample.move_group")),1)]),_:1})]),_:1},8,["prepend-icon"])]),above:i(()=>[s("span",T,o(t(a)("design-system.section.detail-nav.sample.shelf")),1)]),default:i(()=>[s("h1",L,o(t(a)("design-system.section.detail-nav.sample.title")),1)]),_:1})])]),s("section",R,[s("h6",B,o(t(a)("design-system.section.detail-nav.parts")),1),s("div",q,[s("div",M,[e[0]||(e[0]=s("span",{class:"ds-tag"},"DetailLayout",-1)),s("p",$,o(t(a)("design-system.section.detail-nav.part.layout")),1),e[1]||(e[1]=s("span",{class:"ds-spec"},"320px + minmax(0, 1fr)",-1))]),s("div",F,[e[2]||(e[2]=s("span",{class:"ds-tag"},"back",-1)),s("p",G,o(t(a)("design-system.section.detail-nav.part.back")),1),e[3]||(e[3]=s("span",{class:"ds-spec"},"history → parent",-1))]),s("div",K,[e[4]||(e[4]=s("span",{class:"ds-tag"},"appearance",-1)),s("p",O,o(t(a)("design-system.section.detail-nav.part.appearance")),1),e[5]||(e[5]=s("span",{class:"ds-spec"},"card under the panel",-1))]),s("div",U,[e[6]||(e[6]=s("span",{class:"ds-tag"},"parent",-1)),s("p",j,o(t(a)("design-system.section.detail-nav.part.parent")),1),e[7]||(e[7]=s("span",{class:"ds-spec"},"one level up",-1))]),s("div",z,[e[8]||(e[8]=s("span",{class:"ds-tag"},"code",-1)),s("p",J,o(t(a)("design-system.section.detail-nav.part.code")),1),e[9]||(e[9]=s("span",{class:"ds-spec"},"head + rail",-1))]),s("div",Q,[e[10]||(e[10]=s("span",{class:"ds-tag"},"DetailHead",-1)),s("p",W,o(t(a)("design-system.section.detail-nav.part.head")),1),e[11]||(e[11]=s("span",{class:"ds-spec"},"label above cards",-1))]),s("div",X,[e[12]||(e[12]=s("span",{class:"ds-tag"},"refresh",-1)),s("p",Y,o(t(a)("design-system.section.detail-nav.part.refresh")),1),e[13]||(e[13]=s("span",{class:"ds-spec"},"right edge of the first row",-1))]),s("div",Z,[e[14]||(e[14]=s("span",{class:"ds-tag"},"more",-1)),s("p",ss,o(t(a)("design-system.section.detail-nav.part.more")),1),e[15]||(e[15]=s("span",{class:"ds-spec"},"slot, otherwise no button",-1))])])]),s("section",es,[s("h6",ts,o(t(a)("design-system.section.detail-nav.markup")),1),n(d,{code:as,lang:"ts"}),n(d,{code:os,lang:"vue"})])])]),_:1}))}}),Ss=u(ds,[["__scopeId","data-v-d7021689"]]);export{Ss as default};
