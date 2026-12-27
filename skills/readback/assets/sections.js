// Local reading and comparison views. Keep the sealed results separate from view state.
const space=host.workspace||{}, viewOwn={
 ...data,spine:host.spine,exhibits:host.exhibits||[],story:host.story,claims:host.claims,
 modes:host.modes,pages:space.pages,mainEnd:space.mainEnd,translations:host.skim?.translations,
};
const bundled=space.candidates||host.peers||[];
let candidates=bundled,imported=false;
const attached=new Map(Object.entries(space.papers||{}));
const recommended=()=>candidates.find(m=>m.eligible&&m.similarity>0);
const sections=["home","spine","text","figures","match"];
let showPaths=false;
let section="home", chosen=space.focus||recommended()?.id, fileNote="";
if(viewOwn.spine&&sections.includes(location.hash.slice(1)))section=location.hash.slice(1);
window.addEventListener("hashchange",()=>{
 const target=location.hash.slice(1)||"home";
 if(viewOwn.spine&&sections.includes(target)&&!root.hidden)navigateSection(target);
});
const views=()=>[t("Overview","总览"),t("Spine","文章脊椎"),t("Text","全文对照"),t("Figures","图表对照"),t("Match","论文匹配")];
const currentPeer=()=>candidates.find(m=>m.id===chosen);
function paperFor(meta){
 if(!meta)return null;
 if(!imported&&attached.has(meta.id))return attached.get(meta.id);
 return meta;
}
const shortTitle=p=>(p.shortTitle||p.title.split(/[:：]\s*/)[0]||p.title);
const pagesByPaper=new WeakMap();
const transcript={mode:host.story?"full":space.pages?"pages":"quick",part:0,q:2};
function navigateSection(id){
 if(!sections.includes(id))return;
 showPaths=false;section=id;selected=null;origin=null;render();
 window.scrollTo(0,0);
 content.querySelector("h1")?.focus({preventScroll:true});
}
function reportNavigation(){
 if(!viewOwn.spine)return;
 let nav=el("nav");
 if(!nav){
  nav=make("nav","switches");nav.id="rb-nav";
  toggle.before(nav);
 }
 nav.setAttribute("aria-label",t("Report sections","报告栏目"));
 const names=views();
 nav.replaceChildren(...sections.map((id,i)=>{
  const b=button("",names[i],()=>navigateSection(id),"tab-"+id);
  b.setAttribute("aria-controls","rb-content");
  if(section===id)b.setAttribute("aria-current","page");
  return b;
 }));
}
function showExhibit(p,id){
 const x=p.exhibits?.find(x=>x.id===id);
 if(!x)return;
 const top=showDialog((id[0]==="F"?t("Figure ","图 "):t("Table ","表 "))+id.slice(1)+" · "+pageName(x.page),true);
 const box=make("div","zoomBox"),img=make("img","figureLarge");
 if(/^data:image\/(?:png|jpeg);base64,[a-zA-Z0-9+/]+=*$/.test(x.image))img.src=x.image;
 img.alt=x.caption;box.tabIndex=0;box.append(img);
 const z=button("ok",t("Zoom in","放大"),()=>{
  z.textContent=box.classList.toggle("large")?t("Fit width","适应宽度"):t("Zoom in","放大");
 });
 top.firstChild.after(z);
 const notes=make("section");notes.append(make("h3","",shortTitle(p)),make("p","",x.caption));
 if(x.extra)notes.append(make("h3","",t("Simulated caption addition","模拟补充的图注")),make("p","note",x.extra));
 dialog.append(box,notes);dialog.showModal();dialog.scrollTop=0;
}
function shortcut(panel,view,label){
 const b=button("jump",label+" ↗",()=>window.openFullReadBack(view));
 panel.append(b);
}
function archiveSummary(){
 content.className="wrap archive";
 const h=heading(shortTitle(data),"paper");h.title=data.title;
 const s=make("div","score");s.id="rb-score";
 s.append(make("strong","",String(grade(d)??"—")),make("span","","/ "+d.scale));
 const main=Number.isInteger(d.conveyed), num=main?d.conveyed:d.covered;
 content.append(s,make("p","lead",main?t("Main ideas","主旨传达"):t("Topic coverage","提及覆盖")),make("p","sub",t("Archived v","历史读数 v")+data.version+" · "+num+"/"+d.total+
  t(" checks. This run predates contribution-only scoring."," 格。旧版分母含全部摘要要点，不能与新版贡献分直接比较。")));
 if(before){
  const changes=viewOwn.exhibits.filter(x=>x.extra).map(x=>(x.id[0]==="F"?t("Figure ","图 "):t("Table ","表 "))+x.id.slice(1));
  const note=changes.length?changes.join(t(", ","、"))+t(" · Caption simulation. The PDF is unchanged. "," · 仅模拟补充图注，原 PDF 未改。"):"";
  content.append(make("p","sub",t("Reread","重读")+" · "+score(before.display)+" → "+score(d)),
   make("p","guide",note+t("Counts can vary even when rereading the same draft.","相同稿件重读也可能出现波动。")));
 }
 const buttons=make("div","jumpList");
 shortcut(buttons,"skim",t("Original audit · 中文","原始判定"));
 shortcut(buttons,"story",t("Five questions · 中文","五问复述"));
 shortcut(buttons,"map",t("Evidence graph · 中文","证据图"));
 if(before)shortcut(buttons,"replay",t("Revision · 中文","改后重读"));
 content.append(buttons);
 content.append(make("h2","",t("Abstract ideas","摘要要点")),
  make("p","guide",t("Select an idea for its recorded retellings and exact abstract passage. Other sections were not mapped.",
    "展开核对复述和摘要原句。历史记录只定位摘要原句，未查找其他章节。")));
 for(const u of data.units){
  const value=u.readings.filter(r=>main?r.conveyed:["complete","partial"].includes(r.status)).length;
  const f=fold(content,label(u)+" · "+value+"/3","old-"+u.id);
  const hits=data.map?.hits?.[u.id]||[];
  for(const page of data.map?.pages||[]){
   const points=hits.filter(x=>x.page===page.page);if(!points.length)continue;
   const b=button("page oldPage","",()=>enlarge(page,points,"",false));
   b.append(pageSheet(page,points),make("span","caption found",pageName(page.page)));f.append(b);
  }
  f.append(make("blockquote","",u.quote));
  u.readings.forEach((r,i)=>{
   const txt=r.quote&&data.summaries[i].includes(r.quote)?r.quote:data.summaries[i];
   f.append(make("h3","",t("Skim ","速读 ")+(i+1)+" · "+statusName(r.status)),make("p","",txt));
  });
 }
 content.append(make("p","guide",privacy()));
}
function statusName(s){
 return ({complete:t("Complete","完整"),partial:t("Partial","部分"),omitted:t("Omitted","未提及"),error:t("Misread","误读"),unknown:t("Uncertain","待核对")})[s]||"—";
}
function choice(values,current,select,caption,cls=""){
 const row=make("div","readerModes "+cls);
 row.setAttribute("role","group");row.setAttribute("aria-label",caption);
 for(const [id,text] of values){
  const b=button("",text,()=>select(id,b));
  b.dataset.mode=id;b.setAttribute("aria-pressed",String(id===current));
  row.append(b);
 }
 return row;
}
function textPages(p,panel,i){
 const items=p.pages||[];
 if(!items.length){
  panel.append(make("p","sub",t("No page text in this export.","本次导出未附逐页文本。")));return;
 }
 const pick=make("select","pagePick");
 pick.setAttribute("aria-label",(i?t("Reference","校准论文"):t("Your paper","本稿"))+" · "+t("Page","页码"));
 for(const row of items){
  const sec=p.spine?.pages?.find(s=>s.page===row.page)?.section||"";
  pick.append(make("option","",pageName(row.page)+(sec&&(zh||sec.includes("§"))?" · "+sec:"")));
 }
 const body=make("div","paperBody");body.tabIndex=0;
 const prev=button("","‹",()=>move(-1)),next=button("","›",()=>move(1));
 prev.setAttribute("aria-label",t("Previous page","上一页"));next.setAttribute("aria-label",t("Next page","下一页"));
 function move(by){
  const n=Math.min(items.length-1,Math.max(0,pick.selectedIndex+by));
  pagesByPaper.set(p,n);pick.selectedIndex=n;
  prev.disabled=!n;next.disabled=n===items.length-1;
  body.textContent=items[n].text||t("No extracted text on this page.","这页没有抽到文字。");
  body.scrollTop=0;
 }
 pick.selectedIndex=pagesByPaper.get(p)||0;pick.onchange=()=>move(0);
 const nav=make("div","pageChoose");nav.append(prev,pick,next);
 panel.append(nav,body);move(0);
}
function drawText(parent,peer){
 const stage=make("div","readings");parent.append(stage);
 const pair=peer&&(peer.summaries||peer.pages||peer.story?.items);
 const papers=pair?[viewOwn,peer]:[viewOwn];
 function paint(target){
  const mode=transcript.mode;
  stage.replaceChildren();
  const opts=[["quick",t("Skims","速读复述")]];
  if(viewOwn.story)opts.push(["full",t("Full reads","全文复述")],["questions",t("Five questions","五问核对")]);
  if(viewOwn.units?.length)opts.push(["ideas",t("Idea checks","要点核对")]);
  if(viewOwn.pages)opts.push(["pages",t("Page text","逐页原文")]);
  opts.push(["abstract",t("Abstract","摘要")]);
  stage.append(choice(opts,mode,m=>{transcript.mode=m;paint(m)},t("Reading","读法")));
  const qs=[t("Problem","问题"),t("Method","方法"),t("Contribution","核心贡献"),t("Evidence","关键证据"),t("Scope","适用边界")];
  if(mode==="full"||mode==="quick"){
   stage.append(choice([0,1,2].map(i=>[i,t("Read ","第 ")+(i+1)+t(""," 次")]),transcript.part,i=>{
    transcript.part=i;paint(String(i));
   },t("Select a retelling","选择复述"),"minor"));
  }else if(mode==="questions"){
   stage.append(choice(qs.map((q,i)=>[i,"Q"+(i+1)+" "+q]),transcript.q,i=>{transcript.q=i;paint(String(i))},t("Select question","选择问题"),"minor"));
  }
  const grid=make("div","readGrid"+(pair?"":" solo"));
  for(const [i,p] of papers.entries()){
   const panel=make("article","readPaper");
   panel.append(make("p","eyebrow",i?t("Reference","校准论文"):t("Your paper","本稿")),make("h2","",p.title));
   if(mode==="pages")textPages(p,panel,i);
   else if(mode==="ideas"){
    const list=(p.units||[]).filter(u=>!u.role||u.role==="contribution");
    if(!list.length)panel.append(make("p","sub",t("No checklist attached.","没有随附清单。")));
    const main=Number.isInteger(p.display?.conveyed);
    const match=r=>main?r.conveyed:["complete","partial"].includes(r.status);
    if(list.length)panel.append(make("p","guide",(main?t("Main idea conveyed","主旨传达"):t("Historical topic coverage","旧版提及覆盖"))+" · "+(main?p.display.conveyed:p.display.covered)+"/"+p.display.total));
    for(const u of list){
     const f=fold(panel,"");
     const summary=f.querySelector("summary"),n=u.readings.filter(match).length;
     summary.append(make("span","",label(u)),make("b",n?"ok":"miss",n+"/3"));
     summary.className="ideaRow";
     f.append(make("blockquote","",u.quote));
     u.readings.forEach((reading,index)=>{
      const state=main?(match(reading)?t("Conveyed","已传达"):t("Not conveyed","未传达")):statusName(reading.status);
      f.append(make("h3","",t("Skim ","速读 ")+(index+1)+" · "+state));
      const raw=p.summaries[index],q=reading.quote;
      f.append(make("p","",q&&raw.includes(q)?q:raw));
      if(reading.reason)f.append(make("p","guide",reading.reason));
     });
    }
   }
   else if(mode==="questions"){
    const q=p.story?.items?.[transcript.q];
    if(q){
     panel.append(make("p","answer",q.answer||q.label));
     for(const key of ["quick","full"]){
      const a=q[key],num=Array.isArray(a)?a.filter(x=>x.status==="complete").length:q[key==="quick"?"complete":"full_complete"];
      const name=key==="quick"?t("Skim","速读"):t("Full","全文");
      const f=fold(panel,name+" · "+(num??"—")+"/3 "+t("complete","完整传达"));
      if(Array.isArray(a))a.forEach((check,j)=>{
       f.append(make("h3","",String(j+1)+" · "+statusName(check.status)));
       if(check.quote)f.append(make("blockquote","",check.quote));
       if(check.reason)f.append(make("p","sub",check.reason));
      });else f.append(make("p","sub",t("Only totals saved.","这里只保留了汇总。")));
     }
     if(q.source)panel.append(make("blockquote","",q.source+" · "+pageName(q.page)));
    }else panel.append(make("p","sub",t("No five-question reading is attached.","这份对照稿未附五问复述。")));
   }else{
    const txt=mode==="abstract"?p.abstract:(mode==="quick"?p.summaries:p.story?.full)?.[transcript.part];
    panel.append(make("p","prose",txt||t("This export does not contain the retelling.","本次导出未附复述。")));
    if(txt&&mode!=="abstract"&&p.translations?.[mode]?.[transcript.part]){
     const f=fold(panel,t("Chinese translation","中文译文"));f.append(make("p","",p.translations[mode][transcript.part]));
    }
   }
   grid.append(panel);
  }
  stage.append(grid);
  stage.append(make("p","guide",mode==="pages"?
    t("Local text extraction can change reading order, symbols or line breaks.","逐页文本来自本地提取，双栏顺序、符号和换行可能有误。"):
    t("Each paper has its own checklist. Read numbers do not pair the sessions.","两篇论文各自核对。相同序号的两次阅读没有配对关系。")));
  if(peer?.sourceOnly)stage.append(make("p","guide",t("The reference is a prepared PDF only. Compare the original text and exhibits without a model reading.","校准稿只做了本地取材，可以对照逐页原文和图表，未生成复述。")));
  if(!viewOwn.story)stage.append(make("p","guide",t("Quick records skims. Full retellings and the five questions require an explicit Full run.","Quick 只记录速读复述。全文复述和五问需要单独运行 Full。")));
  if(target!==undefined)[...stage.querySelectorAll("[data-mode]")].find(b=>b.dataset.mode===target)?.focus({preventScroll:true});
 }
 paint();
}

