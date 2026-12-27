/* 脉络图：悬浮看关系，点开看原话，切换读者时位置不动 */
const zs=(u,rd)=>rd==null?count(u):{none:+(u.reads[rd].s==="none"),error:+(u.reads[rd].s==="error")};
const us=(u,rd)=>u.role!=="contribution"?"neutral":u.reads.some(r=>r.s==="unknown")?"unknown":rd==null?bucket(u):u.reads[rd].s==="error"?"none":u.reads[rd].s;
const missed=(P,id)=>[unitOf(P,id),...kids(P,id)].some(u=>bucket(u)==="none"),opened=(P,id,k)=>S.more[k]??(S.sub||missed(P,id));
const figTo=(f,P,mine)=>mine?own.claims.length?jump({view:"claims",figure:f,claim:(own.claims.find(c=>c.exhibits.includes(f))||own.claims[0]).id,claimPage:false}):zoom(own.exhibits.find(e=>e.id===f)):jump({view:"peers",pv:"figs",fz:P.exhibits.findIndex(e=>e.id===f)});
const SF=n=>n.subs||{},TONE={问题:"q",做法:"m",结论:"c",公开:"c"};
function diagram(M,P,mine,old){
 const side=mine?"a":"b",row=!old&&flat(),w=s("svg",{class:"wire","aria-hidden":"true"}),m=h("div","map open"+(row?" row-map":""),w),paints=[];let hint;
 // A long chain wraps, so that cards stay wide enough for whole words.
 const wrap=row&&M.length>6&&!M.some(Array.isArray)?M.length>10?6:5:0;
 if(row)m.style.gridTemplateColumns=wrap?`repeat(${wrap},minmax(0,1fr))`:M.map(n=>Array.isArray(n)?"minmax(0,1.5fr)":"minmax(0,1fr)").join(" ");
 const hot=(e,id)=>{e.onpointerenter=v=>{if(v.pointerType==="touch")return;clearTimeout(hint);hint=setTimeout(()=>trace(m,id),70)};e.onpointerleave=()=>{clearTimeout(hint);trace(m,null)};e.onfocus=()=>{if(e.matches(":focus-visible"))trace(m,id)};e.onblur=()=>trace(m,null);return e};
 const open=(id,o)=>old?o.unit&&set({ru:o.unit}):lock({side,id,...o});
 const pill=(c,f)=>{const e=hot(b(c,figS(f),()=>old?figTo(f,P,mine):open("f:"+f,{fig:f})),"f:"+f);e.dataset.f=f;return e};
 const paint=(e,id,label,base)=>paints.push((now,was,rd)=>{const st=us(unitOf(now,id),rd),o=was?us(unitOf(was,id),rd):st,word=(o!==st?WORD(o,zs(unitOf(was,id),rd))+" → ":"")+WORD(st,zs(unitOf(now,id),rd));e.className=base+" "+st+(o!==st?" moved":"");if(label)label.textContent=unitOf(now,id).role==="access"?t("公开声明 · 不计分","Availability · not scored"):label.dataset.k+t("，",", ")+lc(word);else{e.title=word;e.setAttribute("aria-label",e.textContent+", "+word)}});
 const node=n=>{
  const id=side+n.c,all=kids(P,n.c),mk=id+(old?"r":""),on=all.length&&opened(old||P,n.c,mk),K=on?all:[],label=h("small"),fold=all.length?b("fold",on?t("收起","Hide"):t(`${all.length} 个子论点`,many(all.length,"sub-point")),()=>{S.more[mk]=!on;draw(true)}):null,fs=(n.f||[]).filter(f=>row||!mine||!K.some(k=>SF(n)[k.id]===f));label.dataset.k=L(n.kind);
  const box=hot(b("t",null,()=>open(id,{unit:n.c})),id);box.append(label,L(unitOf(P,n.c).name));
  if(fold)fold.setAttribute("aria-expanded",String(!!on));const e=h("div","",box,fs.length||fold?h("div","figsof",...fs.map(f=>pill("",f)),fold):null);e.dataset.id=id;e.dataset.figs=(n.f||[]).join(" ");e.dataset.role=n.role;paint(e,n.c,label,"node tone-"+(TONE[n.k]||"f"));
  if(!K.length)return h("div","tier",e);
  return h("div","tier has",e,h("div","subs",...K.map(u=>{const sid=side+u.id,k=hot(b("sub",L(u.name),()=>open(sid,{unit:u.id})),sid);k.dataset.id=sid;k.dataset.up=id;k.dataset.figs=SF(n)[u.id]||"";paint(k,u.id,null,"sub tone-"+(TONE[n.k]||"f"));
   return h("div","branch",row?null:h("span","slot",SF(n)[u.id]?pill("pill",SF(n)[u.id]):null),k)})));
 };
 const edge=n=>{const e=h("div","edge",n.e?h("span","",L(n.e)):null);e.dataset.to=side+n.c;return e};
 m.append(...M.map(n=>Array.isArray(n)?h("div","step fan",...n.map(x=>h("div","arm",edge(x),node(x)))):h("div","step",n.e||row?edge(n):null,node(n))));
 m.paint=()=>{const before=old&&S.ba==="before";paints.forEach(f=>f(before?old:P,old&&!before?old:null,old?null:S.rd))};m.paint();m.side=side;return m;
}
/* 相关的亮，其余的淡 */
function trace(m,id){
 if(!m.isConnected)return;
 const all=[...stage.querySelectorAll(".map")];id??=S.lock&&S.lock.side===m.side?S.lock.id:null;
 all.forEach(x=>{x.classList.remove("focus");x.querySelectorAll(".lit").forEach(e=>e.classList.remove("lit"))});if(!id)return;
 const lit=new Set,box=i=>m.querySelector(`[data-id="${i}"]`),E=[...m.querySelectorAll(".wire>path[data-a]")];
 if(id.startsWith("f:")){const f=id.slice(2);m.querySelectorAll("[data-figs]").forEach(e=>{if(e.dataset.figs.split(" ").includes(f)){lit.add(e.dataset.id);if(e.dataset.up)lit.add(e.dataset.up)}});m.querySelectorAll(`[data-f="${f}"]`).forEach(e=>e.classList.add("lit"));
  E.forEach(p=>{if(box(p.dataset.b)?.dataset.up&&lit.has(p.dataset.b))p.classList.add("lit")})}
 else{if(!box(id))id=id.split(".")[0];lit.add(id);E.forEach(p=>{if(p.dataset.a===id||p.dataset.b===id){p.classList.add("lit");lit.add(p.dataset.a).add(p.dataset.b)}});
  const r=box(id)?.dataset.role;if(r&&all.length===2)all.filter(x=>x!==m).forEach(x=>{const z=[...x.querySelectorAll(`.node[data-role="${r}"]`)];if(z.length){x.classList.add("focus");z.forEach(e=>e.classList.add("lit"))}})}
 m.classList.add("focus");lit.forEach(i=>box(i)?.classList.add("lit"));
 m.querySelectorAll(".edge").forEach(e=>{if(E.some(p=>p.classList.contains("lit")&&p.dataset.b===e.dataset.to))e.classList.add("lit")});
 m.querySelectorAll(".pill,.figsof button").forEach(e=>{const k=e.closest(".branch")?.querySelector(".sub")||e.closest(".node");if(k.classList.contains("lit")&&!id.startsWith("f:"))e.classList.add("lit")});
}
const recolor=()=>{const M=[...stage.querySelectorAll(".map")];M.forEach(m=>m.paint());route();if(M[0])trace(M.find(x=>x.side===S.lock?.side)||M[0],null)};
const key=(...more)=>h("div","key",...["clear","near","none"].map(x=>h("span",x,h("i"),WORD(x,x==="none"&&[own,cur()?.paper].some(P=>P?.units.some(u=>u.role==="contribution"&&u.reads.some(r=>r.s==="error")))?{none:1,error:1}:null))),b("link",S.sub?t("只展开漏读的","Show missed only"):t("展开全部子论点","Show all sub-points"),()=>set({sub:!S.sub,more:{}},true)),...more);
/* 正交圆角连线：量出方框位置后再画，出口分开，断的一段画红虚线 */
function ortho(p,r=9){let d=`M${p[0]}`;for(let i=1;i<p.length-1;i++){const [a,c,z]=[p[i-1],p[i],p[i+1]],u=Math.hypot(c[0]-a[0],c[1]-a[1]),v=Math.hypot(z[0]-c[0],z[1]-c[1]),q=Math.min(r,u/2,v/2);if(!q)continue;d+=`L${c[0]-(c[0]-a[0])/u*q} ${c[1]-(c[1]-a[1])/u*q}Q${c} ${c[0]+(z[0]-c[0])/v*q} ${c[1]+(z[1]-c[1])/v*q}`}return d+`L${p.at(-1)}`}
function level(){
 stage.querySelectorAll(".row-map").forEach(m=>{const N=[...m.querySelectorAll(":scope>.step:not(.fan)>.tier>.node")];N.forEach(n=>n.style.minHeight="");const H=Math.max(...N.map(n=>n.offsetHeight));N.forEach(n=>n.style.minHeight=H+"px")});
 const T=[...stage.querySelectorAll(".maps .map:not(.row-map)")].map(m=>[...m.querySelectorAll(":scope>.step:not(.fan)>.tier")].slice(0,2));T.flat().forEach(t=>t.style.minHeight="");
 if(T.length===2&&Math.abs(T[0][0].getBoundingClientRect().top-T[1][0].getBoundingClientRect().top)<2)[0,1].forEach(i=>{const H=Math.max(T[0][i].offsetHeight,T[1][i].offsetHeight);T[0][i].style.minHeight=T[1][i].style.minHeight=H+"px"});
}
function route(){
 level();
 stage.querySelectorAll(".map").forEach((m,no)=>{
  const w=m.querySelector(".wire"),o=m.getBoundingClientRect(),row=m.classList.contains("row-map"),R=e=>{const q=e.getBoundingClientRect(),l=q.left-o.left,t=q.top-o.top;return{id:e.dataset.id,l,t,r:l+q.width,b:t+q.height,x:l+q.width/2,y:t+q.height/2,miss:e.classList.contains("none")}};
  const mk=n=>s("marker",{id:n+no,viewBox:"0 0 8 8",refX:7,refY:4,markerWidth:7,markerHeight:7,markerUnits:"userSpaceOnUse",orient:"auto"},s("path",{d:"M0 .5 8 4 0 7.5z",class:"m-"+n}));
  w.replaceChildren(s("defs",{},mk("ok"),mk("cut")));
  const line=(p,a,z,step)=>w.append(s("path",{d:ortho(p),class:z.miss?"cut":"","data-a":a.id,"data-b":z.id,...(step==null?{}:{"data-step":step}),"marker-end":`url(#${z.miss?"cut":"ok"}${no})`}));
  const T=[...m.querySelectorAll(":scope>.step")],N=t=>[...t.querySelectorAll(".node")].map(R);
  T.forEach((t,i)=>{
   const A=N(t),z=T[i+1],br=[...t.querySelectorAll(".sub")].map(R),a=A[0],stack=br.length&&br[0].t>=a.b-1;
   if(z){const B=N(z);
    if(row){const mid=(A[0].r+B[0].l)/2,k=(A.length>1?A:B).length;
     if(A.length===1&&B.length===1&&B[0].l<a.r){const q=B[0],y=q.t-18;line([[a.r,a.y],[a.r+9,a.y],[a.r+9,y],[q.x,y],[q.x,q.t-1]],a,q,i)}
     else if(A.length===1)B.forEach((q,j)=>{const y=k>1?a.y+(j-(k-1)/2)*12:a.y,x=mid+(k>1?[6,0,-6][j]:0);line(Math.abs(y-q.y)<2?[[a.r,q.y],[q.l-1,q.y]]:[[a.r,y],[x,y],[x,q.y],[q.l-1,q.y]],a,q,i)});
     else A.forEach(q=>line(Math.abs(q.y-B[0].y)<2?[[q.r,q.y],[B[0].l-1,q.y]]:[[q.r,q.y],[mid,q.y],[mid,B[0].y],[B[0].l-1,B[0].y]],q,B[0],i))}
    else{const base=stack?R(t).b:a.b;
     if(A.length===1&&B.length===1)line([[a.x,base],[B[0].x,B[0].t-1]],a,B[0],i);
     else if(A.length===1)B.forEach((q,j)=>{const x=a.x+(j-1)*18,y=R(t).b+[22,22,11][j];line([[x,base],[x,y],[q.x,y],[q.x,q.t-1]],a,q,i)});
     else{const y=Math.max(...A.map(q=>q.b))+18;A.forEach(q=>line([[q.x,q.b],[q.x,y],[B[0].x,y],[B[0].x,B[0].t-1]],q,B[0],i))}}}
   const n=br.length,gap=Math.min(15,(a.b-a.t-18)/Math.max(1,n));
   br.forEach((q,j)=>{if(stack)return line([[a.l+13,a.b],[a.l+13,q.y],[q.l-1,q.y]],a,q);const y=n===1?a.y:a.y+(j-(n-1)/2)*gap,x=a.r+11+7*Math.min(j,n-1-j);line(Math.abs(y-q.y)<2?[[a.r,q.y],[q.l-1,q.y]]:[[a.r,y],[x,y],[x,q.y],[q.l-1,q.y]],a,q)});
  })});
}
/* 光点沿主线走，走到没读到的那一环就停。只表示阅读顺序 */
let beat=0;
async function pulse(){
 if(calm)return;const me=++beat;
 await Promise.all([...stage.querySelectorAll(".maps .map")].map(async m=>{const w=m.querySelector(".wire");w.querySelectorAll(".pulse").forEach(e=>e.remove());
  for(let i=0;i<40;i++){const g=[...w.querySelectorAll(`path[data-step="${i}"]`)];if(!g.length)return;
   await Promise.all(g.map(p=>{const L=p.getTotalLength(),cut=p.classList.contains("cut"),q=s("path",{d:p.getAttribute("d"),class:"pulse"});q.style.strokeDasharray=`16 ${L+40}`;w.append(q);
    const from=m.querySelector(`[data-id="${p.dataset.a}"]`);from?.animate([{filter:"brightness(1)"},{filter:"brightness(1.18)"},{filter:"brightness(1)"}],{duration:520});
    return q.animate([{strokeDashoffset:16},{strokeDashoffset:cut?-L*.45:-L}],{duration:Math.max(300,L*5),easing:"ease-in-out",fill:"forwards"}).finished.then(()=>{if(cut){q.animate([{opacity:1},{opacity:0}],{duration:500,fill:"forwards"});m.querySelector(`[data-id="${p.dataset.b}"]`)?.animate([{boxShadow:"0 0 0 0 var(--cut)"},{boxShadow:"0 0 0 8px transparent"}],{duration:900,iterations:3})}else q.remove()})}));
   if(me!==beat||g.every(p=>p.classList.contains("cut")))return}}));
}
/* 锁定：在方框的另一侧打开原话和原文 */
function lock(o){if(!stage.querySelector(".panel"))opener=document.activeElement;S.lock=S.lock&&S.lock.side===o.side&&S.lock.id===o.id?null:o;S.read=S.rd;S.ch=0;panel();if(S.lock&&innerWidth<=900){const e=stage.querySelector(`.map [data-id="${o.id}"]`)||stage.querySelector(".map .lit");if(e)scrollTo({top:scrollY+e.getBoundingClientRect().top-90,behavior:calm?"auto":"smooth"})}}
let opener=null;const unlock=()=>{S.lock=null;panel();if(opener?.isConnected)opener.focus({preventScroll:true});opener=null};
function crop(hits,unit){
 const H=Object.keys(hits||{}).flatMap(p=>hits[p].map(x=>[+p,x]));if(!H.length)return null;const i=S.ch=Math.min(S.ch||0,H.length-1),[p,bs]=H[i];
 const sh=h("div","sheet"),im=h("img");im.src=pages[p];im.alt=t(`论文第 ${p} 页`,`Paper, page ${p}`);sh.append(im);ink(sh,bs);sh.style.transform=`translateY(min(0px,calc(${-bs[0][1]}% + 90px)))`;
 const go=d=>{S.ch=i+d;panel()},up=b("link",t("上一处","Previous"),()=>go(-1)),dn=b("link",t("下一处","Next"),()=>go(1));up.disabled=!i;dn.disabled=i===H.length-1;
 return h("div","src",h("div","bar",h("span","soft",t(`论文第 ${p} 页，第 ${i+1} 处，共 ${H.length} 处`,`Page ${p}, ${i+1} of ${H.length}`)),up,dn,b("link",t("看整页","Full page"),()=>jump({view:"retell",unit}))),h("div","crop",sh));
}
function panel(){
 const was=stage.querySelector(".panel"),fresh=!was,top=was?.scrollTop||0;was?.remove();
 const O=S.lock,maps=[...stage.querySelectorAll(".maps .map")];if(!maps.length)return;const m=maps.find(x=>x.side===O?.side);trace(m||maps[0],null);if(!O)return;
 const mine=O.side==="a",P=mine?own:cur().paper,sw=o=>{Object.assign(S,o);panel()},box=h("div","panel"+(fresh?" fresh":"")),K=[];box.tabIndex=-1;box.setAttribute("role","region");box.setAttribute("aria-label",t("原话和原文","Quotes and source"));
 if(O.fig){const e=P.exhibits.find(e=>e.id===O.fig),im=h("img");im.src=e.image;im.alt=e.caption;K.push(h("h2","",fig(O.fig)),h("p","soft",cited(e)),im,h("p","quote cap1",e.caption),h("p","",b("link",mine?t("看它支撑哪条主张","See the claim it supports"):t("和你的图逐张对照","Compare with your figures"),()=>figTo(O.fig,P,mine))))}
 else{
  const u=unitOf(P,O.unit),i=S.read??best(u),r=u.reads[i],G=[unitOf(P,u.up||u.id),...kids(P,u.up||u.id)];
  if(G.length>1)K.push(h("div","picks",...G.map((k,n)=>b("pick1 "+us(k,S.rd),n?L(k.name):t("整条","Whole point"),()=>{O.unit=k.id;O.id=O.side+k.id;S.ch=0;S.read=S.rd;panel()},k===u))));
  K.push(h("h2","",L(u.name)),h("p","soft",tally(u)+(u.base?" "+t(`已计入${kindOf(P,u.base)}，不另外计分。`,`Counted under ${kindOf(P,u.base)}, not scored separately.`):"")),passSwitch(i,"read",sw),marked(inZh()?P.zh[i]:P.summaries[i],inZh()?null:r.q),inZh()&&r.q?h("p","said",h("small","",t("对应的英文原话","Original English")),h("mark","",r.q)):null,r.q?null:h("p","soft gap",nothing()),verdict(r),mine&&Object.keys(u.hits).length?crop(u.hits,u.id):h("div","said",h("small","",t("摘要里的原句","From the abstract")),h("p","quote",u.src)));
 }
 box.append(b("link shut",t("关闭","Close"),unlock),...K.filter(Boolean));
 const e=O.fig?m.querySelector(".lit"):m.querySelector(`[data-id="${O.id}"]`)||m.querySelector(`[data-id="${O.id.split(".")[0]}"]`),q=e?.getBoundingClientRect();if(q&&q.left+q.width/2>innerWidth/2)box.classList.add("left");stage.append(box);if(!fresh)box.scrollTop=top;
}
const nothing=()=>t("这遍没有对应的复述。","Nothing in this reading matches."),cited=e=>t(`在第 ${e.page} 页。`,`On page ${e.page}. `)+(e.refs?.length?t(`正文第 ${join(e.refs)} 页提到它。`,`Cited on page${e.refs.length>1?"s":""} ${join(e.refs.map(String))}.`):"");
addEventListener("click",e=>{if(S.lock&&e.target.isConnected&&!$("dlg").open&&!e.target.closest("button,a,.panel,dialog,.node"))unlock()});
addEventListener("keydown",e=>{if(e.key==="Escape"&&S.lock&&!$("dlg").open)unlock()});
/* 导出：把当前结构图画成一张干净的图片。hide 时只留结构和状态，不画论文文字 */
async function snapshot(hide){
 const held=S.lock;S.lock=null;panel();stage.querySelectorAll(".pulse").forEach(e=>e.remove());beat++;
 const R0=stage.querySelector(".maps"),o=R0.getBoundingClientRect(),K=2,pad=44,head=132,W=o.width+pad*2,H=o.height+head+54,c=h("canvas");c.width=W*K;c.height=H*K;const g=c.getContext("2d"),css=getComputedStyle(root),C=n=>css.getPropertyValue(n).trim(),serif=C("--read");
 g.scale(K,K);g.fillStyle=C("--desk");g.fillRect(0,0,W,H);
 g.save();g.translate(pad+28,34);g.scale(.42,.42);document.querySelectorAll(".mark path").forEach((p,i)=>{g.fillStyle=i?"#F2B100":C("--ink");g.fill(new Path2D(p.getAttribute("d")))});g.restore();
 g.textBaseline="alphabetic";g.fillStyle=C("--ink");g.font=`600 21px ${serif}`;g.fillText("ReadBack",pad+64,55);
 if(own.score){g.textAlign="right";g.fillText(RB()+` ${half(own.score)}${LOW(own.score)?"":" / 10"}`,W-pad-28,55);if(beatsLine(own)){g.font=`500 15px ${C("--ui")}`;g.fillStyle=C("--soft");g.fillText(beatsLine(own),W-pad-28,78);g.fillStyle=C("--ink")}g.textAlign="left"}
 g.font=`600 25px ${serif}`;let head1=hide?t("读者读到了哪些，漏在哪里","What readers kept, and where they lost it"):stage.querySelector(".lead").textContent;if(g.measureText(head1).width>W-pad*2-56)head1=thread(own);while(g.measureText(head1).width>W-pad*2-56&&head1.length>9)head1=head1.slice(0,-2)+"…";g.fillText(head1,pad+28,106);
 g.translate(pad-o.left,head-o.top);
 const solid=v=>v&&v!=="transparent"&&!/[,/] 0\)$/.test(v);
 const rect=e=>{const q=e.getBoundingClientRect(),y=getComputedStyle(e),bw=parseFloat(y.borderTopWidth)||0;if(!q.width)return;g.beginPath();g.roundRect(q.left+bw/2,q.top+bw/2,q.width-bw,q.height-bw,Math.min(parseFloat(y.borderTopLeftRadius)||0,q.height/2));if(solid(y.backgroundColor)){g.fillStyle=y.backgroundColor;g.fill()}const k=getComputedStyle(e,"::after"),cut=k.borderTopStyle==="dashed",l=cut?k:y;if(bw&&solid(l.borderTopColor)){g.strokeStyle=l.borderTopColor;g.lineWidth=parseFloat(l.borderTopWidth);g.setLineDash(cut||y.borderTopStyle==="dashed"?[5,4]:[]);g.stroke();g.setLineDash([])}};
 R0.querySelectorAll(".map").forEach(m=>{const q=m.getBoundingClientRect();m.querySelectorAll(".wire>path").forEach(p=>{const y=getComputedStyle(p),l=p.getTotalLength(),z=p.getPointAtLength(l),v=p.getPointAtLength(l-3);g.save();g.translate(q.left,q.top);g.strokeStyle=y.stroke;g.lineWidth=parseFloat(y.strokeWidth);g.setLineDash(p.classList.contains("cut")?[5,4]:[]);g.stroke(new Path2D(p.getAttribute("d")));g.translate(z.x,z.y);g.rotate(Math.atan2(z.y-v.y,z.x-v.x));g.fillStyle=y.stroke;g.fill(new Path2D("M-6-3.2 1 0-6 3.2z"));g.restore()})});
 R0.querySelectorAll(".node,.sub,.pill,.whose").forEach(rect);
 const walk=document.createTreeWalker(R0,NodeFilter.SHOW_TEXT),r=document.createRange();
 for(let n;n=walk.nextNode();){const E=n.parentElement;if(E.closest(".fold"))continue;const y=getComputedStyle(E);
  if(hide&&(E.matches(".t,.sub")||E.closest(".edge"))){if(E.closest(".edge"))continue;r.selectNodeContents(n);g.fillStyle=C("--off");g.globalAlpha=.42;for(const q of r.getClientRects()){g.beginPath();g.roundRect(q.left,q.top+q.height*.3,q.width,q.height*.42,3);g.fill()}g.globalAlpha=1;continue}
  if(hide&&E.closest("h3")&&!E.matches(".whose"))continue;
  g.font=`${y.fontWeight} ${y.fontSize} ${y.fontFamily}`;g.fillStyle=y.color;let row=null;const put=()=>{if(row)g.fillText(row.s,row.x,row.y)},at=q=>{const M=g.measureText("国");return{s:"",x:q.left,t:q.top,y:q.top+(q.height-(M.fontBoundingBoxAscent+M.fontBoundingBoxDescent))/2+M.fontBoundingBoxAscent}};
  for(let i=0;i<n.length;i++){r.setStart(n,i);r.setEnd(n,i+1);const q=r.getBoundingClientRect();if(!q.width)continue;if(!row||Math.abs(q.top-row.t)>4){put();row=at(q)}row.s+=n.data[i]}put()}
 if(held){S.lock=held;panel()}return c;
}
/* 量表：在参考论文里的位置 */
const BAND=i=>[t("低于多数","Below most"),t("与多数相当","In line with most"),t("高于多数","Above most")][i];
function scale(marks,big){
 const W=big?540:360,lo=0,x=v=>10+up(v)/10*(W-20),[q1,q3]=X.quart,g=s("svg",{viewBox:`0 0 ${W} ${big?100:84}`,class:"rank",role:"img","aria-label":marks.map(([k,w])=>w+", "+BAND(k.band)).join("; ")});
 g.append(s("rect",{x:x(q1),y:30,width:x(q3)-x(q1),height:26,rx:4,class:"mid"}));X.ref.forEach(v=>g.append(s("line",{x1:x(v),x2:x(v),y1:34,y2:52})));
 g.append(s("line",{x1:x(X.median),x2:x(X.median),y1:27,y2:59,class:"med"}));
 const put=(v,y,w,c,a="middle")=>{const e=s("text",{x:v,y,"text-anchor":a,class:c||""});e.textContent=w;g.append(e);return e};
 /* 两个名字挨得太近时，各往外让 */
 const near=marks.length===2&&Math.abs(x(marks[0][0].raw)-x(marks[1][0].raw))<(big?92:88),left=marks.length===2&&marks[0][0].raw<=marks[1][0].raw;
 marks.forEach(([k,w,c],i)=>{const v=x(k.raw),end=v>W-52;g.append(s("line",{x1:v,x2:v,y1:24,y2:62,class:c}));near?put(v+(i===(left?0:1)?3:-3),16,w,c,i===(left?0:1)?"end":"start"):put(end?W:v<40?0:v,16,w,c,end?"end":v<40?"start":"middle")});
 [0,W/2,W].forEach((v,i)=>put(v,76,BAND(i),"",["start","middle","end"][i]));if(big)[0,2,4,6,8,10].forEach(v=>put(10+v/10*(W-20),96,v));return g}
