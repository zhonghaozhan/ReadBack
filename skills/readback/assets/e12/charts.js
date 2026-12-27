/* 磨损图与另外两项检查。数字都从封存判定算，不在这里写死 */
const LV3=["full","part","none"],lv=r=>r.level==="reversed"?"none":r.level,sumv=u=>u.reads.reduce((n,r)=>n+r.v,0);
const FATE=()=>[t("三遍都说全","Clear every time"),t("有时说全","Clear sometimes"),t("每遍都不全","Never in full"),t("多半没提到","Mostly missed")];
const fate=u=>{const n=k=>u.reads.filter(r=>lv(r)===k).length;return n("full")===3?0:n("none")>1?3:n("full")?1:2};
const pen=document.createElement("canvas").getContext("2d");
function wrap(x,w,size=13,max=3){pen.font=`${size}px ${getComputedStyle(root).getPropertyValue("--ui")}`;const T=x.match(/[\u4e00-\u9fff]|[，。、；：？！”]|[^\s\u4e00-\u9fff，。、；：？！”]+\s*|\s+/g)||[],L=[""];
 const wd=x=>pen.measureText(x.trimEnd()).width,P=/^[，。、；：？！”]/;
 for(const k of T){const c=L.at(-1)+k;if(wd(c)<=w||!L.at(-1))L[L.length-1]=c;else if(P.test(k)){const z=L.at(-1);L[L.length-1]=z.slice(0,-1);L.push(z.slice(-1)+k)}else L.push(k.trimStart())}
 if(L.length>max){L.length=max;let z=L[max-1].trimEnd();while(z&&wd(z+"…")>w)z=z.slice(0,-1).trimEnd();L[max-1]=z+"…"}return L.map(v=>v.trimEnd())}
const txt=(x,y,a,c,s1)=>{const e=s("text",{x,y,"text-anchor":a,class:c||""});e.textContent=s1;return e};
const lines=(L,x,mid,a,c,lh=17)=>s("g",{},...L.map((v,i)=>txt(x,mid-(L.length-1)*lh/2+i*lh+4.5,a,c,v)));
const rib=([x0,y0,h0,x1,y1,h1])=>{const m=(x0+x1)/2;return`M${x0} ${y0}C${m} ${y0} ${m} ${y1} ${x1} ${y1}L${x1} ${y1+h1}C${m} ${y1+h1} ${m} ${y0+h0} ${x0} ${y0+h0}Z`};
/* 容器：宽度变了就重画 */
function wear(paint){const e=h("div","wear");let w=0,attached=false;e.paint=()=>{const W=Math.floor(e.clientWidth);if(!W)return;w=W;paint(e,W)};const observer=new ResizeObserver(()=>{if(!e.isConnected){if(attached)observer.disconnect();return}attached=true;if(Math.floor(e.clientWidth)!==w)e.paint()});observer.observe(e);return e}
let gid=0;
const spot=(svg,ids)=>svg.querySelectorAll("[data-c]").forEach(e=>e.classList.toggle("dim",!!ids&&!ids.includes(e.dataset.c)));
const claimG=(svg,key,u,go,...k)=>{const g=s("g",{class:"wc",tabindex:0,role:"button","data-c":key,"aria-label":`${L(u.name)}, ${tally(u)}`},...k);const on=()=>spot(svg,[key]),off=()=>spot(svg,null);g.onpointerenter=on;g.onpointerleave=off;g.onfocus=()=>{if(g.matches(":focus-visible"))on()};g.onblur=off;g.onclick=go;g.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();go()}};return g};
const openCell=(pid,u)=>()=>{const i=u.reads.reduce((b,r,k)=>r.v<u.reads[b].v?k:b,0);set({rows:true,seg:null,cell:{p:pid,u:u.id,i},read:i},true);const c=stage.querySelector(`[data-cell="${pid+u.id+i}"]`);c?.focus({preventScroll:true});c?.scrollIntoView({block:"center",behavior:calm?"auto":"smooth"})};
/* 单篇：流宽守恒。贡献 → 每遍说到多少 → 进没进复述 */
function flowGeo(U,W,H100){
 /* H100：全部份额加起来的高度。两篇并排时传同一个数，两边的 100% 就一样高 */
 const small=W<520,lab=small?W*.29:Math.min(210,W*.3),rl=small?84:128,bar=7,x0=lab+10,x2=W-rl-bar-8,xm=(x0+x2)/2+(small?6:14),n=U.length,bh=H100?H100/n:46,pitch=bh+10,un=bh/3,top=22,T=n*pitch-10,cnt=k=>U.reduce((a,u)=>a+u.reads.filter(r=>lv(r)===k).length,0),M={},R=[];let y=top;
 LV3.forEach(k=>{M[k]={y,h:cnt(k)*un,n:cnt(k)};y+=M[k].h+30});const cur1={full:M.full.y,part:M.part.y,none:M.none.y};
 U.forEach((u,i)=>{let a=top+i*pitch;LV3.forEach(k=>{const m=u.reads.filter(r=>lv(r)===k).length*un;R.push({c:u.id,k,g:[x0+bar,a,m,xm,cur1[k],m]});a+=m;cur1[k]+=m})});
 const half1=M.part.h/2,K={y:top+8,h:M.full.h+half1},Q={y:top+8+M.full.h+half1+54,h:half1+M.none.h},e=xm+bar;
 R.push({k:"full",g:[e,M.full.y,M.full.h,x2,K.y,M.full.h]},{k:"part",g:[e,M.part.y,half1,x2,K.y+M.full.h,half1]},{k:"lost",g:[e,M.part.y+half1,half1,x2,Q.y,half1]},{k:"none",g:[e,M.none.y,M.none.h,x2,Q.y+half1,M.none.h]});
 return{small,lab,bar,x0,x2,xm,top,bh,pitch,M,R,K,Q,H:Math.max(top+T,y-20,Q.y+Math.max(Q.h,40))+10}}
