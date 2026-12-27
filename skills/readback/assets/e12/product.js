/* Product adapters: missing data, whole-text comparison and multi-page rereads.
 * Source quotations remain data. Never use innerHTML for model or paper text. */
const originalRetell=retell;
/* The original label and quote are retained; backfill cites its actual child. */
const evidenceNote=r=>r.via?.length?h('div','said',h('small','',t('读者说到的相关内容','What readers did say')),h('p','quote',r.effectiveQ||nothing())):null;
const originalLedger=ledger;
ledger=function(P,me){const output=originalLedger(P,me),cell=S.cell;
 if(cell&&cell.p===(me?'own':P.id)){const r=unitOf(P,cell.u)?.reads[cell.i],proof=output.querySelector('.proof');if(r&&proof){const note=evidenceNote(r);if(note)proof.append(note)}}
 return output;
};
retell=function(keep){
 if(!own.units.length)return originalRetell(keep);
 if(!unitOf(own,S.unit))S.unit=own.units[0].id;
 originalRetell(keep);
 const excluded=own.units.filter(u=>u.role!=="contribution"&&u.role!=="access"),access=own.units.filter(u=>u.role==="access"),row=u=>item(L(u.name),null,S.unit===u.id,()=>set({unit:u.id,read:null}));
 if(excluded.length)list.append(group(t("背景与展望，不计分","Background / outlook, not scored"),excluded.map(row)));
 if(access.length)list.append(group(t("公开声明，不计分","Availability, not scored"),access.map(row)));
 const u=unitOf(own,S.unit);
 const unresolved=own.units.filter(u=>u.reads.some(r=>r.s==="unknown"));
 if(unresolved.length)list.prepend(group(t("待复核","Needs review"),unresolved.map(u=>item(L(u.name),null,u.id===S.unit,()=>set({unit:u.id,read:null})))));
};
function retellText(){
 const mode=S.textMode||"quick",i=S.textReader||0,P=cur()?.paper;
 const col=(Q,label)=>h("section","readPaper",h("h2","",label),h("p","soft",Q.title),
   mode==="abstract"?h("p","quote",Q.abstract):Q[mode==="quick"?"summaries":"full"]?.length?
    h("div","",h("p","soft",nth(i)+t("，英文原话"," · original English")),h("p","quote",Q[mode==="quick"?"summaries":"full"][i]),
     fold(t("中文译文","Chinese translation"),h("p","quote",Q[mode==="quick"?"zh":"fullzh"][i]))):
    empty(t("还没有全文复述","No full retellings yet"),t("快速版不含这一项。想看的话，让 ReadBack 完整读一遍。","The quick version does not include this. Ask ReadBack for a full read to see it.")));
 list.replaceChildren(h("h2","",t("全文与复述","Text and retellings")),seg([["abstract",t("摘要原文","Abstract")],["quick",t("速读复述","Skim retellings")],["full",t("全文复述","Full retellings")]],mode,v=>set({textMode:v},true)),seg([0,1,2].map(i=>[i,nth(i)]),i,v=>set({textReader:v},true)));
 side.replaceChildren();
 stage.replaceChildren(h("div","cmp",h("div","in two",col(own,t("你的论文","Your Paper")),P?col(P,MATE()):empty(t("还没有对照论文","No comparison paper yet")))));
}
V.splice(2,0,["text","全文与复述","Text & retellings"]);

