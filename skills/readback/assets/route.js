// Keep the selected page and filters when the report language changes.
const routeSelections=new WeakMap();
function drawRoute(parent,paper,peer){
 const root=make("section","route");
 parent.append(root);
 const sources=[paper,peer].filter(x=>x?.spine?.pages?.length);
 if(!sources.length){
  root.append(make("p","sub",t("No page inventory was saved for this report.","这份报告没有保存逐页记录。")));
  return;
 }
 const paired=sources.length===2, own=x=>x===paper;
 const name=x=>own(x)?t("Your paper","本稿"):t("Reference","校准论文");
 const section=s=>zh?s:s.replace(/[㐀-鿿]+/g,x=>({
  "摘要":"Abstract","引言":"Introduction","背景":"Background","相关工作":"Related work","方法":"Methods","实验":"Experiments",
  "结果":"Results","讨论":"Discussion","结论":"Conclusion","局限":"Limitations","致谢":"Acknowledgments","正文":"Body"
 })[x]||x);
 const exhibit=id=>zh?(id[0]==="F"?"图":"表")+id.slice(1):id;
 const q=routeSelections.get(sources[0])||{back:false,skip:false,flow:false,side:0,page:null};
 routeSelections.set(sources[0],q);
 if(!sources.includes(q.source)){q.side=0;q.source=sources[0];q.page=null}
 function measure(x,skip){
  const pages=x.spine.pages,position=new Map(),mentioned=new Set(),pending=new Set();
  for(const p of pages){
   p.show.forEach(id=>position.set(id,p.page));
   p.refs.forEach(id=>mentioned.add(id));
  }
  const rows=pages.map(p=>{
   p.show.forEach(id=>pending.delete(id));
   for(const id of (skip?p.bodyRefs??p.refs:p.refs))if(position.get(id)>p.page)pending.add(id);
   const ids=q.back?p.refs.filter(id=>position.get(id)<p.page):[...pending];
   const value=q.back?Math.max(0,...ids.map(id=>p.page-position.get(id))):ids.length;
   return {...p,section:section(p.section||"正文"),ids,value};
  });
  return {rows,position,mentioned,peak:Math.max(...rows.map(r=>r.value))};
 }
 const svgNode=(tag,attrs)=>{
  const n=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
  return n;
 };
 const measureText=k=>q.back?t(k+(k===1?" page back":" pages back"),"回看 "+k+" 页"):t(k+" pending","待看 "+k+" 张");
 const legend=()=>q.back?t("The number on each page is the farthest jump back to a cited figure or table.","每一页的数字表示读者最远要往回翻几页，才能看到这页引用的图表。"):t("The number on each page counts figures and tables mentioned so far that are still to come.","每一页的数字表示读到这里，已提及但还没出现的图表有几张。");
 function graph(x,r,i,scale){
  const box=make("section","route-track"+(own(x)?"":" route-peer"));
  const h=make("h2","",name(x));
  h.append(make("span","",q.back?t("Max. "+r.peak+(r.peak===1?" page":" pages"),"最远 "+r.peak+" 页"):t("Peak "+r.peak,"最多 "+r.peak+" 张")));
  const title=make("p","route-caption",x.title);title.title=x.title;
  box.append(h,title);
  const area=make("div","route-area"),height=r.rows.length*44;
  const svg=svgNode("svg",{viewBox:"0 0 100 "+height,preserveAspectRatio:"none","aria-hidden":"true",class:"route-line"});
  const coord=n=>18+64*n/scale;
  let d="";
  area.append(svg);
  for(const [j,p] of r.rows.entries()){
   const cx=coord(p.value),cy=j*44+22;
   d+=j?" C"+coord(r.rows[j-1].value)+" "+(cy-22)+" "+cx+" "+(cy-22)+" "+cx+" "+cy:"M"+cx+" "+cy;
   const row=button("route-row","",()=>select(i,p.page));
   row.dataset.page=p.page;
   row.setAttribute("aria-controls","rb-route-detail");
   const desc=[name(x),pageName(p.page),p.section,measureText(p.value),...p.show.map(exhibit)].join(" · ");
   row.title=desc;row.setAttribute("aria-label",desc);
   const dot=svgNode("svg",{class:"route-node","aria-hidden":"true"});
   dot.append(svgNode("circle",{cx:cx+"%",cy:22,r:p.value?(p.value>=100?15:12):4}));
   if(p.value){
    const n=svgNode("text",{x:cx+"%",y:26,"text-anchor":"middle"});
    n.textContent=p.value;dot.append(n);
   }
   const badges=make("span","route-badges");
   for(const id of p.show.slice(0,2)){
    const mark=p.refs.includes(id)?"":r.mentioned.has(id)?" away":" missing";
    badges.append(make("span","route-tile"+mark,exhibit(id)));
   }
   if(p.show.length>2)badges.append(make("span","route-more","+"+(p.show.length-2)));
   row.append(make("span","route-index",String(p.page).padStart(2,"0")),dot,make("span","route-section",p.section),badges);
   area.append(row);
  }
  svg.append(svgNode("path",{class:"route-axis",d:"M18 22V"+(height-22)}),svgNode("path",{d}));
  if(q.flow)svg.append(svgNode("path",{class:"route-flow",d,pathLength:100}));
  box.append(area);
  return box;
 }
 const tracks=make("div",paired?"route-grid duo":"route-grid");
 const tray=make("article","route-detail");
 tray.id="rb-route-detail";tray.tabIndex=-1;
 let series;
 function select(i,page,focus=true){
  q.side=i;q.source=sources[i];q.page=page;
  const r=series[i],j=r.rows.findIndex(p=>p.page===page),p=r.rows[j],x=q.source;
  for(const [k,track] of [...tracks.children].entries()){
   for(const b of track.querySelectorAll(".route-row"))b.setAttribute("aria-pressed",String(i===k&&Number(b.dataset.page)===page));
  }
  const h=make("h3","",name(x)+" · "+pageName(page));
  const line=make("div","route-head"),move=make("div","route-move");
  for(const delta of [-1,1]){
   const next=r.rows[j+delta],b=button("route-chip",delta<0?"←":"→",()=>select(i,next.page));
   b.disabled=!next;b.title=delta<0?t("Previous page","上一页"):t("Next page","下一页");b.setAttribute("aria-label",b.title);
   move.append(b);
  }
  h.id="rb-route-page";tray.setAttribute("aria-labelledby",h.id);
  line.append(h,move);
  tray.replaceChildren(line,make("p","route-meta",p.section+" · "+measureText(p.value)));
  function list(label,ids,here=false){
   const group=make("div","route-list");
   group.append(make("span","route-tag",label));
   if(!ids.length)group.append(make("span","route-none",t("None","无")));
   for(const id of ids){
    const dest=r.position.get(id),img=x.exhibits?.find(e=>e.id===id);
    if(here&&img){
     const open=button("route-chip",exhibit(id)+" ↗",()=>showExhibit(x,id));
     open.setAttribute("aria-label",t("View ","查看")+exhibit(id));open.setAttribute("aria-haspopup","dialog");group.append(open);
    }
    else if(here||dest==null)group.append(make("span","",exhibit(id)+(here?"":t(" · not located"," · 未定位"))));
    else group.append(button("route-chip",exhibit(id)+" · p."+dest,()=>select(i,dest)));
   }
   tray.append(group);
  }
  list(t("On this page","本页图表"),p.show,true);
  list(t("Cited here","本页引用"),p.refs);
  list(q.back?t("Earlier figures & tables","回看图表"):t("Still to come","仍在等候"),p.ids);
  if(!q.back&&q.skip&&p.introRefs?.length)tray.append(make("p","route-meta",t("Introduction references remain listed but do not add to the pending count.","此处仍列出引言中的引用，待看数已排除引言预告。")));
  const returnTo=button("route-return",t("↑ Back to page "+page+" on the chart","↑ 返回图中第 "+page+" 页"),()=>{
   const node=tracks.querySelector('.route-row[aria-pressed="true"]');
   node.focus({preventScroll:true});node.scrollIntoView({block:"center"});
  });
  tray.append(returnTo);
  if(focus){tray.focus({preventScroll:true});tray.scrollIntoView({block:"nearest"})}
 }
 const tools=make("div","route-tools"),mode=make("div","route-mode");
 const ahead=button("",t("Forward","前引"),()=>{q.back=false;q.page=null;refresh()},"route-ahead");
 const back=button("",t("Look back","回看"),()=>{q.back=true;q.page=null;refresh()},"route-back");
 const skip=button("route-toggle","",()=>{q.skip=!q.skip;refresh()},"route-skip");
 const flow=button("route-toggle","",()=>{q.flow=!q.flow;refresh()},"route-flow");
 mode.append(ahead,back);tools.append(mode,skip,flow);
 const help=make("p","route-help");
 root.append(tools,help,tracks);
 if(!paper?.spine?.pages?.length)root.append(make("p","route-meta",t("No page inventory is available for your paper.","本稿没有可用的逐页记录。")));
 if(peer&&!peer.spine?.pages?.length)root.append(make("p","route-meta",t("No page inventory is available for the reference.","校准论文没有可用的逐页记录。")));
 root.append(make("p","route-meta route-key",(paired?t("Both plots use the same scale. ","两图同刻度。"):"")+t("Open dots mean zero. Select any page to inspect its references.","空心点表示零。点任一页查看引用。")),tray);
 const notes=fold(root,t("How to read this chart","怎样看这张脊椎图？"));
 notes.append(make("p","sub",t("The chart follows PDF pages in the main text. A dashed label marks an exhibit cited only on another page. A rust label means no numbered citation was found in the main text.","按 PDF 主文页码排列。虚框表示仅在别页引用，红框表示主文未识别到编号引用。")),
  make("p","sub",t("Forward counts each upcoming exhibit once until it appears. Ignoring introduction previews keeps the same scale. Look back measures page distance. Extraction can miss references. Neither measure affects the score.","前引对待看图表去重，直到图表出现。关闭引言预告保留原刻度。回看按页差计算。自动提取可能漏掉引用，两项都不参与计分。")));
 function refresh(){
  for(const [b,pressed] of [[ahead,!q.back],[back,q.back],[skip,q.skip],[flow,q.flow]])b.setAttribute("aria-pressed",String(pressed));
  skip.hidden=q.back;
  skip.textContent=(q.skip?"✓ ":"")+t("Ignore intro previews","不计引言预告");
  flow.textContent=q.flow?t("Pause flow","暂停流动"):t("Show flow ↓","显示流动 ↓");
  help.textContent=legend();
  const raw=sources.map(x=>measure(x,false));
  const scale=Math.max(1,...raw.map(r=>r.peak));
  series=q.back||!q.skip?raw:sources.map(x=>measure(x,true));
  tracks.replaceChildren(...sources.map((x,i)=>graph(x,series[i],i,scale)));
  const r=series[q.side];
  const active=r.rows.find(p=>p.page===q.page)||r.rows.find(p=>p.value===r.peak);
  select(q.side,active.page,false);
 }
 refresh();
}
