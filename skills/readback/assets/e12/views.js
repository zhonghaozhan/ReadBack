/* 总览 */
const okN=(x,k)=>x[k].filter(r=>r.status==="complete").length;
/* 主发现：先说三遍都复述到的，再说漏得最多的。只用真实判定拼句 */
function lead(P){
 if(!tops(P).length)return{text:t("没有从摘要里找到可计分的贡献，请检查清单。","No contribution to score was found in the abstract. Check the list."),low:null};
 const U=tops(P),kept=(P.lead||[]).map(i=>unitOf(P,i)).find(u=>count(u).clear===3)||U.find(u=>count(u).clear===3),bad=u=>{const g=count(u);return(g.none+g.error)*10+g.near},low=[...U].sort((a,z)=>bad(z)-bad(a))[0],g=count(low),lost=g.none+g.error;
 const say=u=>P.say?.[u.id],out=[];
 const most=!kept&&LOW(P.score)?[...U].sort((a,z)=>bad(a)-bad(z))[0]:null;
 if(most&&count(most).clear+count(most).near)out.push(t(`读者说得最多的是“${L(most.name)}”。`,`Readers kept the most of “${L(most.name)}”.`));
 if(kept)out.push(say(kept)?t(`三遍都复述了${say(kept).zh}。`,`All three readings retold ${say(kept).en}.`):t(`三遍都复述了“${L(kept.name)}”。`,`All three readings retold “${L(kept.name)}”.`));
 if(!bad(low))return{text:t("每条贡献，三遍都说出了主要意思。","All three readings gave the main idea of every contribution."),low:null};
 const name=say(low)?L(say(low)):t(`“${L(low.name)}”`,`“${L(low.name)}”`);
 const N=n=>["no","one","two","three"][n],rs=n=>n===1?"reading":"readings";
 out.push(lang==="zh"?name+(lost===3?g.error===3?"，三遍都说反了。":g.error?`，${"零一两"[g.none]}遍没提到，${"零一两"[g.error]}遍说反了。`:"，三遍都没提到。":lost===2?(g.clear?"，只有一遍说了出来":"，只有一遍说到一部分")+(g.error===2?"，另外两遍说反了":g.error?"，另外两遍一遍没提到、一遍说反了":"")+"。":lost===1?g.error?"，有一遍说反了。":"，有一遍没提到。":g.near===3?"，三遍都只说到一部分。":`，有${"零一两"[g.near]}遍只说到一部分。`)
  :name+(lost===3?g.error===3?" was retold backwards in all three readings.":g.error?` was left out of ${N(g.none)} ${rs(g.none)} and retold backwards in ${N(g.error)}.`:" never came up.":lost===2?(g.clear?" came up only once":" came up once, and only in part")+(g.error===2?"; the other two readings got it backwards":g.error?"; of the other two readings, one left it out and one got it backwards":"")+".":lost===1?g.error?" was retold backwards in one reading.":" was missing from one reading.":g.near===3?" came through only in part each time.":` came through only in part ${g.near===1?"once":"twice"}.`));
 return{text:out.join(lang==="zh"?"":" "),low};
}
const readOf=P=>[tops(P).filter(u=>bucket(u)==="clear").length,tops(P).length];
function thread(P){const z0=zeroG(tops(P).length?flatMap(P).map(n=>unitOf(P,n.c)).filter(u=>u&&!u.base&&u.role==="contribution"&&bucket(u)==="none").slice(0,1):[]),zA=zeroG(tops(P).length?flatMap(P).map(n=>unitOf(P,n.c)).filter(u=>u&&!u.base&&u.role==="contribution"&&bucket(u)==="none"):[]);const c=tops(P).length?flatMap(P).map(n=>unitOf(P,n.c)).filter(u=>!u.base&&u.role==="contribution"&&bucket(u)==="none"):[],isF=u=>/^发现/.test(flatMap(P).find(m=>m.c===u.id)?.kind?.zh||""),k=c.map(u=>isF(u)?kindOf(P,u.id):t(`“${L(u.name)}”`,`“${L(u.name)}”`)),off=c.find(isF);
 /* 结构是推断出来的时候不谈形状，只说读者在哪一条上断了线 */
 if(P.shape==="inferred"){const U=tops(P).length?flatMap(P).map(n=>unitOf(P,n.c)).filter(u=>u&&!u.up&&!u.base&&u.role==="contribution"):[],q=u=>t(`“${L(u.name)}”`,`“${L(u.name)}”`),part=U.filter(u=>bucket(u)==="near"),n=c.length;
  if(!U.length)return t("点一个方框，看原句和三遍复述。","Select a box to see the source sentence and the three retellings.");
  if(n)return n===1?t(`线索断在${q(c[0])}：三遍里多半${z0.error?z0.none?"没提到或说反了":"说反了":"没提到"}。`,`The thread is lost at ${q(c[0])}: most readings ${z0.error?z0.none?"left it out or got it backwards":"got it backwards":"left it out"}.`):t(`线索断了 ${n} 处，最先断在${q(c[0])}。`,`The thread is lost in ${n} places, first at ${q(c[0])}.`);
  if(part.length)return part.length===1?t(`线索没有断，${q(part[0])}只读到一部分。`,`The thread holds, but ${q(part[0])} came through only in part.`):t(`线索没有断，有 ${part.length} 条只读到一部分，第一条是${q(part[0])}。`,`The thread holds, but ${part.length} points came through only in part, starting with ${q(part[0])}.`);
  return t("线索没有断，每条贡献读者都说了出来。","The thread holds: readers retold every contribution.")}
 if(P.shape==="chain")return off?t(`你的发现一环接一环，断在${kindOf(P,off.id)}。`,`Your findings form a chain. It breaks at ${kindOf(P,off.id)}.`):c.length?z0.error?t(`你的发现一环接一环，但${k[0]}多半${z0.none?"没提到或说反了":"说反了"}。`,`Your findings form a chain, but most readings ${z0.none?"left out or reversed":"reversed"} ${k[0]}.`):t(`你的发现一环接一环，但没人提到${k[0]}。`,`Your findings form a chain, but no reading mentioned ${k[0]}.`):t("你的发现一环接一环，每一环都有人读到。","Your findings form a chain, and every link got through.");
 return c.length?t(`你的发现并排展开，${join(k)}${zA.error?zA.none?"没读到或说反了":"说反了":"没读到"}。`,`Your findings run in parallel. ${join(k)} was ${zA.error?zA.none?"missed or reversed":"reversed":"missed"}.`):t("你的发现并排展开，每一条都有人读到。","Your findings run in parallel, and every one got through.")}
