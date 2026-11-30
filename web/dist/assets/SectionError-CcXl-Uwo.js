import{bQ as d,bU as _,e0 as m,bK as u,bI as f,du as v,dK as e,s as b,bH as a,dD as n,c3 as h,dr as S,bE as c,db as i,a as g,bp as k}from"./index-qIu53q_s.js";/**
 * @license @tabler/icons-vue v3.44.0 - MIT
 *
 * This source code is licensed under the MIT license.
 * See the LICENSE file in the root directory of this source tree.
 */var E=d("outline","search-off","SearchOff",[["path",{d:"M5.039 5.062a7 7 0 0 0 9.91 9.89m1.584 -2.434a7 7 0 0 0 -9.038 -9.057",key:"svg-0"}],["path",{d:"M3 3l18 18",key:"svg-1"}]]);const I={class:"section-error",role:"alert","aria-live":"polite"},x={class:"section-error__title"},y={class:"section-error__text"},B=_({__name:"SectionError",props:{error:{}},setup(r){const o=r,{t:s}=m(),t=c(()=>o.error instanceof g&&o.error.status===404),l=c(()=>t.value?s("common.errors.section.missing"):s("common.errors.section.failed"));return(p,C)=>(i(),u("div",I,[(i(),f(v(t.value?e(E):e(b)),{class:"section-error__icon",size:40,stroke:"1.5"})),a("p",x,n(l.value),1),a("p",y,n(e(h)(r.error)),1),S(p.$slots,"actions",{},void 0,!0)]))}}),A=k(B,[["__scopeId","data-v-8a77ab45"]]);export{A as S};
