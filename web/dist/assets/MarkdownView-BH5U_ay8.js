import{bV as f,e1 as g,bJ as _,eu as i,bI as e,bQ as s,dL as o,dE as r,aR as p,bO as m,aT as v,bm as w,br as b,dp as u,dc as y,bq as k}from"./index-CFQEk4eT.js";import{P as x}from"./PageHeader-D_vTOMEO.js";import{_ as c}from"./MarkdownRenderer.vue_vue_type_script_setup_true_lang-BmL1-c8h.js";import"./document.css_vue_type_style_index_0_src_true_lang-BcY3yjY-.js";import"./SectionHeader-C69ONf9a.js";import"./VSkeletonLoader-BYKTo1IS.js";import"./CodeBlock-BMcPGGKG.js";import"./IconCopy-BozHrpUP.js";import"./useClipboard-zOzemFKC.js";import"./purify.es-DxCUJf2h.js";import"./ImageLightbox-BQgbteCd.js";import"./IconDownload-CjibqavP.js";import"./IconExternalLink-CpB1SQO4.js";import"./file-icon-D1wUolKz.js";import"./IconMarkdown-65PN7Jmz.js";import"./IconLayoutGrid-DFX0DyLl.js";import"./IconListCheck-CMjv3kvD.js";import"./IconWorldSearch-CGU7jL5L.js";import"./IconTrash-B2a9xXQl.js";import"./ActionMenu-BhAAB-Xw.js";import"./IconDotsVertical-DpJCTHLX.js";import"./ConfirmDialog-I7GD7Njp.js";const V={class:"ds-page"},B={class:"ds-section"},R={class:"mb-3"},S={class:"ds-card"},M={class:"ds-row"},P={class:"ds-controls"},T={class:"ds-section"},C={class:"mb-3"},D={class:"live-grid"},I={class:"live-pane"},L={class:"live-pane"},A={class:"preview-box"},E={class:"ds-section"},K={class:"mb-3"},N={class:"preview-box"},Q={class:"ds-section"},q={class:"mb-3"},F={class:"preview-box preview-box--narrow"},U=`# First-level heading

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

We offer interesting tasks, honest feedback and no bureaucracy.`,W=f({__name:"MarkdownView",setup(H){const n=u(!1),d=u(h),{t:a}=g();return(z,t)=>(y(),_(b,null,{default:i(()=>[e("div",V,[s(x,{title:o(a)("design-system.page.markdown.title"),description:o(a)("design-system.page.markdown.description"),"back-to":"/design-system"},null,8,["title","description"]),e("section",B,[e("h6",R,r(o(a)("design-system.section.markdown.props")),1),e("div",S,[e("div",M,[t[4]||(t[4]=e("span",{class:"ds-tag"},"compact",-1)),e("div",P,[s(v,{modelValue:n.value,"onUpdate:modelValue":t[0]||(t[0]=l=>n.value=l),mandatory:"",divided:"",density:"compact"},{default:i(()=>[s(p,{value:!1},{default:i(()=>[...t[2]||(t[2]=[m("false",-1)])]),_:1}),s(p,{value:!0},{default:i(()=>[...t[3]||(t[3]=[m("true",-1)])]),_:1})]),_:1},8,["modelValue"])]),t[5]||(t[5]=e("span",{class:"ds-spec"},"reduces font-size and spacing",-1))])])]),e("section",T,[e("h6",C,r(o(a)("design-system.section.markdown.liveEditor")),1),e("div",D,[e("div",I,[t[6]||(t[6]=e("span",{class:"ds-tag mb-2"},"Markdown",-1)),s(w,{modelValue:d.value,"onUpdate:modelValue":t[1]||(t[1]=l=>d.value=l),variant:"outlined",density:"compact",rows:"14","hide-details":"",style:{"font-family":"var(--font-mono)","font-size":"12px"}},null,8,["modelValue"])]),e("div",L,[t[7]||(t[7]=e("span",{class:"ds-tag mb-2"},"Result",-1)),e("div",A,[s(c,{text:d.value,compact:n.value},null,8,["text","compact"])])])])]),e("section",E,[e("h6",K,r(o(a)("design-system.section.markdown.fullDemo")),1),e("div",N,[s(c,{text:U,compact:n.value},null,8,["compact"])])]),e("section",Q,[e("h6",q,r(o(a)("design-system.section.markdown.jobContent")),1),e("div",F,[s(c,{text:h,compact:n.value},null,8,["compact"])])])])]),_:1}))}}),he=k(W,[["__scopeId","data-v-03a7cacf"]]);export{he as default};
