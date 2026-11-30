import{bR as p,bV as _,e1 as m,bL as f,bJ as u,dv as v,dL as e,s as h,bI as a,dE as c,c4 as b,ds as S,bF as n,dc as i,a as g,bq as k}from"./index-CCc_2GHc.js";/**
 * @license @tabler/icons-vue v3.44.0 - MIT
 *
 * This source code is licensed under the MIT license.
 * See the LICENSE file in the root directory of this source tree.
 */var E=p("outline","search-off","SearchOff",[["path",{d:"M5.039 5.062a7 7 0 0 0 9.91 9.89m1.584 -2.434a7 7 0 0 0 -9.038 -9.057",key:"svg-0"}],["path",{d:"M3 3l18 18",key:"svg-1"}]]);const I={class:"section-error",role:"alert","aria-live":"polite"},x={class:"section-error__title"},y={class:"section-error__text"},B=_({__name:"SectionError",props:{error:{}},setup(o){const r=o,{t:s}=m(),t=n(()=>r.error instanceof g&&r.error.status===404),l=n(()=>t.value?s("common.errors.section.missing"):s("common.errors.section.failed"));return(d,C)=>(i(),f("div",I,[(i(),u(v(t.value?e(E):e(h)),{class:"section-error__icon",size:40,stroke:"1.5"})),a("p",x,c(l.value),1),a("p",y,c(e(b)(o.error)),1),S(d.$slots,"actions",{},void 0,!0)]))}}),A=k(B,[["__scopeId","data-v-8a77ab45"]]);export{A as S};
