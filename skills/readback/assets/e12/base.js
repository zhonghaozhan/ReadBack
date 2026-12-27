"use strict";
const X=JSON.parse(document.getElementById("data").textContent),{own,pages,peers,replay}=X;
const $=i=>document.getElementById(i),list=$("list"),stage=$("stage"),side=$("side"),wires=$("wires"),root=document.documentElement;
const h=(t,c,...k)=>{const n=document.createElement(t);if(c)n.className=c;n.append(...k.filter(x=>x!=null&&x!==""));return n};
const b=(c,t,fn,on)=>{const n=h("button",c,t);n.type="button";n.onclick=fn;if(on!==undefined)n.setAttribute("aria-pressed",String(!!on));return n};
const s=(t,a,...k)=>{const n=document.createElementNS("http://www.w3.org/2000/svg",t);for(const i in a)n.setAttribute(i,a[i]);n.append(...k);return n};
for(const n of [list,stage,side]){const f=n.replaceChildren.bind(n);n.replaceChildren=(...k)=>f(...k.filter(x=>x!=null&&x!==""))}
/* 语言：读者上次选的 > 报告指定的 > 浏览器 > 英文。切换只换文字，不动数据 */
const kept=k=>{try{return localStorage.getItem("readback-"+k)}catch{return null}},keep=(k,v)=>{try{localStorage.setItem("readback-"+k,v)}catch{}};
let lang=[X.meta.lang,X.meta.conversationLanguage,kept("lang"),(navigator.language||"").slice(0,2)].find(v=>v==="zh"||v==="en")||"en";
const t=(z,e)=>lang==="zh"?z:e,L=x=>x==null?"":typeof x==="string"?x:x[lang]??"",lc=x=>lang==="zh"?x:x.charAt(0).toLowerCase()+x.slice(1);
const join=a=>lang==="zh"?a.join("、"):a.length<2?a.join(""):a.slice(0,-1).join(", ")+" and "+a.at(-1);
const nth=i=>t(`第 ${i+1} 遍`,`Reading ${i+1}`),pageNo=p=>t(`第 ${p} 页`,`page ${p}`),many=(n,w)=>`${n} ${w}${n===1?"":"s"}`;
const fig=id=>(id[0]==="F"?t("图 ","Figure "):t("表 ","Table "))+id.slice(1),figS=id=>(id[0]==="F"?t("图 ","Fig. "):t("表 ","Table "))+id.slice(1);
const V=[["home","总览","Overview"],["retell","读者复述","Retellings"],["five","五个问题","Questions"],["claims","主张与图表","Claims & figures"],["peers","同类论文","Comparison"],["replay","改后重读","After edits"]];
const S={view:"home",unit:null,read:null,zh:null,q:"Q1",qfull:false,claim:"C1",mode:"visual",figure:null,claimPage:false,back:false,pv:"sum",fa:0,fz:null,skip:false,run:false,sub:false,more:{},rd:null,lock:null,ch:0,ba:"after",rv:"wear",whole:false,side:0,page:null,peer:X.focus,ru:null,hit:0,big:false,fb:{},rows:false,seg:null,cell:null,five:false,unfold:{}};
const cur=()=>peers.find(p=>p.id===S.peer&&p.paper)||null,peerName=()=>cur()?L(cur().paper.short):"",inZh=()=>S.zh??lang==="zh";
const set=(o,keep)=>{Object.assign(S,o);draw(keep)};
const seg=(opts,now,fn)=>h("div","seg",...opts.map(([k,x])=>b("",x,()=>fn(k),k===now)));
const item=(x,sub,on,fn)=>{const n=b("item",x,()=>{fn();if(innerWidth<=900)stage.scrollIntoView({behavior:calm?"auto":"smooth"})},on);if(sub)n.append(h("small","",sub));return n};
const group=(x,items,n=items.length)=>items.length?h("div","group",h("h3","",x+" "+n),...items):null;
const marked=(text,q)=>{const p=h("p","quote"),i=q?text.indexOf(q):-1;if(i<0)p.append(text);else p.append(text.slice(0,i),h("mark","",q),text.slice(i+q.length));return p};
const fold=(x,...k)=>h("details","",h("summary","",x),...k);
const calm=matchMedia("(prefers-reduced-motion:reduce)").matches,flat=()=>innerWidth>=1240;
/* 计分单元：全站只读 score 对象，不另算 */
/* 分数按 0.5 一档显示，分段和比较都用未取整的原始分 */
const scaled=X.meta.scale==="stretch-1";
const up=r=>scaled?(r<=5?r*.5:r*1.5-5):r,rate=z=>Math.round(100*z.got/z.of)+"%",RB=()=>t("ReadBack 评分","ReadBack Score"),shown=z=>z.scale==="stretch-1"?z.shown:z.raw;
const fluctuation=()=>t("用同一份贡献清单重读，分数通常相差半分左右，偶尔到 1.5 分。","Rereading with the same list of contributions usually moves the score by about half a point, occasionally by 1.5.");
/* 显示分低于 3 的不拿数字和百分比当标题，写“靠后”。数字留在评分依据里；改后重读的两版照常显示数字 */
const LOW=z=>!!z&&z.mark<3,num=z=>z?z.mark.toFixed(1):"—",half=z=>LOW(z)?t("靠后","Lower range"):num(z),inline=z=>LOW(z)?t("靠后","in the lower range"):num(z),outOf=(z,sep="")=>LOW(z)?"":"/ 10"+sep,MATE=()=>t("对照论文","Comparison paper"),ME=()=>t("你的论文","Your paper");
/* 超过多少参考论文：数字由生成报告时按原始分算好，这里只管说 */
const beatsLine=P=>LOW(P?.score)?"":beatsRaw(P),beatsRaw=P=>P?.beats==null||!P.score?"":P.beats<1?t("处在参考论文的最低一档","Among the lowest of the reference papers"):t(`超过 ${P.beats}% 的参考论文`,`Higher than ${P.beats}% of reference papers`);
const beatsP=P=>beatsLine(P)?h("p","beats",beatsLine(P)):null;
/* 完整题目配一个小标签；正文、按钮和图例里用短名 */
const who=(P,F)=>h("h3","ttl",h("small","whose",F?MATE():ME()),h("span","",P.title||F?.title||""));
const SEC=x=>x==="Abstract"?t("摘要","abstract"):x==="Introduction"?t("引言","introduction"):x==="Conclusion"?t("结论","conclusion"):x==="Title"?t("题目","title"):/^[FT]\d+$/.test(x)?t(fig(x)+"图注",fig(x)+" caption"):/^Page \d+$/.test(x)?t("正文","body text"):x||"";
/* 还没有对照论文时，总览和对照页说同一句话 */
const moreCalls=()=>own.full?.length?85:34;
const offer=()=>h("div","gap2 offer",h("p","soft",t(`想和投稿会议里足够相近的录用论文比一比？最多三篇：最多再读三篇，多 ${moreCalls()} 次模型调用，${own.full?.length?"大约十分钟":"几分钟"}；相近的不足三篇就少读，一篇都没有会直接告诉你。`,`Want to compare with accepted papers from your venue that are close to yours? Up to three are read: at most three more papers, ${moreCalls()} more model calls and ${own.full?.length?"about ten minutes":"a few more minutes"}. Fewer are read when fewer are close, and you are told when none is.`)),ask(t("用 ReadBack 读投稿会议里足够相近的录用论文（最多三篇），和我的论文对照。我投的会议是：","Use ReadBack to read the accepted papers from my venue that are close to mine, up to three, and compare them with mine. My venue is: ")));
const count=u=>{const g={clear:0,near:0,none:0,error:0,unknown:0};u.reads.forEach(r=>g[r.s]++);return g};
const bucket=u=>{const g=count(u);return g.unknown?"unknown":g.clear>1?"clear":g.none+g.error>1?"none":"near"};
/* 得 0 分有两种：没提到，或者说反了。g 里有说反的，就照实说 */
const zeroG=U=>U.reduce((a,u)=>{const g=count(u);a.none+=g.none;a.error+=g.error;return a},{none:0,error:0});
const WORD=(k,g)=>k==="none"&&g?.error?(g.none?t("没读到或说反了","Missed or reversed"):t("说反了","Reversed")):({clear:t("读到了","Conveyed"),near:t("读到一部分","Partial"),none:t("没读到","Missed"),unknown:t("需复核","Needs review"),neutral:t("不计分","Not scored")})[k];
const LEVEL=k=>({full:t("主旨传达","Main idea"),part:t("部分传达","Partial"),none:t("未传达","Absent"),reversed:t("说反了","Reversed"),unknown:t("需复核","Needs review")})[k],CREDIT={full:"1",part:"½",none:"0",reversed:"0",unknown:"?"};
const tally=u=>{const g=count(u),w={unknown:t("判定未确认","need judgment review"),clear:t("说出了主要意思","gave the main idea"),near:t("只说到一部分","gave part of it"),none:t("没提到","left it out"),error:t("说反了","got it backwards")},e=Object.keys(w).filter(k=>g[k]);
 if(lang==="zh")return e.length===1?`三遍都${w[e[0]]}。`:e.map(k=>"零一两三"[g[k]]+"遍"+w[k]).join("，")+"。";
 return e.length===1?`All three readings ${w[e[0]]}.`:e.map((k,i)=>`${["","One reading","Two readings"][g[k]].replace(/^./,c=>i?c.toLowerCase():c)} ${w[k]}`).join(", ")+"."};
