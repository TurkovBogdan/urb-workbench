import{bP as p,bT as _,d_ as m,bJ as f,bH as u,ds as v,dI as e,r as h,bG as a,dB as n,c2 as b,dp as S,bD as c,d9 as i,a as g,bn as k}from"./index-DtNVkHOS.js";/**
 * @license @tabler/icons-vue v3.44.0 - MIT
 *
 * This source code is licensed under the MIT license.
 * See the LICENSE file in the root directory of this source tree.
 */var B=p("outline","search-off","SearchOff",[["path",{d:"M5.039 5.062a7 7 0 0 0 9.91 9.89m1.584 -2.434a7 7 0 0 0 -9.038 -9.057",key:"svg-0"}],["path",{d:"M3 3l18 18",key:"svg-1"}]]);const I={class:"section-error",role:"alert","aria-live":"polite"},x={class:"section-error__title"},y={class:"section-error__text"},E=_({__name:"SectionError",props:{error:{}},setup(r){const o=r,{t:s}=m(),t=c(()=>o.error instanceof g&&o.error.status===404),l=c(()=>t.value?s("common.errors.section.missing"):s("common.errors.section.failed"));return(d,C)=>(i(),f("div",I,[(i(),u(v(t.value?e(B):e(h)),{class:"section-error__icon",size:40,stroke:"1.5"})),a("p",x,n(l.value),1),a("p",y,n(e(b)(r.error)),1),S(d.$slots,"actions",{},void 0,!0)]))}}),T=k(E,[["__scopeId","data-v-8a77ab45"]]);export{T as S};