function attachment(m){
 const p=paperFor(m);
 return p.sourceOnly?t("Source only","仅原文和图表"):p.pages?t("Text & figures","全文与图表"):p.spine?t("Spine & counts","脊椎与统计"):t("Metadata only","仅题录");
}
const termsOf=m=>m.terms?.join(" · ")||"—";
function refControl(parent,meta){
 const row=make("div","partner");
 const tag=make("span","",t("Compare with","校准论文"));
 const pick=make("select","partnerPick");
 pick.setAttribute("aria-label",t("Choose a reference","切换校准论文"));
 if(!meta){
  const opt=make("option","",t("Choose a paper","选择论文"));opt.disabled=true;opt.value="";pick.append(opt);
 }
 for(const m of candidates){
  const opt=make("option","",[shortTitle(m),m.decision,attachment(m)].filter(Boolean).join(" · "));
  opt.value=m.id;pick.append(opt);
 }
 if(meta){pick.value=meta.id;pick.title=meta.title}
 pick.onchange=()=>{chosen=pick.value;render();content.querySelector(".partnerPick")?.focus({preventScroll:true})};
 if(candidates.length)row.append(tag,pick);
 const choose=button("jump",candidates.length?t("See matches","匹配依据"):t("Choose a reference","选择校准论文"),
   ()=>navigateSection("match"));
 row.append(choose);parent.append(row);
 if(meta&&!paperFor(meta).spine)parent.append(make("p","guide",t("Only the catalog record is available. Attach its saved run for a two-paper comparison.","这篇只有题录，暂时显示本稿。加入对应的阅读记录后可并排查看。")));
 if(meta&&!meta.manual&&meta!==recommended()&&meta.eligible)parent.append(make("p","guide",t("Selected reference. The default match is listed under Match.","当前为指定对照，自动推荐见「论文匹配」。")));
 if(meta?.eligible===false)parent.append(make("p","guide",t("Manually selected rejected paper. The recommendation remains unchanged.","手动选择的对照稿未录用，默认推荐不变。")));
}
function linksTo(m){
 const n=make("div","jumpList");
 for(const key of ["spine","text","figures"]){
  const b=button("jump",views()[sections.indexOf(key)]+" →",()=>{chosen=m.id;navigateSection(key)});
  b.dataset.target=key;n.append(b);
 }
 return n;
}
function drawMatches(parent){
 const intro=make("div","catalogIntro");
 const steps=fold(intro,t("Matching method & local files","匹配方法与本地材料"));
 steps.append(make("p","sub",t("TF–IDF cosine similarity uses titles twice and abstracts once. The closest accepted paper is the default. Ratings and reading results never affect the order.",
  "按标题与摘要计算 TF–IDF 余弦相似度，标题词计两次。默认选最相似的录用论文，审稿分和复述结果都不参与排序。")));
 steps.append(make("p","sub",t("The report only embeds explicitly included comparisons. To add original passages, figures and stored retellings, rebuild offline with report --compare, a catalog and the saved runs. Importing a JSON catalog here looks up metadata only.",
  "同一份报告可包含多篇对照。使用 report --compare 结合目录与已保存的阅读记录，离线加入校准稿原文、图表和复述。直接载入目录只做本地题录匹配。")));
 const file=make("input","matchFile");file.type="file";file.accept=".json,application/json";file.id="rb-file";
 const lab=make("label","browse",t("Open local catalog (.json)","载入本地论文目录 (.json)"));lab.htmlFor=file.id;
 const msg=make("p","guide",fileNote);msg.setAttribute("role","status");
 if(!candidates.length)steps.open=true;
 if(!candidates.length&&!space.catalog&&!imported){
  steps.append(make("p","sub",t("To compare a PDF without a catalog, use report --compare --compare-source with a prepared reference folder.",
  "已有对照 PDF 时，先用 prepare 在本地取材，再用 report --compare --compare-source 加入对照文件夹，无需目录。")));
 }
 const box=make("div","fileArea");box.append(lab,file);
 if(imported)box.append(button("jump",t("Restore original matches","恢复报告中的匹配"),()=>{
  candidates=bundled;chosen=space.focus||recommended()?.id;fileNote="";imported=false;render();
 }));
 file.onchange=async()=>{
  const f=file.files?.[0];if(!f)return;
  msg.textContent=t("Reading on this device…","正在本机读取…");
  try{
   if(f.size>134217728)throw Error("size");
   const list=JSON.parse((await f.text()).replace(/^\uFEFF/,""));
   const found=/^(iclr|neurips|icml|acl|emnlp|naacl)[_-]?(20[0-9]{2})\.json$/i.exec(f.name);
   const result=rankCatalog(list,viewOwn.title,space.query||viewOwn.abstract,space.own||"",found?found[1].toUpperCase()+" "+found[2]:"");
   if(!file.isConnected)return;
   candidates=result;imported=true;chosen=recommended()?.id;
   fileNote=t("Local catalog in use until reload.","已载入本地目录，重新打开后恢复原样。");
   render();
  }catch{
   msg.textContent=t("Use a UTF-8 JSON array of paper records up to 128 MiB.","请提供 UTF-8 JSON 论文数组，文件最大 128 MiB。");
  }
 };
 intro.append(box,msg);
 if(!candidates.length){
  parent.append(make("p","sub",imported||space.catalog?t("No overlapping records found.","没有匹配的论文。"):t("Open a local catalog to match this paper by title and abstract.","选择本地目录，用本稿的标题和摘要匹配论文。")),intro);
  return;
 }
 const active=currentPeer(),best=recommended();
 if(active){
  const card=make("div","activePaper");
  const kind=active===best?t("Default match","默认匹配"):t("Selected reference","当前对照");
  card.append(make("p","eyebrow",[kind,active.venue,active.decision].filter(Boolean).join(" · ")),
    make("h2","",active.title),make("p","sub",active.manual?t("Manual reference","手动对照"):t("Cosine ","相似度 ")+active.similarity.toFixed(3)+"　"+termsOf(active)));
  if(paperFor(active).spine)card.append(linksTo(active));
  else card.append(make("p","guide",t("Metadata only. No reading has been attached.","只有题录，未附阅读记录。")));
  parent.append(card);
 }
 for(const eligible of [true,false,undefined]){
  const matches=candidates.filter(p=>p.eligible===eligible);
  if(!matches.length)continue;
  parent.append(make("h2","",eligible===undefined?t("Manual references","手动对照"):eligible?t("Accepted papers","录用论文"):t("Other comparisons · rejected","其他对照 · 未录用")));
  for(const m of matches){
   const item=make("article","matchRow");
   const b=button("matchPick","",()=>{
    chosen=m.id;render();window.scrollTo(0,0);
    content.querySelector(".activePaper h2")?.setAttribute("tabindex","-1");
    content.querySelector(".activePaper h2")?.focus({preventScroll:true});
   });
   b.setAttribute("aria-pressed",String(chosen===m.id));
   b.append(make("span","sim",m.manual?"–":m.similarity.toFixed(3)),make("span","",m.title),
    make("span","access",chosen===m.id?t("Selected","已选中"):attachment(m)));
   const meta=make("div","matchMeta");
   meta.append(make("span","", [m.venue,m.decision,m===best?t("Recommended","默认推荐"):"",termsOf(m)].filter(Boolean).join(" · ")));
   if(/^https:\/\/(?:aclanthology\.org\/20[0-9]{2}\.acl-(?:long|short)\.[1-9][0-9]*\/|openreview\.net\/forum\?id=[A-Za-z0-9_-]+)$/.test(m.url)){
    const link=make("a","",t("Paper ↗","论文 ↗"));link.href=m.url;link.rel="noopener noreferrer";link.target="_blank";meta.append(link);
   }
   item.append(b,meta);
   if(m.ratings?.length)item.append(make("p","matchMeta", (m.rating_stage==="initial"?t("Initial ratings","初审评分"):t("Ratings · stage unspecified","评分 · 阶段未注明"))+"　"+m.ratings.join(" · ")+(Number.isFinite(m.mean)?t("   Mean ","　均分 ")+m.mean.toFixed(2):"")));
   parent.append(item);
  }
 }
 parent.append(intro);
}
function drawSection(){
 content.className="desk";
 const h=heading(views()[sections.indexOf(section)]);
 if(viewOwn.claims?.length&&["text","figures"].includes(section)){
  const head=make("div","pathHeader");
  const b=button("jump",showPaths?(section==="text"?t("View retellings","查看复述"):t("View figures","浏览图表")):t("Trace claims →","主张路径 →"),()=>{
   showPaths=!showPaths;render();el("paths").focus({preventScroll:true});
  },"paths");
  b.setAttribute("aria-pressed",String(showPaths));
  h.replaceWith(head);head.append(h,b);
 }
 const peer=currentPeer(),other=paperFor(peer);
 if(section==="match"){
  content.append(make("p","sub",data.title));drawMatches(content);return;
 }
 refControl(content,peer);
 if(section==="spine")drawRoute(content,viewOwn,other);
 else if(showPaths)drawClaimPaths(content,viewOwn,other,section==="text"?"full":"visual");
 else if(section==="figures")drawFigures(content,viewOwn,other);
 else if(section==="text")drawText(content,other);
 if(other?.warnings?.length){
  const list=other.warnings.filter(x=>!x.startsWith("Inspect contact.png"));
  if(list.length){
   const f=fold(content,t("Check reference extraction","校准稿取材提示"));
   for(const warning of list)f.append(make("p","guide",warningText(warning)));
  }
 }
 if(!space.pages)content.append(make("p","guide",t("For complete side-by-side materials, rebuild the saved report locally with report --compare and both runs.",
   "需要两篇的完整材料时，可用 report --compare 和两份阅读记录在本机重建。")));
 if(host.overview){
  const links=make("div","jumpList");
  if(section==="text")shortcut(links,"story",t("Your five-question audit · 中文","本稿五问详情"));
  if(section==="figures")shortcut(links,"map",t("Your evidence graph · 中文","本稿证据图"));
  shortcut(links,"skim",t("Original report · 中文","原始完整报告"));
  if(host.peers?.length&&chosen!==host.peers[0].id)links.append(make("p","guide",t("Original diagnostics retain the automatic match.","原始完整报告保留自动匹配结果。")));
  content.append(links);
 }
}