/* 图文衔接 */
function measure(rows){const at=new Map(),wait=new Set();rows.forEach(r=>r.show.forEach(f=>at.set(f,r.page)));
 return {at,rows:rows.map(r=>{r.show.forEach(f=>wait.delete(f));(S.skip&&!S.back?r.bodyRefs??r.refs:r.refs).forEach(f=>{if(at.get(f)>r.page)wait.add(f)});const prior=r.refs.filter(f=>at.get(f)<r.page),l=(S.back?prior:[...wait]).sort((a,z)=>at.get(a)-at.get(z)||(a[0]===z[0]?a.slice(1)-z.slice(1):a<z?-1:1));return{...r,list:l,value:S.back?Math.max(0,...prior.map(f=>r.page-at.get(f))):l.length}})}}
function chart(m,k,max){
 const n=m.rows.length,H=62,A=44,D=112/Math.max(1,max),x=v=>A+v*D,y=i=>H*i+H/2,W=344,F=222,G=lang==="zh"?50:58,svg=s("svg",{viewBox:`0 0 ${W} ${H*n}`,role:"group"});
 const line=m.rows.map((r,i)=>i?`C${x(m.rows[i-1].value)} ${y(i-1)+H/2} ${x(r.value)} ${y(i)-H/2} ${x(r.value)} ${y(i)}`:`M${x(r.value)} ${y(0)}`).join("");
 const rows=s("g",{}),top=s("g",{}),sel=S.side===k?m.rows.find(r=>r.page===S.page):null,P=k?cur().paper:own;
 m.rows.forEach((r,i)=>{const pick=()=>set({side:k,page:r.page,run:false}),g=s("g",{class:"row",tabindex:0,role:"button","aria-pressed":String(r===sel),"aria-label":`${t(`第 ${r.page} 页`,`Page ${r.page}`)}, ${S.back?t(`最远往回翻 ${r.value} 页`,`back up to ${many(r.value,"page")}`):t(`${r.value} 张图表提到了还没出现`,`${r.value} mentioned but not shown yet`)}`},s("rect",{x:0,y:H*i+3,width:W,height:H-6,rx:7}));
  g.onclick=pick;g.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();pick()}};rows.append(g);
  const no=s("text",{x:14,y:y(i)+5,class:"pt"});no.textContent=r.page;top.append(no);
  r.show.forEach((f,j)=>{const w=r.show.length>2?(W-F)/r.show.length:G,q=s("text",{x:F+j*w,y:y(i)+5,class:"go"+(sel?.list.includes(f)?" want":""),role:"button",tabindex:0});q.textContent=r.show.length>2?f[0]==="F"?t("图","F")+f.slice(1):t("表","T")+f.slice(1):lang==="zh"?fig(f):(f[0]==="F"?"Fig. ":"Table ")+f.slice(1);q.setAttribute("aria-label",fig(f));q.onclick=()=>zoom(P.exhibits.find(e=>e.id===f),k?null:P);q.onkeydown=e=>{if(e.key==="Enter")q.onclick()};top.append(q)})});
 top.append(s("line",{x1:A,x2:A,y1:y(0),y2:y(n-1),class:"axis"}));
 if(sel)sel.list.forEach(f=>{const a=m.rows.indexOf(sel),z=m.rows.findIndex(r=>r.page===m.at.get(f)),j=m.rows[z].show.indexOf(f);if(j===0||!sel.list.includes(m.rows[z].show[0]))top.append(s("path",{class:"arc",d:`M${x(sel.value)+15} ${y(a)}C${F-14} ${y(a)} ${F-44} ${y(z)} ${F-8} ${y(z)}`}))});
 top.append(s("path",{class:"curve",d:line}));if(S.run){const q=s("path",{class:"travel",d:line,pathLength:600});q.onanimationend=()=>{q.remove();if(!stage.querySelector(".travel")){S.run=false;const p=stage.querySelector(".play");if(p)p.textContent=t("重播动画","Replay")}};top.append(q)}
 m.rows.forEach((r,i)=>{top.append(s("circle",{cx:x(r.value),cy:y(i),r:r.value?13:4,class:r.value?"n":""}));if(r.value){const q=s("text",{x:x(r.value),y:y(i)+4.5,"text-anchor":"middle",class:"v"});q.textContent=r.value;top.append(q)}});
 svg.append(rows,top);return svg;
}
/* 图表弹窗：原图、图注、正文在哪提到它 */
function zoom(e,P){const d=$("dlg"),im=h("img");im.src=e.image;im.alt=e.caption;const from=document.activeElement,at=e.refs?.[0];d.className="wide";
 d.replaceChildren(h("h2","",fig(e.id)),im,h("p","quote cap1",e.caption),h("p","soft",cited(e)),h("p","acts",P===own&&at?b("link",t(`看第 ${at} 页正文`,`Go to page ${at}`),()=>{d.close();jump({view:"retell",whole:true});setTimeout(()=>stage.querySelectorAll(".mini button")[[...Object.keys(pages)].map(Number).indexOf(at)]?.click(),60)}):null,b("link",t("关闭","Close"),()=>d.close())));d.onclose=()=>{d.onclose=null;if(from?.isConnected)from.focus?.({preventScroll:true})};d.showModal();d.scrollTop=0}