function flow(U,z,W,go,H100){
 const G=flowGeo(U,W,H100),svg=s("svg",{viewBox:`0 0 ${W} ${G.H}`,width:W,height:G.H,role:"group","aria-label":t(`${z.of} 份里，${z.got} 份进了复述`,`${z.got} of ${z.of} shares reached the retelling`)}),ribs=s("g",{class:"ribs"});svg.append(ribs);
 const rv=U.reduce((a,u)=>a+u.reads.filter(r=>r.level==="reversed").length,0);
 G.R.forEach(r=>ribs.append(s("path",{d:r.g[2]?rib(r.g):"",class:"rb k-"+r.k,...(r.c?{"data-c":r.c}:{})})));
 U.forEach((u,i)=>{const y=G.top+i*G.pitch,g=claimG(svg,u.id,u,go(u),s("rect",{x:0,y,width:G.lab+17,height:G.bh,fill:"transparent"}),lines(wrap(L(u.name),G.lab,G.small?12:13,Math.max(3,Math.min(5,Math.floor(G.bh/(G.small?15:17))))),G.lab,y+G.bh/2,"end","nm"+(G.small?" sm":""),G.small?15:17));let a=y;LV3.forEach(k=>{const m=u.reads.filter(r=>lv(r)===k).length*G.bh/3;if(m)g.append(s("rect",{x:G.x0,y:a,width:G.bar,height:m,class:"bar k-"+k}));a+=m});svg.append(g)});
 LV3.forEach(k=>{const m=G.M[k];if(!m.n)return;svg.append(s("rect",{x:G.xm,y:m.y,width:G.bar,height:m.h,class:"bar k-"+k}),txt(G.xm+3,m.y-7,"middle","ml1",`${k!=="none"||!rv?LEVEL(k):rv===m.n?LEVEL("reversed"):t("未传达或说反","Absent or reversed")} ${m.n}`))});
 const end=(q,c,a,b1,d)=>{if(q.h<.5)return;svg.append(s("rect",{x:G.x2,y:q.y,width:G.bar,height:q.h,class:"bar "+c}));const m=q.y+q.h/2,x=G.x2+G.bar+8;svg.append(txt(x,m-(d?11:4),"start","en1",a),txt(x,m+(d?7:14),"start","tc",b1));if(d){pen.font=`12.5px ${getComputedStyle(root).getPropertyValue("--ui")}`;const one=d.join(t("，",", "));(pen.measureText(one).width<W-x-3?[one]:d).forEach((v,i)=>svg.append(txt(x,m+23+i*15,"start","tc",v)))}};
 const p=G.M.part.n/2,o=G.M.none.n;
 end(G.K,"k-full",t("进了复述","Retold"),`${z.got} / ${z.of}`,[rate(z)]);end(G.Q,"k-none",t("磨掉了","Worn away"),`${p+o} / ${z.of}`,[p?t(`说不全 ${p}`,`${p} partial`):"",o-rv?t(`没提到 ${o-rv}`,`${o-rv} absent`):"",rv?t(`说反了 ${rv}`,`${rv} reversed`):""].filter(Boolean));
 return{svg,G,ribs}}
/* 改前改后：同一张图上让流量移过去 */
function flowSwap(host,from,U,z,W,go){const next=flow(U,z,W,go);if(!from||calm||from.G.R.length!==next.G.R.length||from.W!==W){host.replaceChildren(next.svg);next.W=W;return next}
 const A=from.G.R.map(r=>r.g),P=[...next.ribs.children];host.replaceChildren(next.svg);next.W=W;const t0=performance.now(),tick=n=>{if(!next.svg.isConnected)return;const q=Math.min(1,(n-t0)/520),e=1-(1-q)**4;P.forEach((p,i)=>{const g=next.G.R[i].g.map((v,j)=>A[i][j]+(v-A[i][j])*e);p.setAttribute("d",g[2]>.05?rib(g):"")});if(q<1)requestAnimationFrame(tick)};requestAnimationFrame(tick);return next}
/* A question judge checks the sealed free retelling, without questioning its reader. */
const probeKnown=r=>['complete','partial','omitted','error'].includes(r?.status);
const part1=x=>x.status==='complete'?1:x.status==='partial'?.5:0;
const tallyOf=a=>a.length&&a.every(probeKnown)?{n:a.reduce((n,r)=>n+part1(r),0),of:a.length,full:a.filter(r=>r.status==='complete').length,part:a.filter(r=>r.status==='partial').length,v:100*a.reduce((n,r)=>n+part1(r),0)/a.length}:null;
const PROBE={five:P=>P.story?.length===5&&P.story.every(q=>q.quick?.length===3)?tallyOf(P.story.flatMap(q=>q.quick)):null,figs:P=>tallyOf((P.claims||[]).map(c=>c.checks?.visual))};
const fiveMethod=(full=false)=>full?t('用五个问题检查三遍全文复述，不影响 ReadBack 评分。','Five questions are checked against the three full-read retellings. They do not affect the ReadBack Score.'):t('用五个问题检查同样的三遍复述，不影响 ReadBack 评分。','Five questions are checked against the same three retellings. They do not affect the ReadBack Score.');