function home(){
 const F=cur(),P=F?.paper,name=peerName(),A=measure(own.spine),B=P?measure(P.spine):null,pk=m=>Math.max(...m.rows.map(r=>r.value)),max=Math.max(pk(A),B?pk(B):0),ms=B?[A,B]:[A],Z=own.score;
 if(!ms[S.side]?.rows.some(r=>r.page===S.page)){S.side=0;S.page=A.rows.find(r=>r.value===pk(A)).page}
 if(!home.run){home.run=true;S.run=!calm}
 const top=A.rows.find(r=>r.value===pk(A)),r=ms[S.side].rows.find(r=>r.page===S.page),names=join(r.list.map(fig)),y=stage.querySelector(".home")?.scrollTop||0;
 const sayz=(S.side?name+"，":"")+(r.list.length?S.back?`第 ${r.page} 页要往回翻，去找${names}。`:`读到第 ${r.page} 页，提到过但还没出现的有${names}。`:S.back?`第 ${r.page} 页不用往回翻。`:`读到第 ${r.page} 页，提到过的图表都已经出现。`);
 const saye=(S.side?name+": ":"")+(r.list.length?S.back?`from page ${r.page}, readers turn back to find ${names}.`:`by page ${r.page}, ${names} ${r.list.length>1?"have":"has"} been mentioned but not shown.`:S.back?`no turning back on page ${r.page}.`:`by page ${r.page}, every figure mentioned has been shown.`);
 const down=()=>stage.querySelector(".second").scrollIntoView({block:"start",behavior:calm?"auto":"smooth"}),show=o=>{down();S.lock=null;lock(o)},node=(sd,Q,id)=>b("link",kindOf(Q,id),()=>show({side:sd,id:sd+id,unit:id}));
 const five=Z&&P&&PROBE.five(own)&&PROBE.five(P)?[own,P].map(q=>q.story.filter(x=>okN(x,"quick")>1).length):null,T=Z?lead(own):null;
 const verdict=h("div","verdict",...(X.intake||[]).filter(i=>i.key).map(i=>h("div","notice",h("p","",L(i)),ask(L(i.fix)))),
  Z?h("div","score"+(LOW(Z)?" low":""),h("b","",half(Z)),h("span","",outOf(Z,"　")+RB())):null,
  Z?beatsP(own):null,
  Z?scale(P?.score?[[Z,t("你的论文","Your paper"),"me"],[P.score,MATE(),"it"]]:[[Z,t("你的论文","Your paper"),"me"]]):null,
  Z?h("p","soft cap",t("与参考论文对比","Reference distribution"),b("link",t("查看评分依据","How this is scored"),explain)):null,
  Z&&P?.score?h("p","mate",h("b","",MATE()),t(` ${[name,F.venue].filter(Boolean).join("，")}，ReadBack 评分 ${inline(P.score)}${beatsLine(P)?"，"+beatsLine(P):""}`,`: ${[name,F.venue].filter(Boolean).join(", ")}, ReadBack Score ${inline(P.score)}${beatsLine(P)?", "+lc(beatsLine(P)):""}`),b("link",Z.raw===P.score.raw?t("看各自漏了什么","See what each lost"):t("看分差从哪里来","See where the gap comes from"),()=>jump({view:"peers",pv:"sum",rows:false,seg:null}))):null,
  Z?h("p","lead",T.text):null,
  five?h("p","",t("光看同样的三遍速读复述，","Checked against the same three retellings, the "),b("link",t("五个问题","five questions"),()=>jump({view:"five"})),t(`里你的论文至少两遍说清了 ${five[0]} 个，${name} 至少两遍说清了 ${five[1]} 个。不影响 ReadBack 评分。`,`: ${five[0]} in full in at least two retellings for your paper, ${five[1]} for ${name}. This does not affect the ReadBack Score.`)):null,
  Z&&T.low?h("p","acts",b("link",/^发现/.test(flatMap(own).find(m=>m.c===T.low.id)?.kind?.zh||"")?t(`看${kindOf(own,T.low.id)}漏在哪里`,`See how ${kindOf(own,T.low.id)} was lost`):t("看这条漏在哪里","See where it was lost"),()=>show({side:"a",id:"a"+T.low.id,unit:T.low.id})),b("link",t("看脉络图","See the structure"),down)):null,
  P?null:offer());
 list.replaceChildren();side.replaceChildren();
 const readers=v=>{S.rd=v;S.read=v;recolor();if(S.lock)panel();stage.querySelectorAll(".readers button").forEach((e,i)=>e.setAttribute("aria-pressed",String((i?i-1:null)===S.rd)))};
 stage.replaceChildren(h("div","home",h("section","first",verdict,
   h("div","line",h("h2","",pk(A)?S.back?t(`读到第 ${top.page} 页，要往回翻 ${top.value} 页找图。`,`On page ${top.page}, readers turn back ${many(top.value,"page")} to find a figure.`):t(`${S.skip?"不算引言，":""}读到第 ${top.page} 页，已经提到 ${top.value} 张还没出现的图表。`,`${S.skip?"Leaving out the introduction, by":"By"} page ${top.page}, ${top.value===1?'1 figure or table has':top.value+' figures and tables have'} been mentioned but not shown.`):t("图表都在提到的那页前后，不用翻找。","Every figure sits close to where it is mentioned.")),
    h("div","ctl",seg([[false,t("等着看的图","Still to come")],[true,t("往回翻的图","Looking back")]],S.back,v=>set({back:v,page:null,run:false})),S.back?null:b("link",S.skip?t("把引言算回来","Count the introduction"):t("不算引言里的预告","Leave out the introduction"),()=>set({skip:!S.skip,page:null,run:false})),b("link play",S.run?t("停止动画","Stop"):t("重播动画","Replay"),()=>set({run:!S.run}))),
    h("div","pair",h("div","",who(own),chart(A,0,max)),P?h("div","",who(P,F),chart(B,1,max)):null),h("p","say",t(sayz,saye.charAt(0).toUpperCase()+saye.slice(1))))),
  own.units.length?h("section","second",h("h2","",thread(own)),
   h("div","tools",h("div","readers",seg([[null,t("三遍合看","All three")],...[0,1,2].map(i=>[i,nth(i)])],S.rd,readers)),key(b("link",t("重播","Replay"),pulse),b("link",t("导出图片","Export image"),exportPng))),
   h("div","maps",h("div","col",who(own),diagram(own.map,own,true)),P?h("div","col",who(P,F),diagram(P.map,P,false)):null)):null));
 if(Z&&!home.seen){const o=new IntersectionObserver(e=>{if(e.some(x=>x.isIntersecting)){o.disconnect();if(!home.seen){home.seen=true;pulse()}}},{root:innerWidth>900?stage.querySelector(".home"):null,threshold:.35});o.observe(stage.querySelector(".maps .map"))}
 stage.querySelector(".home").scrollTop=y;
}
/* 读者复述 */
function retell(keep){
 if(!own.units.length){list.replaceChildren(h("p","lead",t(`只完成了 ${own.summaries.length} 遍速读，还没有核对。`,`Only ${own.summaries.length} readings finished, and nothing has been checked yet.`)));const i=Math.min(S.read??0,own.summaries.length-1);
  side.replaceChildren(h("h2","",t("已经读完的复述","Finished readings")),seg(own.summaries.map((_,k)=>[k,nth(k)]),i,k=>set({read:k},true)),h("p","quote gap",inZh()?own.zh[i]:own.summaries[i]));return paper({},keep)}
 const one=(u,c)=>{const e=item(L(u.name),null,u.id===S.unit,()=>set({unit:u.id,read:null}));if(c){e.classList.add("kid",bucket(u));e.title=WORD(bucket(u),count(u))+(u.base?t("，已计入上一条",", counted above"):"")}return e},g=k=>tops(own).filter(u=>bucket(u)===k).flatMap(u=>[one(u),...under(own,u.id).map(x=>one(x,1))]),cnt=k=>tops(own).filter(u=>bucket(u)===k).length;
 list.replaceChildren(h("div","score"+(LOW(own.score)?" low":""),h("b","",half(own.score)),h("span","",outOf(own.score,"　")+RB())),...["none","near","clear"].map(k=>group(WORD(k,zeroG(tops(own).filter(u=>bucket(u)===k))),g(k),cnt(k))));
 const u=unitOf(own,S.unit),i=S.read??best(u),r=u.reads[i];
 side.replaceChildren(h("h2","",L(u.name)),h("p","soft",tally(u)),passSwitch(i,"read"),marked(inZh()?own.zh[i]:own.summaries[i],inZh()?null:r.q),inZh()&&r.q?h("p","said",h("small","",t("对应的英文原话","Original English")),h("mark","",r.q)):"",r.q?"":h("p","soft gap",nothing()),verdict(r),fold(t("核对的是哪句","What was checked"),h("p","soft",u.text),h("p","quote","“"+u.src+"”")),own.full.length?fold(t("通读全文后怎么说","After reading the full paper"),h("p","quote",inZh()?own.fullzh[i]:own.full[i])):"",feedback(u.id+i));
 paper(u.hits,keep,u.spots,u.more);
 if(u.more&&Object.keys(u.more).length)side.querySelector(".tabs")?.before(h("p","soft marks",h("i","k1"),t("直接讲到","States it"),h("i","k2"),t("相关细节","Related detail")));
 if(own.searched==="skim")side.querySelector(".tabs")?.before(h("p","soft scope",t("原文位置只在题目、摘要、引言、结论和图注里找过。","Places were looked for in the title, abstract, introduction, conclusion and captions only.")));
}
/* 五个问题 */
const ASK=i=>[t("要解决什么问题","What problem it solves"),t("用了什么方法","What method it uses"),t("核心贡献是什么","What the main contribution is"),t("关键证据是什么","What the key evidence is"),t("适用边界在哪里","Where it applies")][i];
const blank=(title,why,say)=>{list.replaceChildren(h("p","lead",title));side.replaceChildren();stage.replaceChildren(h("div","cmp",empty(title,why,say)))};
function five(keep){
 if(!own.story.length)return blank(t("五个问题还没测。","The five questions have not been run."),t("快速版不含这一项。想看的话，让 ReadBack 完整读一遍。","The quick version does not include this. Ask ReadBack for a full read to see it."),t("用 ReadBack 完整读一遍我的论文","Use ReadBack to do a full read of my paper"));
 const all=own.story.reduce((a,x)=>a+okN(x,"quick"),0),measured=PROBE.five(own),complete=(q,k)=>q[k]?.length===3&&q[k].every(probeKnown);
 list.replaceChildren(h("p","lead",!measured?t("有几次检查没有结果，所以不算总数。","Some checks have no result, so there is no total."):all===15?t("三遍速读，五个问题都说清楚了。","All three retellings covered the five questions in full."):t(`拿五个问题检查三遍速读复述，15 次里说全了 ${all} 次。`,`Checked against the three retellings, ${all} of 15 checks were complete.`)),...own.story.map((x,i)=>item(ASK(i),!complete(x,"quick")?t("有检查没有结果","Some checks have no result"):okN(x,"quick")===3?null:t(`三遍里说全 ${okN(x,"quick")} 遍`,`${okN(x,"quick")} of 3 complete`),x.id===S.q,()=>set({q:x.id}))));
 const x=own.story.find(q=>q.id===S.q),k=S.qfull?"full":"quick",n=okN(x,k),st={partial:t("没说全","incomplete"),error:t("说错了","wrong"),omitted:t("没提到","not mentioned")},W=S.qfull?[own.full,own.fullzh]:[own.summaries,own.zh];
 side.replaceChildren(h("h2","",L(x.answer)),h("p","soft",fiveMethod(S.qfull)),h("p","soft",!complete(x,k)?t("这个问题有检查没有结果。","Some checks for this question have no result."):n===3?t("三遍都说全了。","Complete in all three readings."):t(`三遍里说全 ${n} 遍。`,`Complete in ${n} of 3 readings.`)),seg([[false,t("只速读","Skim")],[true,t("通读全文","Full read")]],S.qfull,v=>set({qfull:v},true)),
  ...x[k].map((r,i)=>h("div","said",h("small","",nth(i)+(st[r.status]?t("，",", ")+st[r.status]:"")),h("p","quote",r.quote||nothing()),h("p","soft",L(r.reason)))),
  fold(S.qfull?t("通读后的完整复述","Full-read summaries"):t("速读后的完整复述","Skim summaries"),b("link",inZh()?t("看英文原话","English original"):t("看中文","Chinese version"),()=>set({zh:!inZh()},true)),...W[inZh()?1:0].map((w,i)=>h("div","said",h("small","",nth(i)),w))),feedback(x.id+k));
 paper(x.hits,keep);
}
/* 主张与图表 */
const MODE=()=>[["visual",t("只看图","Figures only")],["quick",t("速读","Skim")],["full",t("通读","Full read")]],ST=k=>({complete:t("讲全了","Complete"),partial:t("没讲全","Incomplete"),omitted:t("没提到","Not mentioned"),error:t("读错了","Misread"),unknown:t("判断不了","Cannot tell")})[k];
function claims(keep){
 if(!own.claims.length)return blank(t("只看图还没测。","The figures-only reading has not been run."),t("快速版不含这一项。想看的话，让 ReadBack 完整读一遍。","The quick version does not include this. Ask ReadBack for a full read to see it."),t("用 ReadBack 完整读一遍我的论文","Use ReadBack to do a full read of my paper"));
 const c=own.claims.find(x=>x.id===S.claim)||own.claims[0],F=S.figure&&!S.claimPage?S.figure:c.exhibits[0],e=own.exhibits.find(x=>x.id===F),k=c.checks[S.mode],m=own.modes.find(x=>x.id===S.mode),n=own.modes.find(x=>x.id==="visual");
 list.replaceChildren(h("p","lead",n.complete?t(`只看图，${n.total} 条主张能讲全 ${n.complete} 条。`,`From figures alone, ${n.complete} of ${n.total} claims came through in full.`):t(`只看图，${n.total} 条主张没有一条讲得全。`,`From figures alone, none of the ${n.total} claims came through in full.`)),...own.claims.map(x=>{const q=item(L(x.name),null,x.id===c.id,()=>set({claim:x.id,figure:null,claimPage:false}));q.dataset.claim=x.id;return q}));
 if(S.claimPage)paper(c.hits,keep);else{
  const im=h("img");im.src=e.image;im.alt=e.caption;const z=b("zoomer",im,()=>zoom(e,own));z.setAttribute("aria-label",t("放大","Zoom in")+" "+fig(e.id));
  stage.replaceChildren(h("div","figs",h("div","rail",...own.exhibits.map(x=>{const q=b(x.id===F?"on":"","",()=>set({figure:x.id})),i=h("img");i.src=x.image;i.alt="";q.append(i,h("span","",figS(x.id)));q.dataset.fig=x.id;q.setAttribute("aria-label",fig(x.id));return q})),
   h("div","plate",h("figure","",z,h("p","soft",cited(e)),own.claims.some(x=>x.exhibits.includes(F))?"":h("p","soft",t("没有哪条主张靠这张图。","No claim rests on this one."))))));
 }
 const parts=k.parts||{},Q=[["direction",t("结论","Finding")],["metric",t("数字","Measure")],["condition",t("前提","Condition")]],fix=L(k.suggestion)||L(c.suggestion),cn=/[\u4e00-\u9fff]/.test(k.quote);
 side.replaceChildren(h("h2","",L(c.name)),h("p","soft",t("靠"+join(c.exhibits.map(fig))+" 支撑。","Supported by "+join(c.exhibits.map(fig))+". "),b("link",S.claimPage?t("回到图","Back to the figure"):t(`看第 ${c.page} 页原句`,`Source on page ${c.page}`),()=>set({claimPage:!S.claimPage,figure:null}))),
  seg(MODE(),S.mode,v=>set({mode:v},true)),h("div","said",h("small","",t("读者的话","Reader’s words")+(cn&&lang==="en"?" (original in Chinese)":"")),h("p","quote",k.quote||nothing())),
  h("div","why",h("p","",h("b","",ST(k.status)+t("。",". ")),L(k.reason)),fold(t("要讲到哪三点","The three parts needed"),...Q.map(([p,w])=>h("div","need",h("div","soft",w+(parts[p]?t("，说到了",", covered"):t("，没说到",", missing"))),L(c[p]))))),
  k.status==="complete"||!fix?"":h("div","fix",h("small","",t("可以检查","Worth checking")),fix),
  fold(t(`读者还有 ${m.unknowns.length} 个疑问`,`${many(m.unknowns.length,"open question")} from the reader`),...m.unknowns.map(x=>h("p","",L(x)))),fold(t("这种读法的完整复述","Full summary from this reading"),h("p","",m.reading)),feedback(c.id+S.mode));
}
function wire(){
 wires.replaceChildren();if(S.view!=="claims"||S.claimPage||innerWidth<=900||!own.claims.length)return;const o=$("app").getBoundingClientRect(),A=list.getBoundingClientRect(),now=(own.claims.find(c=>c.id===S.claim)||own.claims[0]).id;
 own.claims.forEach(c=>c.exhibits.forEach(f=>{const a=list.querySelector(`[data-claim="${c.id}"]`)?.getBoundingClientRect(),z=stage.querySelector(`[data-fig="${f}"]`)?.getBoundingClientRect();if(!a||!z)return;
  const y=a.top+a.height/2;if(y<A.top||y>A.bottom)return;const x1=a.right-o.left+2,x2=z.left-o.left-4,y1=y-o.top,y2=z.top+z.height/2-o.top,on=c.id===now;
  const p=s("path",{d:`M${x1} ${y1}C${x1+60} ${y1} ${x2-50} ${y2} ${x2} ${y2}`,class:(on?"on":"")+(on&&c.checks[S.mode].status!=="complete"?" dash":"")});on?wires.append(p):wires.prepend(p)}));
}
/* 同类论文：一、分差从哪里来 */
const LV=["full","part","none","reversed"];
function split(P,name,me){
 const z=P.score,pid=me?"own":S.peer,bar=h("div","bar3"),zero=[];bar.setAttribute("role","group");bar.setAttribute("aria-label",name);
 LV.forEach(k=>{const n=z.n[k];if(!n){if(k!=="reversed")zero.push(`${LEVEL(k)} 0`);return}
  const wide=n/z.of>=.07,on=S.seg===k&&S.rows,e=b("l-"+k,wide?String(n):"",()=>set({rows:true,seg:on?null:k,cell:null},true),on);e.style.flexGrow=n;e.setAttribute("aria-label",t(`${name}，${LEVEL(k)} ${n} 次，点开看是哪几次`,`${name}: ${LEVEL(k)}, ${n} of ${z.of}. Show which`));if(!wide)zero.push(`${LEVEL(k)} ${n}`);bar.append(e)});
 return h("div","split",h("div","who",b("nm",name,()=>set({rows:!S.rows,seg:null},true)),h("span","soft",BAND(z.band)),h("strong",LOW(z)?"low":"",half(z),LOW(z)?null:h("small",""," / 10"))),bar,
  h("p","sum",h("span","",t(`${z.points} 条贡献 × 3 遍 = ${z.of} 次`,`${z.points} contributions × 3 readings = ${z.of}`)),zero.length?h("span","",zero.join(t("，",", "))):null,h("span","",LOW(z)?t(`折合 ${z.got} / ${z.of}`,`Credit ${z.got} / ${z.of}`):t(`折合 ${z.got} / ${z.of}，即 ${z.raw.toFixed(2)}，显示为 ${half(z)}`,`Credit ${z.got} / ${z.of}; 10 × ${z.got} ÷ ${z.of} = ${z.raw.toFixed(2)}, shown as ${half(z)}`))));
}
/* 差异说明：只由原始判定拼成 */
function whyGap(A,name){
 const one=(P,who,zh)=>{const U=tops(P).filter(u=>u.reads.some(r=>r.v===0)),a=P.score.n.none,r=P.score.n.reversed,n=a+r,W=U.map(u=>t(`“${L(u.name)}”`,`“${L(u.name)}”`));
  return n?t(`${who}有 ${[a&&`${a} 次未传达`,r&&`${r} 次说反了`].filter(Boolean).join("、")}，${U.length>1?"分别是":n>1?"都是":"是"}${join(W)}。`,`${who} has ${[a&&many(a,"absent judgment"),r&&many(r,"reversed judgment")].filter(Boolean).join(" and ")}, ${n>1&&U.length===1?"all ":""}on ${join(W)}.`):t(`${who}的 ${P.score.points} 条贡献，每遍都至少说到了一部分。`,`Every reading of ${zh} conveyed at least part of all ${P.score.points} contributions.`)};
 return one(own,t("你的论文","Your paper"),"your paper")+t(""," ")+one(A,name+t(" ",""),name);
}
function ledger(P,me){
 const pid=me?"own":P.id,mk=(u,ghost)=>{
  const hit=u.reads.some(r=>!S.seg||r.level===S.seg),open=S.cell&&S.cell.p===pid&&S.cell.u===u.id;
  const cells=h("span","cells",...u.reads.map((r,i)=>{const on=open&&S.cell.i===i,e=b("l-"+r.level+(S.seg&&r.level!==S.seg?" off":""),CREDIT[r.level],()=>set({cell:on?null:{p:pid,u:u.id,i},read:i},true),on);e.setAttribute("aria-label",`${L(u.name)}, ${nth(i)}, ${LEVEL(r.level)}`);e.setAttribute("aria-expanded",String(!!on));e.dataset.cell=pid+u.id+i;return e}));
  const row=h("div","pt"+(ghost?" ghost":"")+(hit?"":" off"),h("div","pn",b("",L(u.name),()=>jump({view:"home",go:{side:me?"a":"b",id:(me?"a":"b")+u.id,unit:u.id}})),ghost?h("small","",u.up?t("子论点，已计入上一条","Sub-point, counted above"):t(`已计入${kindOf(P,u.base)}`,`Counted under ${kindOf(P,u.base)}`)):null),cells);
  if(!open)return[row];const r=u.reads[S.cell.i];
  return[row,h("div","proof",h("small","",`${nth(S.cell.i)}${t("，",", ")}${LEVEL(r.level)}${r.level==="part"?t("，记 0.5",", 0.5"):r.level==="full"?t("，记 1",", 1"):t("，记 0",", 0")}`),r.q?h("p","quote","“"+r.q+"”"):h("p","soft",nothing()),L(r.why)?h("p","",L(r.why)):h("p","",t("主要意思说到了。","The main idea came through.")),L(r.cond)?h("p","cond",t("漏掉的必要条件：","Missing condition: ")+L(r.cond)):null,h("small","",t("论文摘要原句","From the abstract")),h("p","quote","“"+u.src+"”"),me&&Object.keys(u.hits).length?h("p","",b("link",t("在论文里看","See it in the paper"),()=>jump({view:"retell",unit:u.id,read:S.cell?.i??null}))):null)];
 };
 return h("div","ledger",h("h3","",me?t("你的论文","Your paper"):L(P.short),h("span","cells soft",..."123".split("").map(x=>h("span","",x)))),...tops(P).flatMap(u=>{
  const K=under(P,u.id),k=pid+u.id,main=mk(u);if(!K.length)return main;const open=S.unfold[k]||K.some(x=>S.cell?.p===pid&&S.cell.u===x.id);
  main[0].querySelector(".pn").append(b("fold2",open?t("收起","Hide"):t(`另有 ${K.length} 条已计入`,`${K.length} more counted here`),()=>{S.unfold[k]=!open;if(open&&K.some(x=>S.cell?.u===x.id))S.cell=null;draw(true)}));main[0].querySelector(".fold2").setAttribute("aria-expanded",String(!!open));
  return[...main,...(open?K.flatMap(x=>mk(x,true)):[])]}));
}
function head(P,name,me){const z=P.score;return h("div","hd"+(me?"":" it"),h("div","who",h("b","",name),h("span","soft",BAND(z.band)),h("strong",LOW(z)?"low":"",half(z),LOW(z)?null:h("small",""," / 10"))),beatsP(P),
 h("p","sum",h("span","",t(`${z.points} 条贡献 × 3 遍 = ${z.of} 份，留下 ${z.got} 份，占 ${rate(z)}`,`${z.points} contributions × 3 readings = ${z.of} shares. ${z.got} survive, or ${rate(z)}`))))}
