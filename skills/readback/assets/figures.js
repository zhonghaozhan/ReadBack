// Each side keeps its own selection. Switching languages reuses the same source.
const figureChoices=new WeakMap();
function drawFigures(parent,paper,peer){
 const exhibits=p=>p?.exhibits||[];
 const paired=exhibits(peer).length>0;
 if(!paired&&!exhibits(paper).length){
  parent.append(make("p","figGuide",t("No figures or tables are saved in this report.","这份报告没有保存图表。")));
  return;
 }
 const role=i=>i?t("Reference","校准论文"):t("Your paper","本稿");
 const name=x=>(x.id.startsWith("F")?t("Figure ","图 "):t("Table ","表 "))+x.id.slice(1);
 const page=x=>t("p. "+x.page,"第 "+x.page+" 页");
 const labels={visual:t("Exhibits only","只看图表"),quick:t("Skim","速读"),full:t("Full text","全文")};
 const states={
  complete:t("Complete","完整"),partial:t("Partial","部分"),omitted:t("Omitted","未提"),
  error:t("Misread","误读"),unknown:t("Unknown","待核实")
 };
 const tip=paired?t("Choose each side independently. Select an image to enlarge it.",
                   "两侧可分别切换图表，点图放大。")
                 :peer?t("This reference has no saved exhibits. You can still inspect your own.",
                          "所选校准论文没有随报告保存图表，可单独查看本稿。")
                      :t("Select an image to inspect the original crop.","点图放大，核对速读时的原始截图。");
 parent.append(make("p","figGuide",tip));
 const grid=make("div","figGrid"+(paired?"":" figSolo"));
 parent.append(grid);

 // A single figure can support several checks. Each status belongs to a
 // claim under one reading condition, never to a figure in isolation.
 function diagnostics(body,p,x){
  const links=(p.claims||p.checklist||[]).filter(c=>c.exhibits?.includes(x.id));
  if(!links.length){
   if(p.claims?.length||p.checklist?.length)body.append(make("p","figMeta",t("No claim in this checklist points to this exhibit.","本次核对的主张中没有关联这张图表的条目。")));
   return;
  }
  body.append(make("h3","figSub",t("Claims linked to this exhibit","这张图表支撑的主张")));
  for(const c of links){
   const claim=make("section","figClaim");
   claim.append(make("p","figLabel",c.label));
   const checks=make("div","figChecks");
   for(const [mode,word] of Object.entries(labels)){
    const obs=c.checks?.[mode], result=obs?.status||c.status?.[mode];
    const col=make("div","figCheck");
    col.append(make("span","figMeta",word),make("b",result==="complete"?"ok":result==="error"?"miss":"",states[result]||"—"));
    checks.append(col);
   }
   claim.append(checks);
   if(c.source||c.checks){
    const inspector=fold(claim,t("Inspect quotations","查看原句与复述"));
    if(c.source)inspector.append(make("h3","",t("Source","原文")+" · "+page(c)),make("blockquote","",c.source));
    for(const [mode,word] of Object.entries(labels)){
     const obs=c.checks?.[mode];
     if(!obs)continue;
     inspector.append(make("h3","",word+" · "+(states[obs.status]||"—")));
     if(obs.quote)inspector.append(make("blockquote","",obs.quote));
     if(obs.reason)inspector.append(make("p","figMeta",obs.reason));
    }
   }
   body.append(claim);
  }
 }

 function side(p,i){
  const pane=make("section","figPane"), body=make("section","figDetails");
  const xs=exhibits(p).slice(), n=xs.length;
  pane.setAttribute("aria-label",role(i));
  body.setAttribute("aria-label",role(i)+" · "+t("Caption and evidence","图注与证据"));
  const mast=make("div","figMast");
  const total=xs.filter(x=>x.id.startsWith("F")).length;
  const numbers=t(total+(total===1?" figure · ":" figures · ")+(n-total)+(n-total===1?" table":" tables"),total+" 图 · "+(n-total)+" 表");
  mast.append(make("b","",role(i)),make("span","figMeta",numbers));
  const title=make("h2","figTitle",p.shortTitle||p.title);
  title.title=p.title;
  pane.append(mast,title);
  if(!n){
   pane.append(make("p","figMeta",t("No saved figures or tables.","没有已保存的图表。")));
   body.hidden=true;
   return {pane,body};
  }
  const saved=figureChoices.get(p)||{};
  const order=make("select","figOrder"), pick=make("select","figPick");
  const opt=(value,text)=>{
   const o=make("option","",text);o.value=value;return o;
  };
  order.setAttribute("aria-label",role(i)+" · "+t("Order exhibits by","排序依据"));
  order.append(opt("page",t("By page","按页码")),opt("type",t("By type","按图表类型")),opt("ref",t("By first citation","按首次引用")));
  order.value=saved.order||"page";
  pick.setAttribute("aria-label",role(i)+" · "+t("Choose a figure or table","选择图表"));
  const prev=button("figPrev","‹",()=>step(-1)), next=button("figNext","›",()=>step(1));
  prev.setAttribute("aria-label",role(i)+" · "+t("Previous exhibit","上一张图表"));
  next.setAttribute("aria-label",role(i)+" · "+t("Next exhibit","下一张图表"));
  const nav=make("div","figNav");
  nav.append(prev,pick,next);
  const frame=make("div","figFrame");
  const caption=make("p","figRef");
  caption.setAttribute("aria-live","polite");
  const meta=make("div","figInfo");
  meta.append(caption,order);
  pane.append(nav,frame,meta);
  const first=x=>x.refs?.length?Math.min(...x.refs):Infinity;
  const byType=(a,b)=>a.id[0].localeCompare(b.id[0])||Number(a.id.slice(1))-Number(b.id.slice(1));
  function sort(current){
   xs.sort((a,b)=>{
    if(order.value==="type")return byType(a,b);
    const diff=order.value==="ref"?first(a)-first(b):0;
    return diff||a.page-b.page||byType(a,b);
   });
   pick.replaceChildren(...xs.map(x=>opt(x.id,name(x)+" · "+page(x))));
   if(current&&xs.some(x=>x.id===current))pick.value=current;
   update();
  }
  function step(dir){
   const target=pick.selectedIndex+dir;
   if(target<0||target>=n)return;
   pick.selectedIndex=target;
   update();
  }
  function update(){
   const x=xs[pick.selectedIndex], heading=name(x)+" · "+page(x);
   figureChoices.set(p,{id:x.id,order:order.value});
   prev.setAttribute("aria-disabled",String(!pick.selectedIndex));
   next.setAttribute("aria-disabled",String(pick.selectedIndex===n-1));
   frame.replaceChildren();
   if(/^data:image\/(?:png|jpeg);base64,[a-zA-Z0-9+/]+={0,2}$/.test(x.image||"")){
    const z=button("figZoom","",()=>showExhibit(p,x.id));
    const img=make("img");
    img.alt=heading;img.src=x.image;
    z.setAttribute("aria-label",role(i)+" · "+t("Enlarge ","放大")+heading);
    z.append(img,make("span","","↗"));
    frame.append(z);
   }else frame.append(make("p","figMeta",t("No preview for ","未保存此处截图 · ")+heading));
   caption.textContent=(pick.selectedIndex+1)+" / "+n;
   caption.setAttribute("aria-label",heading+" · "+caption.textContent);
   body.replaceChildren(make("h3","figSub",role(i)+" · "+heading));
   const refs=[...new Set(x.refs||[])].sort((a,b)=>a-b);
   const places=refs.length?t("Cited on p. "+refs.join(", "),"正文引用于第 "+refs.join("、")+" 页")
                            :t("No numbered citation found","未找到正文编号引用");
   body.append(make("p","figMeta",places));
   if((p.checkCrops||p.overview?.checkCrops)?.includes(x.id))body.append(make("p","note",t("Check this crop for overlap or missing content.","这张截图可能重叠或裁剪不全，请核对原文。")));
   if(x.caption)body.append(make("p","figCaption",x.caption));
   if(x.extra)body.append(make("h3","",t("Simulated caption addition","模拟补充的图注")),make("p","figCaption",x.extra));
   diagnostics(body,p,x);
  }
  pick.onchange=update;
  order.onchange=()=>sort(pick.value);
  sort(saved.id);
  return {pane,body};
 }

 const sides=(paired?[paper,peer]:[paper]).map(side);
 grid.append(...sides.map(s=>s.pane),...sides.map(s=>s.body));
}
