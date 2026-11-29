import{bV as f,e0 as g,bJ as _,et as i,bI as e,bQ as s,dK as o,dD as r,aQ as p,bO as m,aS as v,bl as b,bq as w,dn as u,db as y,bp as k}from"./index-CLUKQ5hy.js";import{P as x}from"./PageHeader-CsqSArgC.js";import{_ as c}from"./MarkdownRenderer.vue_vue_type_script_setup_true_lang-DU3-MDl-.js";import"./document.css_vue_type_style_index_0_src_true_lang-DTwlM7Fu.js";import"./SectionHeader-Cw5pIARJ.js";import"./VSkeletonLoader-Ca9BZw1m.js";import"./CodeBlock-okl4NnIZ.js";import"./IconCopy-C-T8-Qpo.js";import"./useClipboard-DnAZ9Mjy.js";import"./purify.es-DxCUJf2h.js";import"./ImageLightbox-BXwUT-am.js";import"./IconDownload-4F1QQV-V.js";import"./IconExternalLink-iMAu1wD6.js";import"./file-icon-D0n27HRW.js";import"./IconMarkdown-DBw7bhFO.js";import"./IconLayoutGrid-CXtG8ZhD.js";import"./IconListCheck-owdjWtS2.js";import"./IconWorldSearch-BIj-O--P.js";import"./IconTrash-CgdWKVPj.js";import"./ActionMenu-BCTPiWSY.js";import"./IconDotsVertical-Cn8yBJgw.js";import"./ConfirmDialog-CfwhY66N.js";const V={class:"ds-page"},S={class:"ds-section"},B={class:"mb-3"},M={class:"ds-card"},P={class:"ds-row"},R={class:"ds-controls"},D={class:"ds-section"},T={class:"mb-3"},C={class:"live-grid"},I={class:"live-pane"},A={class:"live-pane"},K={class:"preview-box"},L={class:"ds-section"},Q={class:"mb-3"},N={class:"preview-box"},q={class:"ds-section"},E={class:"mb-3"},F={class:"preview-box preview-box--narrow"},U=`# First-level heading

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

We offer interesting tasks, honest feedback and no bureaucracy.`,W=f({__name:"MarkdownView",setup(H){const n=u(!1),d=u(h),{t:a}=g();return(z,t)=>(y(),_(w,null,{default:i(()=>[e("div",V,[s(x,{title:o(a)("design-system.page.markdown.title"),description:o(a)("design-system.page.markdown.description"),"back-to":"/design-system"},null,8,["title","description"]),e("section",S,[e("h6",B,r(o(a)("design-system.section.markdown.props")),1),e("div",M,[e("div",P,[t[4]||(t[4]=e("span",{class:"ds-tag"},"compact",-1)),e("div",R,[s(v,{modelValue:n.value,"onUpdate:modelValue":t[0]||(t[0]=l=>n.value=l),mandatory:"",divided:"",density:"compact"},{default:i(()=>[s(p,{value:!1},{default:i(()=>[...t[2]||(t[2]=[m("false",-1)])]),_:1}),s(p,{value:!0},{default:i(()=>[...t[3]||(t[3]=[m("true",-1)])]),_:1})]),_:1},8,["modelValue"])]),t[5]||(t[5]=e("span",{class:"ds-spec"},"reduces font-size and spacing",-1))])])]),e("section",D,[e("h6",T,r(o(a)("design-system.section.markdown.liveEditor")),1),e("div",C,[e("div",I,[t[6]||(t[6]=e("span",{class:"ds-tag mb-2"},"Markdown",-1)),s(b,{modelValue:d.value,"onUpdate:modelValue":t[1]||(t[1]=l=>d.value=l),variant:"outlined",density:"compact",rows:"14","hide-details":"",style:{"font-family":"var(--font-mono)","font-size":"12px"}},null,8,["modelValue"])]),e("div",A,[t[7]||(t[7]=e("span",{class:"ds-tag mb-2"},"Result",-1)),e("div",K,[s(c,{text:d.value,compact:n.value},null,8,["text","compact"])])])])]),e("section",L,[e("h6",Q,r(o(a)("design-system.section.markdown.fullDemo")),1),e("div",N,[s(c,{text:U,compact:n.value},null,8,["compact"])])]),e("section",q,[e("h6",E,r(o(a)("design-system.section.markdown.jobContent")),1),e("div",F,[s(c,{text:h,compact:n.value},null,8,["compact"])])])])]),_:1}))}}),he=k(W,[["__scopeId","data-v-03a7cacf"]]);export{he as default};