const tint=(k,x)=>h("span","",h("i",k),x);
function gap(P,name){
 /* 两篇各画一张单篇的图，并排放。总高度一样，都代表各自的 100% */
 const me=ME(),H=Math.max(tops(own).length,tops(P).length)*46,col=(Q,w,pid,W)=>h("div","fcol",head(Q,w,pid==="own"),flow(tops(Q),Q.score,W,u=>openCell(pid,u),H).svg);
 const chart=wear((e,W)=>{const two=W>=760,w=two?Math.floor((W-48)/2):W;e.classList.toggle("duo",two);e.classList.toggle("fresh",!gap.seen&&!calm);gap.seen=true;e.replaceChildren(col(own,me,"own",w),col(P,name,P.id,w))});
 return h("section","part",h("h3","",t("ReadBack 评分的差距从哪里来","Where the ReadBack gap comes from")),
  h("p","soft hint",t("左边是论文写下的，右边是读者说出来的。说到一部分的，一半进了复述，一半磨掉了。两张图一样高，各自代表 100%。点一条看原话。","What the paper says is on the left, what readers retold is on the right. A partial mention counts half as retold and half as worn away. Both charts have the same height, each standing for 100%. Select a line to see the words.")),
  chart,h("p","say2",whyGap(P,name)),
  h("p","acts",b("link",S.rows?t("收起逐条判定","Hide the judgments"):t("逐条看三遍","See each reading"),()=>set({rows:!S.rows,seg:null,cell:null},true)),S.rows?h("span","legend in1",...LV.filter(k=>k!=="reversed"||own.score.n.reversed||P.score.n.reversed).map(k=>b("lg"+(S.seg===k?" on":""),h("i","l-"+k),()=>set({seg:S.seg===k?null:k,cell:null},true),S.seg===k)).map((e,i)=>{const k=LV[i];e.append(`${LEVEL(k)} ${CREDIT[k]}`);return e})):null),
  S.rows?h("div","two",ledger(own,true),ledger(P,false)):null);
}
/* Additional reading probes share evidence, not the main-score denominator. */
function verdict2(P=own){
 const F=PROBE.five(P),G=PROBE.figs(P),U=tops(P),n=U.length,lost=U.filter(u=>count(u).clear<3).length;
 if(!F||!G||!n||!P.score){const out=[];
  if(F)out.push(t(`拿五个问题检查三遍速读复述，15 次里说全 ${F.full} 次${F.part?`、说到一部分 ${F.part} 次`:""}。`,`Across 15 checks of the three skim retellings, ${F.full} were complete${F.part?` and ${F.part} partial`:""}.`));
  if(P.score)out.push(t(`${n} 条独立贡献里，${lost} 条未能每遍都说全。`,`${lost} of ${n} independent contributions did not come through in full every time.`));
  if(G)out.push(t(`只看图表和图注，${G.of} 条主张中讲全 ${G.full} 条${G.part?`、部分 ${G.part} 条`:""}。`,`Figures and captions alone carried ${G.full} of ${G.of} claims in full${G.part?` and ${G.part} in part`:""}.`));
  return out.join(t(""," "))}
 /* 先下结论：主线传到没有，亏在哪里。五个问题是事后拿同样三遍复述核对的 */
 const N=()=>[t("问题","the problem"),t("方法","the method"),t("贡献","the contribution"),t("证据","the evidence"),t("边界","the scope")],bad=P.story.map((x,i)=>okN(x,"quick")<2?i:-1).filter(i=>i>=0),figs=G.full*2<G.of,gap=[lost&&t("具体贡献","individual contributions"),figs&&t("图表","the figures")].filter(Boolean);
 const one=bad.length?t(`三遍复述里，${join(bad.map(i=>N()[i]))}多半没说全。`,`Across the three retellings, ${join(bad.map(i=>N()[i]))} mostly did not come through in full.`):F.full===F.of?t("问题、方法、贡献、证据和边界，三遍复述里都说清楚了，论文的主线传到了。","All three retellings covered the problem, method, contribution, evidence and scope, so the main line got through."):t("五个问题在复述里大多说清楚了，论文的主线传到了。","The retellings covered most of the five questions, so the main line got through.");
 const c=lost?t(`${n} 条贡献里有 ${lost} 条没能每遍都说全`,`${lost} of ${n} contributions did not come through in full every time`):t(`${n} 条贡献三遍都说全了`,`all ${n} contributions came through in full every time`),g=G.full?t(`只看图表和图注，${G.of} 条主张能讲全 ${G.full} 条`,`figures and captions alone carry ${G.full} of ${G.of} claims in full`):t(`只看图表和图注，${G.of} 条主张没有一条讲得全`,`figures and captions alone carry none of the ${G.of} claims in full`);
 return one+(lang==="zh"?(gap.length?(bad.length?"另外，":"亏在"+gap.join("和")+"上："):"")+c+"；"+g+"。":" "+(gap.length?(bad.length?"Also, ":`The loss is in ${join(gap)}: `):"")+(gap.length?c:c.replace(/^./,x=>x.toUpperCase()))+", and "+g+".")}
