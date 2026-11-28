import{bT as p,bX as _,e7 as m,bM as f,bK as u,dA as v,dR as e,s as h,bJ as a,dJ as n,c6 as b,dx as S,bG as c,dh as i,a as g,bq as k}from"./index-CNE6B31a.js";/**
 * @license @tabler/icons-vue v3.44.0 - MIT
 *
 * This source code is licensed under the MIT license.
 * See the LICENSE file in the root directory of this source tree.
 */var x=p("outline","search-off","SearchOff",[["path",{d:"M5.039 5.062a7 7 0 0 0 9.91 9.89m1.584 -2.434a7 7 0 0 0 -9.038 -9.057",key:"svg-0"}],["path",{d:"M3 3l18 18",key:"svg-1"}]]);const y={class:"section-error",role:"alert","aria-live":"polite"},B={class:"section-error__title"},E={class:"section-error__text"},I=_({__name:"SectionError",props:{error:{}},setup(o){const r=o,{t:s}=m(),t=c(()=>r.error instanceof g&&r.error.status===404),l=c(()=>t.value?s("common.errors.section.missing"):s("common.errors.section.failed"));return(d,A)=>(i(),f("div",y,[(i(),u(v(t.value?e(x):e(h)),{class:"section-error__icon",size:40,stroke:"1.5"})),a("p",B,n(l.value),1),a("p",E,n(e(b)(o.error)),1),S(d.$slots,"actions",{},void 0,!0)]))}}),M=k(I,[["__scopeId","data-v-8a77ab45"]]);export{M as S};
