// One node per evidence check. The two papers have independent checklists.
const claimPathState=new WeakMap();
function drawClaimPaths(parent,paper,peer,initialMode){
 const sources=[paper,peer].filter(x=>x?.claims?.length);
 const root=make("section","claim-paths");parent.append(root);
 if(!sources.length){
  root.append(make("p","sub",t("No figure-backed claims were checked in this report. A Full read adds these checks.","这份报告没有核对图表主张。运行完整版可生成这些记录。")));
  return;
 }
 const modeNames={full:t("Full text","全文"),quick:t("Skim","速读"),visual:t("Exhibits","只看图表")};
 const states={complete:t("Complete","完整"),partial:t("Partial","部分"),omitted:t("Omitted","未提"),error:t("Misread","误读"),unknown:t("Unknown","待核实")};
 const role=x=>x===paper?t("Your paper","本稿"):t("Reference","校准论文");
 const readable=id=>zh?(id[0]==="F"?"图":"表")+id.slice(1):id;
 const label=c=>zh?c.label||c.source:c.source||c.label;
 const state=claimPathState.get(sources[0])||{gaps:false,flow:false};
 claimPathState.set(sources[0],state);
 if(initialMode!==state.start||!state.mode){state.start=initialMode;state.mode=modeNames[initialMode]?initialMode:"full"}
 if(!sources.includes(state.source)){state.source=null;state.claim=null}
 const status=(c,m=state.mode)=>c.checks?.[m]?.status||"unknown";
 const tools=make("div","claim-tools"),intro=make("p","claim-intro"),pair=make("div","claim-pair"+(sources.length<2?" solo":""));
 const detail=make("article","claim-detail");detail.id="rb-claim-detail";detail.tabIndex=-1;
 const modes=()=>{
  const m=make("div","claim-modes");
  for(const [key,txt] of Object.entries(modeNames)){
   const b=button("",txt,()=>{
    state.mode=key;
    draw();
    if(m!==mainModes){
     detail.querySelector('.claim-modes [aria-pressed="true"]').focus({preventScroll:true});
     detail.scrollIntoView({block:"nearest"});
    }
   });
   b.dataset.mode=key;b.setAttribute("aria-pressed",String(key===state.mode));m.append(b);
  }
  return m;
 };
 const mainModes=modes();
 const gaps=button("claim-opt","",()=>{state.gaps=!state.gaps;draw()},"claim-gaps");
 const flow=button("claim-opt","",()=>{state.flow=!state.flow;draw()},"claim-flow");
 tools.append(mainModes,gaps,flow);
 root.append(tools,intro);
 if(peer&&!peer.claims?.length)root.append(make("p","claim-caption",t("The reference has no saved Full checks.","校准论文没有保存完整版的主张核对记录。")));
 if(!paper?.claims?.length)root.append(make("p","claim-caption",t("Your paper has no saved Full checks.","本稿没有保存完整版的主张核对记录。")));
 root.append(pair,make("p","claim-caption",t("Each branch follows a checklist. Dashed links mark incomplete retellings. Select a node to inspect the evidence.","每条分支连接一项主张。虚线表示复述不完整。点节点核对原文、复述和图表。")),detail);
 const inspect=(x,c,focus)=>{
  state.source=x;state.claim=c;
  const cols=[...pair.children];
  for(const [i,col] of cols.entries()){
   for(const n of col.querySelectorAll(".claim-node"))n.setAttribute("aria-pressed",String(sources[i]===x&&n.dataset.claim===c.id));
  }
  const obs=c.checks?.[state.mode],s=status(c);
  detail.hidden=false;
  const title=make("h3","",role(x)+" · "+c.id+" · "+pageName(c.page));
  title.id="rb-claim-selected";detail.setAttribute("aria-labelledby",title.id);
  const head=make("div","claim-head");
  head.append(title,modes());
  detail.replaceChildren(head);
  const text=make("div","claim-text"),response=make("div","claim-text");
  text.append(make("h3","",t("Source passage","原文")));
  if(c.label&&zh)text.append(make("p","",c.label));
  if(c.source)text.append(make("blockquote","",c.source));
  const exhibits=make("div","claim-crops");
  for(const id of c.exhibits||[]){
   const img=x.exhibits?.find(e=>e.id===id);
   if(!img?.image){exhibits.append(make("span","claim-caption",readable(id)));continue}
   const b=button("claim-opt",readable(id)+" · p."+img.page+" ↗",()=>showExhibit(x,id));
   b.setAttribute("aria-haspopup","dialog");b.title=img.caption||readable(id);exhibits.append(b);
  }
  text.append(exhibits);
  response.append(make("h3",s==="complete"?"ok":"miss",modeNames[state.mode]+" · "+(states[s]||states.unknown)));
  if(obs?.quote)response.append(make("blockquote","",obs.quote));
  else response.append(make("p","claim-caption",t("No quotation recorded.","没有对应的复述引文。")));
  if(obs?.reason)response.append(make("p","",obs.reason));
  if(obs?.suggestion)response.append(make("h3","",t("Revision to consider","可考虑的修改")),make("p","",obs.suggestion));
  const sections=make("div","claim-sections");sections.append(text,response);detail.append(sections);
  detail.append(button("claim-home",t("↑ Back to selected claim","↑ 返回选中的主张"),()=>{
   const target=pair.querySelector('.claim-node[aria-pressed="true"]');
   target.focus({preventScroll:true});target.scrollIntoView({block:"center"});
  }));
  if(focus){detail.focus({preventScroll:true});detail.scrollIntoView({block:"start"})}
 };
 function graph(x){
  const box=make("section","claim-track"+(x===paper?"":" peer"));
  const h=make("h2","claim-head",role(x));
  const complete=x.claims.filter(c=>status(c)==="complete").length;
  h.append(make("span","",t("Complete ","完整 ")+complete+"/"+x.claims.length));
  const title=make("p","claim-name",x.shortTitle||x.title);title.title=x.title;
  box.append(h,title);
  // Exhibit position is the saved PDF page, then extraction order on that page.
  const visual=state.mode==="visual";
  const order=[...(x.exhibits||[])].sort((a,b)=>a.page-b.page);
  const rows=x.claims.map(c=>{
   const index=order.findIndex(e=>c.exhibits?.includes(e.id));
   return {c,key:visual?(index<0?Infinity:index):c.page};
  }).sort((a,b)=>a.key-b.key);
  const groups=new Map();
  for(const {c,key} of rows){
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push(c);
  }
  for(const [key,items] of groups){
   const group=make("section","claim-branch");
   const mark=visual?order[key]?readable(order[key].id)+" · p."+order[key].page:t("Exhibit not located","未定位图表"):pageName(key);
   group.append(make("h3","",mark));
   const leaves=make("div","claim-leaves");
   for(const c of items){
    const s=status(c),complete=s==="complete",desc=states[s]||states.unknown;
    const b=button("claim-node"+(complete?"":" gap"),"",()=>inspect(x,c,true));
    b.title=label(c);b.dataset.claim=c.id;b.setAttribute("aria-controls",detail.id);
    b.setAttribute("aria-pressed","false");b.setAttribute("aria-label",[role(x),mark,c.id,desc,label(c)].join(" · "));
    const info=make("span","claim-meta");
    info.append(make("b","",c.id),make("span","",(complete?"✓ ":s==="error"?"! ":"")+desc));
    const copy=make("span","claim-copy",label(c));
    b.append(make("span","claim-rail"),info,copy);
    leaves.append(b);
   }
   group.append(leaves);box.append(group);
  }
  return box;
 }
 function draw(){
  for(const b of mainModes.children)b.setAttribute("aria-pressed",String(b.dataset.mode===state.mode));
  gaps.setAttribute("aria-pressed",String(state.gaps));flow.setAttribute("aria-pressed",String(state.flow));
  gaps.textContent=state.gaps?t("Show all","显示全部"):t("Highlight gaps","突出缺口");
  flow.textContent=state.flow?t("Pause flow","暂停流动"):t("Show flow ↓","显示流动 ↓");
  intro.textContent=(state.mode==="visual"?t("Ordered by the first supporting figure or table in the paper. ","按最先出现的关联图表排序。"):t("Ordered by the page of each source passage. ","按正文原句所在页排序。"))+
   t("Switch reading modes to follow the same claims. Each paper has its own checklist.","切换读法可追踪同一组主张。两篇论文各用自己的清单。");
  pair.classList.toggle("gaps",state.gaps);pair.classList.toggle("flow",state.flow);
  pair.replaceChildren(...sources.map(graph));
  if(state.claim)inspect(state.source,state.claim,false);
  else detail.hidden=true;
 }
 draw();
}