function probes(P=null,name=""){
 const papers=[[own,t("你的论文","Your paper")],...(P?[[P,name]]:[])],keys=['five','figs'],has=keys.some(k=>papers.some(([q])=>PROBE[k](q)));
 if(!has)return null;
 const line=(q,w,k,i)=>{const x=PROBE[k](q),track=h('span','mt'),fill=h('i',i?'it':'me');fill.style.width=(x?x.v:0)+'%';track.append(fill);
  if(!x)track.classList.add('unmeasured');
  const detail=!x?t('没有结果','No result'):k==='five'?t(`核对 ${x.of} 次，说全 ${x.full} 次，部分 ${x.part} 次；折合 ${x.n}/${x.of}`,`${x.of} checks: ${x.full} complete, ${x.part} partial; credit ${x.n}/${x.of}`):t(`${x.of} 条主张，讲全 ${x.full} 条，部分 ${x.part} 条；折合 ${x.n}/${x.of}`,`${x.of} claims: ${x.full} complete, ${x.part} partial; credit ${x.n}/${x.of}`);
  const node=h('div','dl '+(i?'it':'me'),h('span','',w),h('b','',x?Math.round(x.v)+'%':'–'),track,h('small','',detail));node.dataset.probe=k;node.dataset.paper=i?'peer':'own';return node};
 const group=k=>h('div','probe',h('h4','',k==='five'?t('五个问题','Five questions'):t('只看图','Figures only')),h('p','soft',k==='five'?fiveMethod():t('不看正文，只看图表和图注，检查每条主张有没有讲清。不影响 ReadBack 评分。','Claims are checked from figures and captions alone. This does not affect the ReadBack Score.')),
  ...papers.map(([q,w],i)=>line(q,w,k,i)),PROBE[k](own)?h('p','',b('link',k==='five'?t('看五个问题','See the questions'):t('看主张与图表','See claims and figures'),()=>jump(k==='five'?{view:'five'}:{view:'claims',mode:'visual'}))):null);
 return h('section','part probes',h('h3','',t('另外两项检查','Two more checks')),
  h('p','say2',verdict2()),h('div','two',...keys.map(group)));
}
/* 三、能从这篇学什么：双向观察 */
function learn(P,name){
 const has=Q=>Q.good&&Q.hard;if(!has(own)&&!has(P))return null;
 const go=(Q,sd)=>ids=>h("span","acts",...ids.map(id=>b("link",t(`看${kindOf(Q,id)||"这一条"}`,`See ${kindOf(Q,id)||"this point"}`)+(id.includes(".")?t("的子论点"," sub-point"):""),()=>jump({view:"home",go:{side:sd,id:sd+id,unit:id}}))));
 const col=(Q,w,sd)=>has(Q)?h("div","",h("h4","",w),h("small","",t("容易被复述","Easy to retell")),h("p","",L(Q.good[0])),go(Q,sd)(Q.good[1]),h("small","",t("容易漏掉","Easy to lose")),h("p","",L(Q.hard[0])),go(Q,sd)(Q.hard[1])):null;
 return h("section","part",h("h3","",t(`和 ${name} 互相参照`,`Side by side with ${name}`)),h("div","two",col(own,ME(),"a"),col(P,name,"b")),
  h("p","",b("link",t("逐图对照","Compare figures"),()=>set({pv:"figs"}))));
}
/* 逐图对照：按图表的作用配对，不按图号 */
function sideBySide(p){
 const P=p.paper,A=own.exhibits,B=P.exhibits,i=Math.min(S.fa,A.length-1),e=A[i],same=B.findIndex(x=>e.role!=="unconfirmed"&&x.role===e.role),j=S.fz==null||S.fz<0?same:Math.min(S.fz,B.length-1),z=B[j];
 const R=x=>x.role?L(X.roles[x.role]):"",uses=(Q,f)=>flatMap(Q).filter(n=>n.f.includes(f)).map(n=>L(unitOf(Q,n.c)?.name));
 const pg=(E,k,fn,x)=>{const a=b("link",t("上一张","Previous"),()=>fn(k-1)),c=b("link",t("下一张","Next"),()=>fn(k+1));a.disabled=k<=0;c.disabled=k>=E.length-1;return h("div","pager",a,h("span","soft",x?`${figS(x.id)}${t("，",", ")}${R(x)}`:t("未选","None")),c)};
 const col=(w,Q,E,k,fn,x)=>{if(!x)return h("section","",h("h3","",w),pg(E,-1,()=>fn(0),null),h("p","soft",t(`${w} 没有“${R(e)}”这类图表，可以用“下一张”自己选。`,`${w} has no “${R(e).toLowerCase()}” figure. Use Next to pick one yourself.`)));const im=h("img");im.src=x.image;im.alt=x.caption;const bt=b("zoomer",im,()=>zoom(x,Q===own?own:null));bt.setAttribute("aria-label",t("放大","Zoom in")+" "+fig(x.id));const u=uses(Q,x.id);
  return h("section","",h("h3","",w),pg(E,k,fn,x),bt,u.length?h("p","",h("small","soft",t("支撑：","Supports: ")),u.join(t("；","; "))):null,h("p","quote cap1",x.caption))};
 return h("div","",h("p","soft gap",t("按图表的作用配对。翻你的图，右边会跟着换成同一类。","Figures are paired by what they do. Turn yours, and the other side follows.")),h("div","twin",col(t("你的论文","Your paper"),own,A,i,k=>set({fa:k,fz:null},true),e),col(L(P.short),P,B,j,k=>set({fz:k},true),z)));
}
function peersView(){
 const p=cur();if(!p)return blank(t("还没有对照论文。","No comparison paper yet."),null,null);
 const P=p.paper,name=peerName(),A3=peers.filter(x=>x.paper&&x.paper.units.length).slice(0,3),R3=peers.filter(x=>x.decision==="Reject").slice(0,3),F3=peers.filter(x=>x.decision==="Findings"&&!x.paper).slice(0,3),demo=X.choice?.set!=="automatic",C=X.choice||{};
 const meta=(x,extra)=>[x.venue,x.mean?t("审稿均分 ","Mean review ")+x.mean.toFixed(1):"",extra].filter(Boolean).join(t("，",", "));
 const pick1=x=>{const on=x===p,e=item(L(x.paper.short),meta(x,RB()+" "+inline(x.paper.score)),on,()=>set({peer:x.id,fz:null,cell:null,seg:null,read:null,lock:null}));return e},link=x=>{const a=h("a","",x.short||x.title.split(":")[0]);a.href=x.url;a.target="_blank";a.rel="noopener noreferrer";a.title=x.title;return h("div","ref",a,h("small","",meta(x)))};
 list.replaceChildren(h("p","lead",demo?t("点名字切换对照论文。","Pick a name to switch papers."):C.near===1?t("足够相近的录用论文只有 1 篇，读了它，和它对照。","One accepted paper was close enough. It was read, and yours is compared with it."):C.ok===C.near?t(`读了最相近的 ${C.near} 篇录用论文，和评分最高的一篇对照。`,`The ${C.near} most similar accepted papers were read. Yours is compared with the one that scored highest.`):t(`读了最相近的 ${C.near} 篇录用论文，${C.ok} 篇有分数。对照的是复述最完整的一篇。`,`The ${C.near} most similar accepted papers were read, and ${C.ok} got a score. The one retold most completely is compared here.`)),C.origin?h("p","soft origin",t(C.origin.zh,C.origin.en)):null,h("div","group",h("h3","",t(`已读 ${A3.length} 篇`,`Read: ${A3.length}`)),...A3.map(pick1)),R3.length&&!demo?h("div","group",h("h3","",t("未录用，只列出，不分析","Not accepted, listed only")),...R3.map(link)):null,F3.length?h("div","group",h("h3","",t("Findings，只列出，不分析","Findings, listed only")),...F3.map(link)):null);
 const a=h("a","link",t("论文主页","Paper page"));a.href=p.url;a.target="_blank";a.rel="noopener noreferrer";
 const pick=seg([["sum",t("总览","Overview")],["figs",t("逐图对照","Figures")]],S.pv,v=>set({pv:v}));pick.classList.add("pick");const y=stage.querySelector(".cmp")?.scrollTop||0,same=draw.last==="peers"&&peersView.of===S.peer+S.pv;peersView.of=S.peer+S.pv;
 /* 右栏让给两张图，读者的复述放到页面下面 */
 const c=S.cell,i=S.read??0,mine=c?.p==="own",Q=mine?own:P,q=c?unitOf(Q,c.u)?.reads[i]?.q:null;
 const said=h("section","part said2",h("h3","",mine?t("读者怎么复述你的论文","How readers retold your paper"):t(`读者怎么复述 ${name}`,`How readers retold ${name}`)),p.similarity&&!mine?h("p","soft",t(`相似度 ${p.similarity.toFixed(2)}，共同的词：${join(p.terms)}`,`Similarity ${p.similarity.toFixed(2)}. Shared words: ${p.terms.join(", ")}`)):null,passSwitch(i,"read",o=>{if(o.read!=null&&S.cell)o.cell={...S.cell,i:o.read};set(o,true)}),marked(inZh()?Q.zh[i]:Q.summaries[i],inZh()?null:q),Q.full.length?fold(t("通读全文后怎么说","After reading the full paper"),h("p","quote",inZh()?Q.fullzh[i]:Q.full[i])):null);
 stage.replaceChildren(h("div","cmp",pick,S.pv==="figs"?sideBySide(p):h("div","in broad",h("h2","",p.title),h("div","meta",h("span","",p.venue+(p.decision==="Reject"?t(" 未录用"," not accepted"):p.decision==="Accept"?t(" 录用"," accepted"):"")),p.venue&&p.decision==="Accept"?h("span","",t("终稿","Published version")):null,(p.ratings||[]).length?h("span","",t("审稿分 ","Review scores ")+p.ratings.join(t("、",", "))):null,p.url?a:null),own.score&&P.score?gap(P,name):h("div","part",h("p","soft",t("你的论文还没有分数，先不比较。","Your paper has no score yet, so nothing is compared."))),probes(P,name),own.score&&P.score?learn(P,name):null,said)));
 if(same)stage.querySelector(".cmp").scrollTop=y;
 side.replaceChildren();
}
/* 改后重读 */
/* 改后最值得说的一两件事：先说读回来的，再说漏掉的。只用真实判定拼句 */
function whatMoved(pair){
 const say=(x,up)=>{const a=count(x.u),z=count(x.z),q=`“${L(x.u.name)}”`,A0=a.none+a.error,Z0=z.none+z.error,V=n=>["none","one","two","all three"][n];
  if(a.clear!==z.clear&&(z.clear>a.clear)===up)return a.clear&&z.clear?t(`${q}说出主要意思的，从 ${a.clear} 遍变成 ${z.clear} 遍。`,`${q} came through clearly in ${V(z.clear)} readings, up from ${V(a.clear)}.`.replace("up from",up?"up from":"down from").replace("one readings","one reading"))
   :up?t(`改后有 ${z.clear} 遍说出了${q}的主要意思，改前一遍也没有。`,`After the edit, ${V(z.clear)} reading${z.clear>1?"s":""} gave the main idea of ${q}. None did before.`):t(`改前有 ${a.clear} 遍说出了${q}的主要意思，改后一遍也没有。`,`Before the edit, ${V(a.clear)} reading${a.clear>1?"s":""} gave the main idea of ${q}. None did after.`);
  const er=a.error+z.error,no=a.none+z.none;
  return t(`${er?no?"没提到或说反":"说反":"没提到"}${q}的，从 ${A0} 遍变成 ${Z0} 遍。`,`${q} was ${er?no?"missing or reversed in":"reversed in":"missing from"} ${V(Z0)} of the readings, against ${V(A0)} before.`)};
 const top=(f,s)=>pair.filter(f).sort((a,z)=>s*(z.d-a.d))[0],g=top(x=>x.d>0,1),l=top(x=>x.d<0,-1);
 return [g&&say(g,true),l&&say(l,false)].filter(Boolean).join(t(""," "))||t("每条贡献都和改前一样。","Every contribution came through the same as before.")}
