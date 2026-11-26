import{bW as h,e3 as V,bJ as k,ew as a,bI as e,bR as t,dN as o,dG as c,aS as f,aQ as i,bP as d,aT as p,bL as w,dt as B,F as C,bq as I,dr as y,de as g,bp as N}from"./index-C2-jzOgo.js";import{P as x}from"./PageHeader-DGcmqLbL.js";import{C as l}from"./CodeBlock-B5a1b3ip.js";import"./SectionHeader-RQjoD3oG.js";import"./VSkeletonLoader-mjuabDua.js";import"./IconCopy-rSpfrngD.js";const E={class:"ds-page"},R={class:"ds-card__title"},D={class:"ds-props"},O={class:"ds-row"},S={class:"ds-controls"},T={class:"ds-row ds-row--border"},L={class:"ds-controls"},M={class:"ds-card__title"},A={class:"ds-card__title"},P={class:"variants"},q={class:"variant-item"},F={class:"variant-item"},U={class:"variant-item"},H={class:"variant-item"},J={class:"ds-card__title"},W={class:"lang-grid"},u=`def fetch_vacancies(status: str, limit: int = 50) -> list[Vacancy]:
    with session_scope() as session:
        return (
            session.query(Vacancy)
            .filter(Vacancy.status == status)
            .order_by(Vacancy.published_at.desc())
            .limit(limit)
            .all()
        )`,$=h({__name:"CodeBlockView",setup(j){const m=y("icon"),v=y(!1),{t:n}=V(),b={json:`{
  "id": "hh-1234567",
  "title": "Python Backend Developer",
  "salary": { "from": 180000, "to": 250000, "currency": "RUR" },
  "experience": "between3And6",
  "schedule": "remote",
  "published_at": "2026-05-17T09:00:00+05:00"
}`,typescript:`interface BlockMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

async function completeSession(sessionId: number, text: string) {
  const { data } = await api.post<BlockMessage>(\`/sessions/\${sessionId}/complete\`, { text })
  return data
}`,bash:`#!/usr/bin/env bash
set -euo pipefail
pnpm --filter web build
python build.py --clean
echo "Done: dist/release/urb-research"`,sql:`SELECT v.id, v.title, v.salary_from, c.name AS company_name
FROM hh_vacancy v
JOIN hh_company c ON c.id = v.company_id
WHERE v.status = 'active' AND v.salary_from >= 150000
ORDER BY v.published_at DESC
LIMIT 20;`};return(G,s)=>(g(),k(I,null,{default:a(()=>[e("div",E,[t(x,{title:o(n)("design-system.page.code-block.title"),description:o(n)("design-system.page.code-block.description"),"back-to":"/design-system"},null,8,["title","description"]),t(p,{class:"ds-card"},{default:a(()=>[e("h6",R,c(o(n)("design-system.section.code-block.props")),1),e("div",D,[e("div",O,[s[6]||(s[6]=e("span",{class:"ds-tag"},"variant",-1)),e("div",S,[t(f,{modelValue:m.value,"onUpdate:modelValue":s[0]||(s[0]=r=>m.value=r),mandatory:"",divided:"",density:"compact"},{default:a(()=>[t(i,{value:"minimal"},{default:a(()=>[...s[2]||(s[2]=[d("Minimal",-1)])]),_:1}),t(i,{value:"icon"},{default:a(()=>[...s[3]||(s[3]=[d("Icon",-1)])]),_:1}),t(i,{value:"accent"},{default:a(()=>[...s[4]||(s[4]=[d("Accent",-1)])]),_:1}),t(i,{value:"compact"},{default:a(()=>[...s[5]||(s[5]=[d("Compact",-1)])]),_:1})]),_:1},8,["modelValue"])]),s[7]||(s[7]=e("span",{class:"ds-spec"},"header template",-1))]),e("div",T,[s[10]||(s[10]=e("span",{class:"ds-tag"},"showLineNumbers",-1)),e("div",L,[t(f,{modelValue:v.value,"onUpdate:modelValue":s[1]||(s[1]=r=>v.value=r),mandatory:"",divided:"",density:"compact"},{default:a(()=>[t(i,{value:!1},{default:a(()=>[...s[8]||(s[8]=[d("Off",-1)])]),_:1}),t(i,{value:!0},{default:a(()=>[...s[9]||(s[9]=[d("On",-1)])]),_:1})]),_:1},8,["modelValue"])]),s[11]||(s[11]=e("span",{class:"ds-spec"},"default numbering",-1))])])]),_:1}),t(p,{class:"ds-card"},{default:a(()=>[e("h6",M,c(o(n)("design-system.section.code-block.demo")),1),t(l,{code:u,lang:"python",variant:m.value,"show-line-numbers":v.value},null,8,["variant","show-line-numbers"])]),_:1}),t(p,{class:"ds-card"},{default:a(()=>[e("h6",A,c(o(n)("design-system.section.code-block.allVariants")),1),e("div",P,[e("div",q,[s[12]||(s[12]=e("span",{class:"ds-tag"},"minimal",-1)),t(l,{code:u,lang:"python",variant:"minimal"})]),e("div",F,[s[13]||(s[13]=e("span",{class:"ds-tag"},"icon",-1)),t(l,{code:u,lang:"python",variant:"icon"})]),e("div",U,[s[14]||(s[14]=e("span",{class:"ds-tag"},"accent",-1)),t(l,{code:u,lang:"python",variant:"accent"})]),e("div",H,[s[15]||(s[15]=e("span",{class:"ds-tag"},"compact — single-line code, copy on hover",-1)),t(l,{code:"uv run pytest --core",lang:"bash",variant:"compact"})])])]),_:1}),t(p,{class:"ds-card"},{default:a(()=>[e("h6",J,c(o(n)("design-system.section.code-block.languages")),1),e("div",W,[(g(),w(C,null,B(b,(r,_)=>e("div",{key:_,class:"lang-item"},[t(l,{code:r,lang:_,variant:"icon"},null,8,["code","lang"])])),64))])]),_:1})])]),_:1}))}}),ss=N($,[["__scopeId","data-v-96c9f1a9"]]);export{ss as default};