const rootOf=(P,u)=>u&&(u.up||u.base)?rootOf(P,unitOf(P,u.up||u.base)):u?.id;
const tops=P=>P.units.filter(u=>!u.up&&!u.base&&u.role==="contribution"),under=(P,id)=>P.units.filter(u=>u.id!==id&&rootOf(P,u)===id),kids=(P,id)=>under(P,id),unitOf=(P,id)=>P.units.find(u=>u.id===id);
const flatMap=P=>(P.map||[]).flat(),kindOf=(P,id)=>{const u=unitOf(P,id),n=flatMap(P).find(m=>m.c===(u?.up||id));return n?L(n.kind):""};
const best=u=>{const i=u.reads.findIndex(r=>r.q);return i<0?0:i};
const verdict=r=>h("div","why",h("b","",{unknown:t("判定需要复核。","Judgment needs review."),clear:t("说出了主要意思。","Gave the main idea."),near:t("只说到一部分。","Gave part of it."),none:t("没提到。","Left out."),error:t("说反了，记 0。","Got it backwards, counted as 0.")}[r.s]),lang==="zh"?"":" ",L(r.why),r.via?.length?h("small","",t("读者没直接说这条，但说到了和它直接相关的一条，所以算一部分。","Readers did not state this directly, but they stated a closely related point, so it counts in part.")):null,L(r.cond)?h("span","cond",t("漏掉了会改变结论的条件：","Missing condition that changes the claim: ")+L(r.cond)):null,r.q&&r.shared?.length?h("span","cond",t("待核对：这句话同时支持","To check: this sentence also supports ")+(r.sharedNames||[]).map(x=>t("“","“")+L(x)+"”").join(t("、",", "))+t("。",".")):null,evidenceNote(r));
const feedback=k=>h("div","fb",t("判得对吗？","Is this right?"),...[["yes",t("对","Yes")],["no",t("不对","No")],["unsure",t("说不准","Not sure")]].map(([v,x])=>b("link",(S.fb[k]===v?"✓ ":"")+x,()=>{S.fb[k]=v;draw(true)})));
const passSwitch=(now,key,to=set)=>h("div","tabs",seg([0,1,2].map(i=>[i,nth(i)]),now,k=>to({[key]:k},true)),b("link",inZh()?t("看英文原话","English"):t("看中文","Chinese"),()=>to({zh:!inZh()},true)));
/* 没有数据的地方：说清楚缺什么、怎么补 */
const empty=(title,why,say)=>h("div","none-yet",h("h2","",title),why?h("p","soft",why):null,say?ask(say):null);
const ask=say=>{const c=b("link",t("复制","Copy"),async()=>{try{await navigator.clipboard.writeText(say);c.textContent=t("复制好了","Copied")}catch{getSelection().selectAllChildren(q);c.textContent=t("已选中，请手动复制","Selected, copy it manually")}}),q=h("code","",say);return h("p","ask",h("span","soft",t("对 ReadBack 说","Tell ReadBack")),q,c)};
/* 论文阅读器：三个视图共用 */
let hits=[];
const boxes=(g,p)=>(g?.[p]||[]).flat();
const ink=(el,bs,cls)=>bs.forEach(x=>{const i=h("i",cls);i.style.cssText=`left:${x[0]-.3}%;top:${x[1]-.05}%;width:${x[2]-x[0]+.6}%;height:${x[3]-x[1]+.1}%`;el.append(i)});
/* g 是直接讲到的位置：全亮、计数、可逐处跳。more 是相关细节：浅一档，不计数不跳 */
function paper(g,keep,spots,more){
 if(!Object.keys(pages).length){stage.replaceChildren(empty(t("没有原页图片","No page images"),t("重新准备一次 PDF 就能看到。","Prepare the PDF again to see them.")));return}
 hits=Object.keys(g||{}).flatMap(p=>g[p].map(x=>[+p,x[0][1],x[0][0]]));
 /* 没有在全文里找过位置时，只放第一页和标出来的页，免得看上去像是找过了 */
 const all=own.searched!==null||S.whole,last=Math.max(all?X.mainEnd:1,...hits.map(x=>x[0]),...Object.keys(more||{}).map(Number));
 const mini=h("div","mini"),scroll=h("div","scroll"+(S.big?" big":""));
 const pageKeys=Object.keys(pages).map(Number).filter(p=>p<=last).sort((a,z)=>a-z);
 for(const p of pageKeys){
  const m=b(boxes(g,p).length?"has":"","",()=>go(hits.findIndex(x=>x[0]===p),p));m.setAttribute("aria-label",t(`第 ${p} 页`,`Page ${p}`)+(boxes(g,p).length?t("，写了这一条",", this point is here"):""));
  const a=h("img");a.src=pages[p];a.alt="";m.append(a);ink(m,boxes(more,p),"more");ink(m,boxes(g,p));mini.append(m);
  const sh=h("div","sheet"),im=h("img");im.src=pages[p];im.alt=t(`论文第 ${p} 页`,`Paper, page ${p}`);sh.append(im);ink(sh,boxes(more,p),"more");ink(sh,boxes(g,p));scroll.append(sh);
 }
 const label=h("span"),up=b("",t("上一处","Previous"),()=>go(S.hit-1)),down=b("",t("下一处","Next"),()=>go(S.hit+1));
 const go=(i,p)=>{if(i>=0&&i<hits.length)S.hit=i;const z=i>=0&&hits[i]?hits[i]:[p||pageKeys[0],0],el=scroll.children[pageKeys.indexOf(z[0])];if(!el)return;
  scroll.scrollTo({top:el.offsetTop+el.offsetHeight*z[1]/100-(i>=0&&hits[i]?scroll.clientHeight*.32:12),left:S.big&&hits[i]?el.offsetWidth*z[2]/100-40:0,behavior:go.ready&&!calm?"smooth":"auto"});go.ready=true;sync()};
 const sync=()=>{const at=spots?.length===hits.length?SEC(spots[S.hit]):"";label.textContent=hits.length?t(`第 ${S.hit+1} 处，共 ${hits.length} 处`,`${S.hit+1} of ${hits.length}`)+(at?t("，",", ")+at:""):t("原文里没有定位到","Not located in the paper");up.disabled=S.hit<1;down.disabled=S.hit>=hits.length-1};
 scroll.onscroll=()=>{const y=scroll.scrollTop+scroll.clientHeight*.4;[...scroll.children].forEach((c,i)=>mini.children[i].classList.toggle("now",y>=c.offsetTop&&y<c.offsetTop+c.offsetHeight+20))};
 const dock=h("div","dock",label,up,down,b("",S.big?t("缩小","Zoom out"):t("放大","Zoom in"),()=>{S.big=!S.big;draw(true)}),own.searched===null&&(S.whole||X.mainEnd>last)?b("",S.whole?t("只看标出的页","Marked pages only"):t("看全文","Whole paper"),()=>{S.whole=!S.whole;draw(true)}):null);
 stage.replaceChildren(h("div","reader",mini,scroll),dock);
 if(!keep)S.hit=0;S.hit=Math.min(S.hit,Math.max(0,hits.length-1));go(hits.length?S.hit:-1,pageKeys[0]);
}
const jump=o=>{S.read=null;S.hit=0;S.lock=null;Object.assign(S,o);history.pushState(null,"","#"+S.view);draw();if(innerWidth<=900)scrollTo(0,0)};