function replayView(){
 if(!replay)return blank(t("还没有改后稿。","No edited version yet."),t("改完论文再读三遍，就能看出哪几条说得更清楚了。","Edit the paper, read it three more times, and see which points came through better."),t("我改好了论文，用 ReadBack 重读一遍，和上次对比","I have edited my paper. Use ReadBack to reread it and compare with last time"));
 const moved=(a,z)=>["clear","near","none","error"].reduce((n,k)=>n+Math.abs(count(a)[k]-count(z)[k]),0)/2,val=u=>u.reads.reduce((n,r)=>n+r.v,0);
 const all=own.units.map(u=>{const z=unitOf(replay,u.id);return{u,z,n:moved(u,z),d:val(z)-val(u)}}),pair=all.filter(x=>!x.u.up&&!x.u.base),g=f=>pair.filter(f).map(x=>item(L(x.u.name),null,x.u.id===S.ru,()=>set({ru:x.u.id})));
 const A=own.score,Z=replay.score;
 list.replaceChildren(h("div","score",h("b","",`${num(A)} → ${num(Z)}`),h("span","","/ 10")),h("p","lead what",whatMoved(pair)),fold(t("分数怎么变的","How the score moved"),A.band===Z.band?null:h("p","soft",t(`和参考论文比，从“${BAND(A.band)}”到“${BAND(Z.band)}”。`,`Against the reference papers: ${BAND(A.band).toLowerCase()} to ${BAND(Z.band).toLowerCase()}.`)),h("p","soft",t(`原始分从 ${A.raw.toFixed(2)} 到 ${Z.raw.toFixed(2)}，${A.mark===Z.mark?`都显示为 ${num(Z)}`:`显示为 ${num(A)} 和 ${num(Z)}`}。${X.quart[0].toFixed(1)} 起算“${BAND(1)}”。`,`The raw score went from ${A.raw.toFixed(2)} to ${Z.raw.toFixed(2)}. ${A.mark===Z.mark?`Both show as ${num(Z)}`:`They show as ${num(A)} and ${num(Z)}`}. “${BAND(1)}” starts at ${X.quart[0].toFixed(1)}.`)),h("p","soft",fluctuation())),h("div","sp"),
  group(t("明显更清楚","Clearly better"),g(x=>x.n>1&&x.d>0)),group(t("明显更少","Clearly worse"),g(x=>x.n>1&&x.d<0)),group(t("小幅变化","Small change"),g(x=>x.n===1||x.n>1&&!x.d)),group(t("没变","No change"),g(x=>!x.n)));
 const x=all.find(p=>p.u.id===S.ru),w=u=>{const r=u.reads[best(u)];return[h("p","",tally(u)),r.q?h("p","quote","“"+r.q+"”"):h("p","soft",t("三遍都没有对应的复述。","Nothing in the three readings matches."))]};
 const pick=seg([["map",t("脉络图","Structure")],["edit",t("改了哪里","What changed")]],S.rv,v=>set({rv:v}));pick.classList.add("pick");
 const ba=on=>h("div","ctl",seg([["before",t("改前","Before")],["after",t("改后","After")]],S.ba,on)),press=v=>stage.querySelectorAll(".cmp .ctl button").forEach((e,i)=>e.setAttribute("aria-pressed",String((i?"after":"before")===v)));
 if(S.rv==="map"){const y=stage.querySelector(".cmp")?.scrollTop||0;stage.replaceChildren(h("div","cmp",pick,ba(v=>{S.ba=v;recolor();press(v)}),key(),diagram(own.map,replay,true,own)));stage.firstChild.scrollTop=y}
 else{const im=h("img");const src=()=>{im.src=S.ba==="after"?replay.after:pages[replay.page-1];im.alt=`${pageNo(replay.page)}, ${S.ba==="after"?t("改后","after"):t("改前","before")}`};src();
  stage.replaceChildren(h("div","cmp",pick,ba(v=>{S.ba=v;src();press(v)}),h("p","soft gap",t(`只有第 ${replay.page} 页变了，切换改前改后，版面位置不动。`,`Only page ${replay.page} changed. Switch between before and after; the layout stays in place.`)),h("div","edited",im),h("p","soft gap",t(`${fig(replay.fig)} 新加的图注`,`Added to the ${fig(replay.fig)} caption`)),h("p","quote",h("mark","",replay.extra[0].text))))}
 side.replaceChildren(h("h2","",L(x.u.name)),h("p","soft",!x.n?t("改前改后一样。","The same before and after."):x.d>0?t("改后读得更清楚了。","Clearer after the edit."):x.d<0?t("改后说到的更少了。","Less came through after the edit."):t("有增有减，合起来一样。","Some readings gained and some lost. The total is the same.")),h("div","said",h("small","",t("改前","Before")),...w(x.u)),h("div","said",h("small","",t("改后","After")),...w(x.z)),
  fold(t("改后的完整复述","Full summaries after the edit"),...(inZh()?replay.zh:replay.summaries).map((v,i)=>h("div","said",h("small","",nth(i)),v))));
}
