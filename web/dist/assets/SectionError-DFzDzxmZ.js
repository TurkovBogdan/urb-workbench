import{bR as d,bV as _,e0 as m,bL as u,bJ as f,du as v,dK as e,s as b,bI as a,dD as n,c4 as h,dr as S,bF as c,db as i,a as g,bp as k}from"./index-vbkZSA3x.js";/**
 * @license @tabler/icons-vue v3.44.0 - MIT
 *
 * This source code is licensed under the MIT license.
 * See the LICENSE file in the root directory of this source tree.
 */var I=d("outline","search-off","SearchOff",[["path",{d:"M5.039 5.062a7 7 0 0 0 9.91 9.89m1.584 -2.434a7 7 0 0 0 -9.038 -9.057",key:"svg-0"}],["path",{d:"M3 3l18 18",key:"svg-1"}]]);const x={class:"section-error",role:"alert","aria-live":"polite"},y={class:"section-error__title"},B={class:"section-error__text"},E=_({__name:"SectionError",props:{error:{}},setup(r){const o=r,{t:s}=m(),t=c(()=>o.error instanceof g&&o.error.status===404),l=c(()=>t.value?s("common.errors.section.missing"):s("common.errors.section.failed"));return(p,C)=>(i(),u("div",x,[(i(),f(v(t.value?e(I):e(b)),{class:"section-error__icon",size:40,stroke:"1.5"})),a("p",y,n(l.value),1),a("p",B,n(e(h)(r.error)),1),S(p.$slots,"actions",{},void 0,!0)]))}}),V=k(E,[["__scopeId","data-v-8a77ab45"]]);export{V as S};
