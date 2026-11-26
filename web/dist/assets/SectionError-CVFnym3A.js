import{bS as d,bW as _,e3 as m,bL as u,bJ as f,dx as v,dN as e,s as h,bI as a,dG as n,c5 as b,du as S,bF as c,de as i,a as g,bp as k}from"./index-C2-jzOgo.js";/**
 * @license @tabler/icons-vue v3.44.0 - MIT
 *
 * This source code is licensed under the MIT license.
 * See the LICENSE file in the root directory of this source tree.
 */var x=d("outline","search-off","SearchOff",[["path",{d:"M5.039 5.062a7 7 0 0 0 9.91 9.89m1.584 -2.434a7 7 0 0 0 -9.038 -9.057",key:"svg-0"}],["path",{d:"M3 3l18 18",key:"svg-1"}]]);const I={class:"section-error",role:"alert","aria-live":"polite"},y={class:"section-error__title"},B={class:"section-error__text"},E=_({__name:"SectionError",props:{error:{}},setup(o){const r=o,{t:s}=m(),t=c(()=>r.error instanceof g&&r.error.status===404),l=c(()=>t.value?s("common.errors.section.missing"):s("common.errors.section.failed"));return(p,C)=>(i(),u("div",I,[(i(),f(v(t.value?e(x):e(h)),{class:"section-error__icon",size:40,stroke:"1.5"})),a("p",y,n(l.value),1),a("p",B,n(e(b)(o.error)),1),S(p.$slots,"actions",{},void 0,!0)]))}}),D=k(E,[["__scopeId","data-v-8a77ab45"]]);export{D as S};
