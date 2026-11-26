import{bW as f,e3 as g,bJ as _,ew as n,bI as e,bR as s,dN as o,dG as r,aQ as p,bP as m,aS as v,bl as w,bq as b,dr as u,de as y,bp as k}from"./index-C2-jzOgo.js";import{P as x}from"./PageHeader-DGcmqLbL.js";import{_ as c}from"./MarkdownRenderer.vue_vue_type_script_setup_true_lang-q8v1_x9X.js";import"./document.css_vue_type_style_index_0_src_true_lang-C2KXaELZ.js";import"./SectionHeader-RQjoD3oG.js";import"./VSkeletonLoader-mjuabDua.js";import"./CodeBlock-B5a1b3ip.js";import"./IconCopy-rSpfrngD.js";import"./useClipboard-CEbJRzea.js";import"./purify.es-DxCUJf2h.js";import"./ImageLightbox-Cl47qJEk.js";import"./IconDownload-CpZubXRk.js";import"./IconExternalLink-_rM-WDIS.js";import"./file-icon-QoM5IKsf.js";import"./IconMarkdown-BSuCql6v.js";import"./IconLayoutGrid-DVr-qkDP.js";import"./IconListCheck-BpEgFyUZ.js";import"./IconTarget-huqtk8Kf.js";import"./IconWorldSearch-BPdHlGzD.js";import"./IconTrash-Dm54x4Ct.js";import"./ActionMenu-CvdYfASh.js";import"./IconDotsVertical-7e8rOq6G.js";import"./ConfirmDialog-Hi-19Us4.js";const V={class:"ds-page"},S={class:"ds-section"},B={class:"mb-3"},P={class:"ds-card"},R={class:"ds-row"},M={class:"ds-controls"},T={class:"ds-section"},C={class:"mb-3"},D={class:"live-grid"},I={class:"live-pane"},A={class:"live-pane"},L={class:"preview-box"},N={class:"ds-section"},K={class:"mb-3"},Q={class:"preview-box"},W={class:"ds-section"},q={class:"mb-3"},E={class:"preview-box preview-box--narrow"},F=`# First-level heading

A regular paragraph with **bold text**, *italic* and \`inline code\`.

## Unordered list

- Develop and maintain backend services in Python
- Design REST APIs and integrate with external systems
- Review code, take part in architectural decisions
- Nested item:
  - Sub-item A
  - Sub-item B

## Ordered list

1. Write tests
2. Run CI
3. Ship to production

## Requirements

### Must have

- 3+ years of experience with Python 3.10+
- FastAPI / SQLAlchemy / PostgreSQL
- Understanding of asyncio and the event loop

### Nice to have

- Experience with queues (Celery, RabbitMQ, Redis)
- Knowledge of Docker and Kubernetes

## Code block

\`\`\`python
async def list_vacancies(status: str, limit: int = 50) -> list[Vacancy]:
    async with session_scope() as s:
        result = await s.execute(
            select(Vacancy).where(Vacancy.status == status).limit(limit)
        )
        return list(result.scalars())
\`\`\`

## Table

| Engine | Bundle (gzip) | Raw HTML by default | Notes |
|---|---:|:---:|---|
| markdown-it | 52.7 KB | off | plugin rules, GFM tables |
| marked | 12.5 KB | on | smallest, narrow extension model |
| unified | 36.8 KB | pipeline choice | full AST, largest ecosystem |

## Quote

> We are looking for a specialist ready to work in a fast-changing environment
> and not afraid of technical challenges.

## Task list

- [x] Migrate the renderer to markdown-it
- [ ] Wire syntax highlighting into body code blocks

---

Small text at the end of the paragraph with ~~a struck-out phrase~~, an [external link](https://example.com)
that opens in a new tab, and raw HTML like <b>this</b> which the parser escapes instead of rendering.`,h=`Requirements:
- 2+ years of experience as a Python Backend Developer
- Knowledge of Django or FastAPI
- Understanding of SOLID principles and clean code
- Experience with relational databases (PostgreSQL preferred)

What we offer:
- Remote work, 5/2 schedule
- Health insurance from the first month
- Corporate training and conferences at the company's expense
- Choice of equipment (Mac/Linux)

We offer interesting tasks, honest feedback and no bureaucracy.`,U=f({__name:"MarkdownView",setup(H){const i=u(!1),d=u(h),{t:a}=g();return(z,t)=>(y(),_(b,null,{default:n(()=>[e("div",V,[s(x,{title:o(a)("design-system.page.markdown.title"),description:o(a)("design-system.page.markdown.description"),"back-to":"/design-system"},null,8,["title","description"]),e("section",S,[e("h6",B,r(o(a)("design-system.section.markdown.props")),1),e("div",P,[e("div",R,[t[4]||(t[4]=e("span",{class:"ds-tag"},"compact",-1)),e("div",M,[s(v,{modelValue:i.value,"onUpdate:modelValue":t[0]||(t[0]=l=>i.value=l),mandatory:"",divided:"",density:"compact"},{default:n(()=>[s(p,{value:!1},{default:n(()=>[...t[2]||(t[2]=[m("false",-1)])]),_:1}),s(p,{value:!0},{default:n(()=>[...t[3]||(t[3]=[m("true",-1)])]),_:1})]),_:1},8,["modelValue"])]),t[5]||(t[5]=e("span",{class:"ds-spec"},"reduces font-size and spacing",-1))])])]),e("section",T,[e("h6",C,r(o(a)("design-system.section.markdown.liveEditor")),1),e("div",D,[e("div",I,[t[6]||(t[6]=e("span",{class:"ds-tag mb-2"},"Markdown",-1)),s(w,{modelValue:d.value,"onUpdate:modelValue":t[1]||(t[1]=l=>d.value=l),variant:"outlined",density:"compact",rows:"14","hide-details":"",style:{"font-family":"var(--font-mono)","font-size":"12px"}},null,8,["modelValue"])]),e("div",A,[t[7]||(t[7]=e("span",{class:"ds-tag mb-2"},"Result",-1)),e("div",L,[s(c,{text:d.value,compact:i.value},null,8,["text","compact"])])])])]),e("section",N,[e("h6",K,r(o(a)("design-system.section.markdown.fullDemo")),1),e("div",Q,[s(c,{text:F,compact:i.value},null,8,["compact"])])]),e("section",W,[e("h6",q,r(o(a)("design-system.section.markdown.jobContent")),1),e("div",E,[s(c,{text:h,compact:i.value},null,8,["compact"])])])])]),_:1}))}}),fe=k(U,[["__scopeId","data-v-03a7cacf"]]);export{fe as default};