const originalClaims=claims;
claims=function(keep){
 if(!own.exhibits.length)return blank(t("没有读到图表","No figures were read"),t("请检查图表有没有裁对。","Check whether the figures were cropped correctly."));
 originalClaims(keep);
};
const originalFigures=sideBySide;
sideBySide=function(p){
 if(!own.exhibits.length||!p.paper.exhibits.length)return empty(t("有一篇没有读到图表","No figures were read for one paper"),t("请检查图表有没有裁对。其他内容照常可看。","Check whether its figures were cropped correctly. Everything else still works."));
 return originalFigures(p);
};
const wearTotals=P=>P.score?{of:P.score.of,kept:P.score.got,lost:P.score.of-P.score.got,partialLoss:P.score.n.part/2,absentLoss:P.score.n.none+P.score.n.reversed}:null;
const beforePeers=peersView;
peersView=function(){
 if(cur())return beforePeers();
 list.replaceChildren(h('h2','',t('还没有对照论文','No comparison paper yet')),offer());
 const chart=own.score?wear((el,W)=>el.replaceChildren(flow(tops(own),own.score,W,u=>openCell('own',u)).svg)):empty(t('没有总分，所以不画这张图','This chart needs a score'));
 stage.replaceChildren(h('div','cmp',h('div','in',h('h2','',own.title),own.score?head(own,t('你的论文','Your paper'),true):null,chart,
  h('p','acts',b('link',S.rows?t('收起逐项判定','Hide judgments'):t('逐条看三遍','See each reading'),()=>set({rows:!S.rows},true))),S.rows?ledger(own,true):null,probes())));
 side.replaceChildren();
 stage.querySelectorAll('.wear').forEach(e=>e.paint());
};
const originalZoom=zoom;
zoom=function(e,P){
 originalZoom(e,P);
 const citation=e.firstCitation,Q=P||[own,...peers.filter(p=>p.paper).map(p=>p.paper)].find(q=>q.exhibits.includes(e));
 if(citation){
  const detail=fold(t(`正文首次引用：第 ${citation.page} 页`,`First body citation: page ${citation.page}`),h("p","quote",citation.quote),h("p","soft",citation.status==="exact"?"":t("在正文里找到了这句，但没能标出位置。","The sentence was found in the text, but could not be marked on the page.")));
  const source=Q?.pageImages?.[citation.page];
  if(source){const sheet=h("div","sheet"),im=h("img");im.src=source;im.alt=pageNo(citation.page);sheet.append(im);ink(sheet,(citation.hits||[]).flatMap(h=>h.boxes));detail.append(sheet)}
  $("dlg").append(detail);
 }
};
const originalHome=home;
home=function(){originalHome();if(replay){const score=stage.querySelector('.verdict .score');score?.before(h('p','soft',t('这里是原稿。改后的结果见“改后重读”。','This is the original. See After edits for the new version.')))}};
const historicalExplain=explain;
explain=function(){
 if(!scaled)return historicalExplain();
 const z=own.score,from=document.activeElement,d=$('dlg'),q=cur()?.paper.score;
 if(!z)return;
 d.className='';d.replaceChildren(h('h2','',t('ReadBack 评分的依据','ReadBack Score basis')),
  h('p','big',t('分数越高，读者感觉文章越通顺，贡献越清楚。','The higher the score, the more smoothly your paper reads and the clearer its contributions are.')),
  h('p','',t('每条贡献对照三遍复述：说出主要意思得 1 分，说到一部分得 0.5 分，没说到或说反了得 0 分。','Each contribution is checked against three retellings. The main idea earns 1, part of it 0.5, missing or reversed 0.')),
  h('p','',t(`你的论文有 ${z.points} 条贡献，满分 ${z.of}，得 ${z.got}，占 ${rate(z)}，换算成 10 分制是 ${z.raw.toFixed(2)}。`,`Your paper has ${z.points} contributions, worth ${z.of} in total. It earned ${z.got}, or ${rate(z)}, which is ${z.raw.toFixed(2)} out of 10.`)),
  h('p','',t(`为了让高低差距更明显，5 分以下乘 0.5，5 分以上乘 1.5 再减 5，最后取最近的半分，得到 ${num(z)}。`,`To make differences easier to see, a result up to 5 is halved. Above 5 it is multiplied by 1.5, minus 5. Rounded to the nearest half, that gives ${num(z)}.`)),
  h('h3','',t('与参考论文对比','Reference distribution')),scale([[z,t('你的论文','Your paper'),'me'],...(q?[[q,MATE(),'it']]:[])],true),
  h('p','',t(`参考论文 ${X.refInfo.n} 篇，中位 ${up(X.median).toFixed(1)}，中间一半 ${up(X.quart[0]).toFixed(1)}–${up(X.quart[1]).toFixed(1)}。`,`${X.refInfo.n} reference papers: median ${up(X.median).toFixed(1)}, middle half ${up(X.quart[0]).toFixed(1)}–${up(X.quart[1]).toFixed(1)}.`)),
  h('p','soft',fluctuation()),
  b('link',t('关闭','Close'),()=>d.close()));
 d.onclose=()=>{if(from?.isConnected)from.focus({preventScroll:true})};d.showModal();
};
whatMoved=function(pair){
 const changes=pair.filter(x=>x.n||x.u.reads.some((r,i)=>r.level!==x.z.reads[i].level));
 const describe=x=>{const a=count(x.u),z=count(x.z),q=L(x.u.name);
  return t(`“${q}”：主旨传达 ${a.clear} → ${z.clear} 遍，部分 ${a.near} → ${z.near} 遍，未传达或说反 ${a.none+a.error} → ${z.none+z.error} 遍。`,
   `“${q}”: main idea ${a.clear} → ${z.clear}, partial ${a.near} → ${z.near}, absent or reversed ${a.none+a.error} → ${z.none+z.error} readings.`)};
 const gain=changes.filter(x=>x.d>0).sort((a,z)=>z.d-a.d)[0],loss=changes.filter(x=>x.d<0).sort((a,z)=>a.d-z.d)[0];
 return [gain,loss].filter(Boolean).map(describe).join(t(""," "))||(changes[0]?describe(changes[0]):t("每条贡献都和改前一样。","Every contribution came through the same as before."));
};
/* 还没有改后稿时这一页不留空：读者漏了什么、在哪里、一种可以试的写法。不许诺分数。试读过就在每条下面写这条的结果；分数和前后图只在显示分提高时出现 */
function adviceView(){
 const A=(X.advice||[]).filter(r=>unitOf(own,r.id)),T0=X.tryout||null,T=T0&&T0.score&&own.score&&T0.score.mark>own.score.mark?T0:null,OUT=new Map((T0?.outcome||[]).map(x=>[x.id,x])),STATE={clearer:t("讲得更全了","Clearer"),same:t("看下一步","See what to try next"),righted:t("不再说反","No longer reversed"),less:t("原来的更好","Original was better")},Z=own.score,redo=t("我改好了论文，用 ReadBack 重读一遍，和上次对比","I have edited my paper. Use ReadBack to reread it and compare with last time");
 if(!Z)return blank(t("还没有改后稿。","No edited version yet."),t("改完论文再读一次，这里会显示哪些贡献讲得更清楚了。","Read the paper again after editing it, and this page shows which contributions now come through better."),redo);
 if(!A.length)return blank(t("每条贡献三遍都说全了。","Every contribution came through in full all three times."),t("没有要先改的地方。改了别处想再看，就重读一遍。","There is nothing to change first. If you edit something else, read it again."),redo);
 const to=id=>()=>stage.querySelector(`[data-adv="${id}"]`)?.scrollIntoView({block:"start",behavior:calm?"auto":"smooth"}),tried=new Set((T0?.applied||[]).map(x=>x.id)),any=A.some(r=>r.edit);
 list.replaceChildren(h("div","score",h("b","",T?`${half(Z)} → ${half(T.score)}`:half(Z)),h("span","",(LOW(T?T.score:Z)?"":"/ 10 · ")+RB())),
  T?h("p","beats",beatsLine(own)===beatsLine(T)?beatsLine(T):beatsLine(own)+" → "+beatsLine(T)):beatsP(own),
  h("p","lead what",T?t("把建议的写法放进去试读了一次，分数提高了。","The suggested wording was tried once, and the score went up."):t("这份清单从占分最多的贡献排起。","The list starts with the contributions that hold the most of the score.")),
  h("div","group",h("h3","",t("先后顺序","In this order")),...A.map((r,i)=>item(`${i+1}. ${L(unitOf(own,r.id).name)}`,OUT.has(r.id)?STATE[OUT.get(r.id).righted?"righted":OUT.get(r.id).state]:"",false,to(r.id)))));
 const copy=text=>{const c=b("link",t("复制这句","Copy this sentence"),async()=>{try{await navigator.clipboard.writeText(text);c.textContent=t("复制好了","Copied")}catch{c.textContent=t("没复制成功","Could not copy")}});return c};
 const card=(r,i)=>{const u=unitOf(own,r.id),e=r.edit,bare=x=>x.replace(/[。.．]\s*$/,""),lost=[...new Set(u.reads.filter(x=>x.level!=="full"&&x.level!=="reversed").map(x=>L(x.cond)||L(x.why)).filter(Boolean).map(bare))],back=u.reads.map((x,k)=>x.level==="reversed"?h("p","soft",t(`${nth(k)}说反了。`,`${nth(k)} got it backwards.`)+(x.q?t(`读者说的是：“${x.q}”`,` The reader said: “${x.q}”`):"")+(L(x.why)?t("　"," ")+L(x.why):"")):null),at=e?SEC(e.section):"",o=OUT.get(r.id),less=o?.state==="less",pg=x=>t(`${SEC(x.section)}，第 ${x.page} 页`,`${SEC(x.section)}, page ${x.page}`);
  const n=h("section","part adv",h("h3","",`${i+1}. ${L(u.name)}`),
   h("small","",t("现在这句","The sentence now")),h("p","quote","“"+u.src+"”"),
   h("small","",t("读者漏了什么","What readers dropped")),h("p","",tally(u)),lost.length?h("p","soft",t("漏掉的是：","What was left out: ")+lost.slice(0,3).join(t("；","; "))+t("。",".")):null,...back,
   ...(less?[h("p","after",t("这一处原来的写法更好，这条建议不用了。","The original wording worked better here, so this suggestion is dropped."))]:e?[...(e.original===u.src?[h("small","",e.kind==="rewrite"?t("改法：把上面这句换成","Suggested: replace the sentence above with"):t("改法：在上面这句后面加一句","Suggested: after the sentence above, add"))]:[h("small","",e.kind==="rewrite"?t(`改法：把${at}里的这句`,`Suggested: in the ${at}, replace`):t(`改法：在${at}的这句后面`,`Suggested: in the ${at}, after`)),h("p","quote old","“"+e.original+"”"),h("small","",e.kind==="rewrite"?t("换成","with"):t("加一句","add"))]),h("p","quote new",e.text),h("p","acts",copy(e.text),tried.has(r.id)?h("span","soft",t("已放进试读","Used in the trial")):null),h("p","soft",L(e.why))]
     :[h("p","soft",t("这条没有找到能直接照抄、又不动事实的写法。把读者漏掉的部分补进摘要里说这条的那句。","No wording was found that can be pasted in without touching a fact. Put what readers dropped into the abstract sentence that states this point."))]),
   ...(o&&!less?[h("small","",t("试读之后","After the trial")),o.state==="clearer"?h("p","after",t("这条读者讲得更全了。","Readers now tell more of this.")):h("p","after",o.righted?t("没有人再说反了，但还没讲全。","No reading gets it backwards now, but it is not told in full yet."):t("读者讲的和试读前一样。","Readers tell this the same as before.")),
     o.said?h("p","",t("读者现在这样讲：","What readers say now: "),h("q","",o.said.quote)):null,o.passage?h("p","",t(`这和论文里这一处最像（${pg(o.passage)}）：`,`This is closest to a passage in the paper (${pg(o.passage)}): `),h("q","",o.passage.quote)):null,
     o.passage&&o.cause?h("p","soft",L(o.cause)):null,o.next?h("p","",h("b","",t("接下来可以试：","Next to try: ")),L(o.next)):null]:[]));
  n.dataset.adv=r.id;return n};
 let top;
 if(T){let was=null;const host=wear((el,W)=>{const z=S.ba==="after"?T:own;was=flowSwap(el,was,tops(z),z.score,W,u=>to(u.id))}),toggle=seg([["before",t("试读前","Before")],["after",t("试读后","After")]],S.ba,v=>{S.ba=v;host.paint();[...toggle.querySelectorAll("button")].forEach((x,k)=>x.setAttribute("aria-pressed",String((k?"after":"before")===v)))});
  const val=u=>u.reads.reduce((n,x)=>n+(x.v||0),0),pair=tops(own).map(u=>{const z=unitOf(T,u.id);return{u,z,n:u.reads.some((x,k)=>x.level!==z.reads[k].level)?1:0,d:val(z)-val(u)}});
  top=[h("h2","",t("可以试的写法","Wording to try")),h("p","",t(`把下面标了“已放进试读”的 ${tried.size} 处写法放进论文文字里（PDF 没动），又速读了三遍，按同一份贡献清单核对。`,`The ${tried.size===1?"edit":tried.size+" edits"} marked “Used in the trial” below ${tried.size===1?"was":"were"} put into the paper’s text (the PDF is untouched), skimmed three more times, and checked against the same list of contributions.`)),
   h("div","two heads",head(own,t("试读前","Before"),true),head(T,t("试读后","After"))),h("p","say2",whatMoved(pair)),toggle,host,h("p","soft",fluctuation())];setTimeout(()=>host.paint())}
 else{const host=wear((el,W)=>el.replaceChildren(flow(tops(own),Z,W,u=>to(u.id)).svg));top=[h("h2","",t("可以试的写法","Wording to try")),T0?h("p","",t(`下面标了“已放进试读”的 ${tried.size} 处写法放进论文文字里（PDF 没动）试读了一次。每条的结果写在它下面。`,`The ${tried.size===1?"edit":tried.size+" edits"} marked “Used in the trial” below ${tried.size===1?"was":"were"} put into the paper’s text (the PDF is untouched) and read once. What happened is written under each one.`)):h("p","",t("每条写了读者漏了什么、在论文哪里、一种可以试的写法。","Each item says what readers left out, where it is in the paper, and one wording to try.")),h("p","soft",t("这是现在的情况：线越粗，留下的越多。","This is where things stand: the thicker the line, the more came through.")),host];setTimeout(()=>host.paint())}
 stage.replaceChildren(h("div","cmp",h("div","in",...top,any?h("p","soft heed",t("用之前请对照原文，确认没有丢掉限定条件。","Check each sentence against your paper before you use it: a condition may have been lost.")):null,...A.map(card),
  h("section","part",h("h3","",t("接下来","Next")),!T0&&any?h("p","soft",t("想先看看读者读到这些写法会怎么讲：只读文字，不动 PDF，要多几次模型调用。","To see how readers retell this wording first: text only, the PDF is untouched, a few more model calls.")):null,!T0&&any?ask(t("用 ReadBack 把这几处建议放进去试读一次","Use ReadBack to try these suggested edits once")):null,
   !any&&own.searched===null?ask(t("用 ReadBack 给这份结果补上修改建议","Use ReadBack to add suggested edits to this result")):null,ask(redo)))));
 side.replaceChildren();
}
replayView=function(){
 if(!replay)return adviceView();
 if(!own.score||!replay.score)return blank(t("暂时没法比较","No comparison yet"),t("改前或改后有一版没有总分。","One of the two versions has no total score."));
 const counts=u=>["full","part","none","reversed","unknown"].map(k=>u.reads.filter(r=>r.level===k).length),val=u=>u.reads.reduce((n,r)=>n+(r.v||0),0);
 const all=own.units.map(u=>{const z=unitOf(replay,u.id);return{u,z,n:counts(u).reduce((n,k,i)=>n+Math.abs(k-counts(z)[i]),0)/2,d:val(z)-val(u)}}),pair=all.filter(x=>!x.u.up&&!x.u.base&&x.u.role==="contribution");
 S.ru=pair.some(x=>x.u.id===S.ru)?S.ru:pair[0]?.u.id;
 const A=own.score,Z=replay.score, rows=pair.filter(x=>x.n).concat(pair.filter(x=>!x.n));
 list.replaceChildren(h("div","score",h("b","",`${num(A)} → ${num(Z)}`),h("span","","/ 10 · "+RB())),beatsRaw(own)?h("p","beats",beatsRaw(own)===beatsRaw(replay)?beatsRaw(replay):beatsRaw(own)+" → "+beatsRaw(replay)):null,h("p","lead what",whatMoved(pair)),
  fold(t("分数怎么变的","How the score moved"),h("p","",`${A.got}/${A.of} → ${Z.got}/${Z.of}`),h("p","",`${A.raw.toFixed(2)} → ${Z.raw.toFixed(2)}`),h("p","",`${BAND(A.band)} → ${BAND(Z.band)}`),h("p","soft",fluctuation()),replay.crossScale?h("p","soft",L(replay.scaleNote)):null),
  ...rows.map(x=>item(L(x.u.name),x.n===1?t("小幅变化：一遍","Small change: one reading"):x.n?x.d>0?t("增加至少两遍","Gain across at least two readings"):x.d<0?t("减少至少两遍","Loss across at least two readings"):t("有增有减","Mixed changes"):t("次数未变化","Counts unchanged"),x.u.id===S.ru,()=>set({ru:x.u.id},true))));
 const x=all.find(x=>x.u.id===S.ru)||all[0], controls=seg([["wear",t("磨损图","What survives")],["map",t("脉络图","Structure")],["edit",t("改了哪些页","Changed pages")]],S.rv,v=>set({rv:v},true)),ba=seg([["before",t("改前","Before")],["after",t("改后","After")]],S.ba,v=>set({ba:v},true));
 if(S.rv==="wear"){
  let was=null;const host=wear((el,W)=>{const z=S.ba==='after'?replay:own;was=flowSwap(el,was,tops(z),z.score,W,u=>()=>set({ru:u.id},true))});
  const toggle=seg([["before",t("改前","Before")],["after",t("改后","After")]],S.ba,v=>{S.ba=v;host.paint();[...toggle.querySelectorAll('button')].forEach((b,i)=>b.setAttribute('aria-pressed',String((i?'after':'before')===v)))});
  stage.replaceChildren(h('div','cmp',controls,toggle,h('p','soft',t('线越粗，留下的越多。说到一部分的按一半算。','The thicker the line, the more came through. A partial mention counts as half.')),host));host.paint();
 }
 else if(S.rv==="map")stage.replaceChildren(h("div","cmp",controls,ba,key(),diagram(own.map,replay,true,own)));
 else{
  const pairs=replay.pagePairs||[],select=h("select","page-pairs");select.setAttribute("aria-label",t("改前改后的对应页","Matching pages before and after"));
  S.rpage??=Math.max(0,pairs.findIndex(p=>p.status==="changed"));
  pairs.forEach((p,i)=>{const op=h("option","",`${p.before??"—"} → ${p.after??"—"} · ${p.status==="changed"?t("文字变化","Text changed"):p.status==="unchanged"?p.shifted?t("页码变了，文字没变","Page moved, text unchanged"):t("文字未变","Text unchanged"):t("没找到对应页","No matching page")}`);op.value=i;select.append(op)});select.value=S.rpage;select.onchange=()=>set({rpage:+select.value},true);
  const p=pairs[S.rpage],before=S.ba==="before",n=before?p?.before:p?.after,src=(before?replay.beforeImages:replay.afterImages)?.[n], im=h("img");
  if(src){im.src=src;im.alt=`${before?t("改前","Before"):t("改后","After")}, ${pageNo(n)}`}
  stage.replaceChildren(h("div","cmp",controls,ba,select,h("div","edited",src?im:empty(t("这一页没有图片","No image for this page")))));
 }
 const cards=[x.u,x.z].map((u,j)=>{
  const readings=u.reads.map((r,i)=>h("div","said",h("small","",nth(i)+" · "+LEVEL(r.level)),h("p","quote",r.q||nothing()),verdict(r)));
  return fold(j?t("改后三遍原话","Three readings after"):t("改前三遍原话","Three readings before"),...readings);
 });
 side.replaceChildren(h("h2","",L(x.u.name)),h("p","",whatMoved([x])),...cards);
};
