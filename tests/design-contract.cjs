/* Page checks for the approved designs. Prints {design: [what is wrong]}; an empty list means the design is there.
   usage: node design-contract.cjs FOLDER   (FOLDER holds with.html, without.html and full.html; needs CHROME_BIN or Chrome on macOS) */
'use strict';
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn}=require('node:child_process'),{pathToFileURL}=require('node:url');
const folder=process.argv[2],chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',pause=ms=>new Promise(r=>setTimeout(r,ms));
/* Each check runs inside the page and returns a list of problems. */
const show=(view,more='')=>`lang=LANG;chrome();jump({view:'${view}'${more}});route();stage.querySelectorAll('.wear').forEach(e=>e.paint&&e.paint());`;
const CHECKS=[
 ['both papers carry their full title and a small tag','with',1440,'zh',show('home')+`
   const bad=[],T=[...document.querySelectorAll('.pair h3.ttl')],M=[...document.querySelectorAll('.maps h3.ttl')],P=peers.find(p=>p.id===X.focus);
   for(const [name,H] of [['reading order',T],['structure map',M]]){
    if(H.length!==2){bad.push(name+': expected two headings, found '+H.length);continue}
    if(H[0].querySelector('.whose')?.textContent!=='你的论文'||H[1].querySelector('.whose')?.textContent!=='对照论文')bad.push(name+': tags missing');
    if(!H[0].textContent.includes(own.title)||!H[1].textContent.includes(P.title))bad.push(name+': full title missing')}
   const tops=[...document.querySelectorAll('.pair svg')].map(e=>Math.round(e.getBoundingClientRect().top));
   if(tops.length<2||Math.abs(tops[0]-tops[1])>1)bad.push('the two reading-order charts do not start at the same height: '+tops);
   if(!/…/.test(document.querySelector('.mate').textContent))bad.push('running text does not use the short name');
   return bad`],
 ['band words are not squeezed on a phone','with',390,'zh',show('peers')+`
   return [...document.querySelectorAll('.hd *')].filter(e=>{const q=e.getBoundingClientRect(),c=getComputedStyle(e),f=parseFloat(c.fontSize);return !e.children.length&&e.textContent.trim().length>2&&q.width<f*2.6&&q.height>(parseFloat(c.lineHeight)||f*1.5)*2.5}).map(e=>'squeezed: '+e.textContent).concat(document.querySelectorAll('.hd').length===2?[]:['two score headers expected'])`],
 ['without a comparison the report offers one in a line to copy','without',1440,'zh',show('home')+`
   const bad=[],look=w=>{const o=document.querySelector('#app .offer');if(!o)return bad.push(w+': no offer');if(!/三篇/.test(o.textContent)||!/34 次模型调用/.test(o.textContent))bad.push(w+': cost not stated');if(!o.querySelector('button'))bad.push(w+': nothing to copy')};
   look('overview');jump({view:'peers'});route();look('comparison page');return bad`],
 ['the report opens on the highest of the three and says how many were scored','with',1440,'zh',show('peers')+`
   const bad=[],R=peers.filter(p=>p.paper&&p.paper.score),best=R.slice().sort((a,b)=>b.paper.score.raw-a.paper.score.raw||b.similarity-a.similarity)[0];
   if(R.length!==3)bad.push('expected three scored papers');if(X.focus!==best.id)bad.push('not opened on the highest score');
   if(stage.querySelector('h2').textContent!==best.title)bad.push('focused title missing');
   if(!/已读 3 篇/.test(list.textContent))bad.push('number read missing');if(document.querySelector('#app .lead')?.textContent!=='读了最相近的 3 篇录用论文，和评分最高的一篇对照。')bad.push('no sentence on how many of the three were scored');if(document.querySelector('#app .offer'))bad.push('still offers a comparison');return bad`],
 ['highlights outside the abstract have a counter','with',1440,'zh',show('retell',",unit:'A5'")+`
   const bad=[],c=document.querySelector('.dock span')?.textContent||'';
   if(!/^第 1 处，共 2 处/.test(c))bad.push('counter reads: '+c);
   if(!/只在题目、摘要、引言、结论和图注里找过/.test(document.body.textContent))bad.push('no line saying which parts were searched');
   const strong=stage.querySelectorAll('.sheet i:not(.more)').length,light=[...stage.querySelectorAll('.sheet i.more')],thumb=[...stage.querySelectorAll('.mini i.more')];
   if(!light.length||!thumb.length)return bad.concat('no lighter mark for a related detail');
   if(!strong)bad.push('no full highlight');
   if(light.some(e=>+getComputedStyle(e).opacity>.45)||thumb.some(e=>+getComputedStyle(e).opacity>.45))bad.push('the lighter mark is not clearly lighter');
   if(hits.length!==2)bad.push('related details are counted or stepped through: '+hits.length);
   const key=side.querySelector('.marks')?.textContent||'';if(key!=='直接讲到相关细节')bad.push('key reads: '+key);
   jump({unit:'A4'});route();if(side.querySelector('.marks'))bad.push('key shown where there is no related detail');return bad`],
 ['the key to the two marks in English','with',1440,'en',show('retell',",unit:'A5'")+`
   return side.querySelector('.marks')?.textContent==='States itRelated detail'?[]:['key: '+side.querySelector('.marks')?.textContent]`],
 ['comparison shows two single-paper charts side by side','with',1440,'zh',show('peers')+`
   const bad=[],w=stage.querySelector('.wear.duo'),c=w?[...w.querySelectorAll('.fcol')]:[];
   if(c.length!==2||c.some(e=>!e.querySelector('svg')))return ['expected two charts'];
   const q=c.map(e=>e.getBoundingClientRect());if(q[1].left<q[0].right-1)bad.push('charts are not side by side');
   if(stage.querySelector('.wear .tabs')||typeof wings!=='undefined')bad.push('the old chart or its tabs are back');
   if(c.some(e=>!e.querySelector('svg [tabindex]')))bad.push('chart parts cannot be reached by keyboard');
   if(!stage.querySelector('.say2')?.textContent.trim())bad.push('no sentence on where the gap comes from');
   if(side.textContent.trim())bad.push('the right column still takes width');return bad`],
 ['comparison charts stack on a narrow screen','with',390,'zh',show('peers')+`
   const q=[...stage.querySelectorAll('.wear .fcol')].map(e=>e.getBoundingClientRect());
   return q.length===2&&q[1].top>=q[0].bottom-1&&document.documentElement.scrollWidth<=innerWidth?[]:['charts do not stack']`],
 ['the reread page offers up to three wordings and promises no score','with',1440,'zh',show('replay')+`
   const bad=[],A=[...stage.querySelectorAll('section.adv')];
   if(!A.length||A.length>3)return ['expected one to three suggestions, found '+A.length];
   A.forEach((a,i)=>{if(!a.querySelector('.quote.new')?.textContent.trim())bad.push(i+1+': no wording');if(a.querySelector('.most')||/最多|能加|能到/.test(a.textContent))bad.push(i+1+': promises a score');if(!a.querySelector('.acts button'))bad.push(i+1+': no copy button')});
   if(JSON.stringify(X.advice.map(a=>a.gain))!==JSON.stringify(X.advice.map(a=>a.gain).sort((a,b)=>b-a)))bad.push('not largest gain first');
   if(/最多/.test(list.textContent)||!/从占分最多的贡献排起|分数提高了/.test(list.textContent))bad.push('the list promises a score');
   const heed=stage.querySelector('p.heed'),first=stage.querySelector('section.adv');
   if(heed?.textContent!=='用之前请对照原文，确认没有丢掉限定条件。'||heed.nextElementSibling!==first||heed.getBoundingClientRect().height<10)bad.push('the reminder to check against the paper is not right above the first suggestion');
   if(stage.querySelector('h2').textContent!=='可以试的写法'||stage.querySelectorAll('.heads .hd').length!==2)bad.push('trial before and after missing');
   if(!stage.querySelector('.wear svg'))bad.push('no chart');return bad`],
 ['a trial that did not raise the score shows no numbers','flat',1440,'zh',show('replay')+`
   const bad=[],all=document.querySelector('#app').textContent,A=[...stage.querySelectorAll('section.adv')];
   if(/没有看出提高|没有提高|没涨/.test(all))bad.push('a no-gain sentence is on the page');
   if(/→/.test(list.querySelector('.score').textContent)||list.querySelector('.score b').textContent!==half(own.score))bad.push('the score is not the current one alone');
   if(stage.querySelector('.heads')||/试读前(?!一样)|试读后|试读结果/.test(all))bad.push('before and after are shown');
   if(X.tryout.score||X.tryout.units||X.tryout.beats!==undefined)bad.push('the trial numbers are in the page data');
   if(stage.querySelector('h2').textContent!=='可以试的写法')bad.push('title: '+stage.querySelector('h2').textContent);
   if(!/已放进试读/.test(stage.textContent))bad.push('the mark on tried suggestions is gone');
   if(/放进去试读一次/.test(stage.querySelector('section.part:last-child').textContent))bad.push('offers the same trial again');
   if(A.length!==3||!stage.querySelector('.wear svg'))bad.push('suggestions or chart missing');
   A.forEach((a,i)=>{const x=a.textContent,q=[...a.querySelectorAll('q')].map(e=>e.textContent);
    if(!/读者讲的和试读前一样。/.test(x))bad.push(i+1+': no result for this contribution');
    if(q.length!==2||!/读者现在这样讲：/.test(x)||!/这和论文里这一处最像（结论，第 [0-9]+ 页）：/.test(x))bad.push(i+1+': what readers say now and the passage are missing');
    if(!/可能是因为/.test(x)||!/接下来可以试：/.test(x))bad.push(i+1+': guess or next step missing');
    if(/最多|[0-9] ?分|[/] 10/.test(x))bad.push(i+1+': a number or a promise')});
   return bad`],
 ['the same page in English','flat',1440,'en',show('replay')+`
   const bad=[],x=stage.textContent+list.textContent;
   for(const w of ['Wording to try','Readers tell this the same as before.','What readers say now: ','This is closest to a passage in the paper (conclusion, page ','Possibly because','Next to try: ','The list starts with the contributions that hold the most of the score.'])if(!x.includes(w))bad.push('missing: '+w);
   if(/no gain|Up to |can add|did not raise/i.test(x))bad.push('a verdict or a promise');return bad`],
 ['a contribution that is no longer reversed says so without contradicting itself','righted',1440,'zh',show('replay')+`
   const bad=[],x=stage.textContent,tags=list.querySelector('.group').textContent;
   if(!x.includes('没有人再说反了，但还没讲全。'))bad.push('the line is missing');
   if(/读者讲的和试读前一样。没有人再说反了/.test(x))bad.push('the old contradicting line is back');
   if(!tags.includes('不再说反')||!tags.includes('看下一步')||/和之前一样/.test(tags))bad.push('list labels: '+tags);return bad`],
 ['the same in English','righted',1440,'en',show('replay')+`
   const x=stage.textContent,tags=list.querySelector('.group').textContent;
   return x.includes('No reading gets it backwards now, but it is not told in full yet.')&&tags.includes('No longer reversed')&&tags.includes('See what to try next')&&!/Unchanged/.test(tags)?[]:['wording: '+tags]`],
 ['after a trial each edited contribution says what happened to it','mixed',1440,'zh',show('replay')+`
   const bad=[],A=[...stage.querySelectorAll('section.adv')],by=s=>A.filter(a=>a.textContent.includes(s));
   const more=by('这条读者讲得更全了。'),same=by('读者讲的和试读前一样。'),less=by('这一处原来的写法更好，这条建议不用了。');
   if(more.length!==1||same.length!==1||less.length!==1)return ['expected one of each, found '+[more.length,same.length,less.length]];
   if(less[0].querySelector('.quote.new')||less[0].querySelector('.acts'))bad.push('the dropped suggestion is still shown');
   if(more[0].querySelector('q')||!more[0].querySelector('.quote.new'))bad.push('the clearer one shows more than its line');
   if(same[0].querySelectorAll('q').length!==2)bad.push('the unchanged one lacks its two quotes');
   if(stage.querySelector('.heads')||/→/.test(list.querySelector('.score').textContent)!==(X.tryout.gain!==false))bad.push('scores shown without a higher score');
   const tags=[...list.querySelectorAll('.group button,.group a,.group li')].map(e=>e.textContent).join(' ');
   for(const w of ['讲得更全了','看下一步','原来的更好'])if(!tags.includes(w))bad.push('list lacks: '+w);return bad`],
 ['a reversed reading is called reversed, not missing','reversed',1440,'zh',show('home')+`
   const bad=[],lead=stage.querySelector('.verdict .lead').textContent;if(!/有一遍说反了/.test(lead)||/没提到/.test(lead))bad.push('overview: '+lead);
   jump({view:'replay'});route();stage.querySelectorAll('.wear').forEach(e=>e.paint&&e.paint());
   const c=stage.querySelector('.wear svg').textContent;if(!/说反了 1/.test(c)||!/没提到 1/.test(c)||!/未传达或说反 2/.test(c))bad.push('chart: '+c.slice(-60));
   const a=[...stage.querySelectorAll('section.adv')].find(e=>/说反了。读者说的是：“/.test(e.textContent));if(!a)bad.push('the suggestion does not show what the reader said');
   return bad`],
 ['a reversed reading in English','reversed',1440,'en',show('home')+`
   const lead=stage.querySelector('.verdict .lead').textContent;return /retold backwards in one reading/.test(lead)&&!/missing/.test(lead)?[]:['overview: '+lead]`],
 ['a suggestion does not repeat the sentence above it','with',1440,'zh',show('replay')+`
   const bad=[];for(const a of stage.querySelectorAll('section.adv')){const s=[...a.querySelectorAll('small')].map(e=>e.textContent),q=a.querySelectorAll('.quote');
    if(s.includes('改法：把上面这句换成')){if(a.querySelector('.quote.old')||s.includes('换成'))bad.push('still repeats or dangles')}else if(!a.querySelector('.quote.old'))bad.push('says "this sentence" and shows none');
    const lost=[...a.querySelectorAll('p.soft')].map(e=>e.textContent);if(!lost.some(x=>/^漏掉的是：/.test(x)||/说反了。/.test(x))&&a.querySelector('small:nth-of-type(2)'))bad.push('what was left out is not introduced')}
   return bad`],
 ['below three the overview shows the band','low',1440,'zh',show('home')+`
   const bad=[],v=stage.querySelector('.verdict'),sc=v.querySelector('.score');
   if(sc.querySelector('b').textContent!=='靠后'||sc.querySelector('span').textContent.trim()!=='ReadBack 评分')bad.push('headline: '+sc.textContent);
   if(v.querySelector('.beats')||/超过 \\d+%|最低一档|\\d\\.\\d/.test(v.textContent.replace(v.querySelector('svg').textContent,'')))bad.push('a number or percentage is shown: '+v.textContent.slice(0,80));
   if(!v.querySelector('svg.rank line.me'))bad.push('the gauge lost its marker');
   if(!/^三遍都复述了|^读者说得最多的是/.test(v.querySelector('.lead').textContent))bad.push('what readers kept does not come first');
   if(!v.querySelector('.acts button'))bad.push('nothing to look at next');
   jump({view:'retell'});route();if(list.querySelector('.score b').textContent!=='靠后')bad.push('retellings list shows a number');
   jump({view:'replay'});route();if(/\\d\\.\\d → |从 2\\.5/.test(document.querySelector('#app').textContent)||list.querySelector('.score b').textContent!=='靠后')bad.push('reread page shows the number');
   lang='en';chrome();jump({view:'home'});route();if(stage.querySelector('.verdict .score b').textContent!=='Lower range')bad.push('English band missing');return bad`],
 ['the number stays under how this is scored','low',1440,'zh',show('home')+`
   [...stage.querySelectorAll('.verdict button')].find(b=>b.textContent==='查看评分依据').click();await new Promise(r=>setTimeout(r,200));
   const d=document.querySelector('dialog[open]');const ok=d&&/2\\.5/.test(d.textContent);d?.close();return ok?[]:['the number is not in the scoring dialog']`],
 ['at three the number is shown as before','three',1440,'zh',show('home')+`
   const v=stage.querySelector('.verdict'),sc=v.querySelector('.score');return sc.querySelector('b').textContent==='3.0'&&/\\/ 10/.test(sc.textContent)&&v.querySelector('.beats')?[]:['headline: '+sc.textContent]`],
 ['a low comparison paper is shown as a band','lowpeer',1440,'zh',show('home')+`
   const bad=[],m=stage.querySelector('.mate').textContent;if(!/ReadBack 评分 靠后/.test(m)||/%|\\d\\.\\d/.test(m))bad.push('overview: '+m);
   jump({view:'peers'});route();stage.querySelectorAll('.wear').forEach(e=>e.paint&&e.paint());
   const it=stage.querySelector('.hd.it'),me=stage.querySelector('.hd:not(.it)');
   if(it.querySelector('strong').textContent!=='靠后'||it.querySelector('.beats'))bad.push('header: '+it.textContent.slice(0,60));
   if(!/\\d\\.\\d \\/ 10/.test(me.querySelector('strong').textContent)||!me.querySelector('.beats'))bad.push('the other paper lost its number');
   if(!/ReadBack 评分 靠后/.test(list.textContent)||/ReadBack 评分 \\d/.test(list.textContent))bad.push('list: '+list.textContent.slice(0,80));return bad`],
 ['a reread below three shows both numbers','lowreread',1440,'zh',show('replay')+`
   const sc=list.querySelector('.score').textContent;return /^2\\.5 → 1\\.5/.test(sc)&&/\\/ 10/.test(sc)&&/超过|最低一档/.test(list.querySelector('.beats')?.textContent||'')?[]:['reread: '+sc]`],
 ['the reread page is never blank','without',1440,'zh',show('replay')+`
   return stage.querySelectorAll('section.adv').length&&stage.querySelector('.wear svg')?[]:['no suggestions or no chart without a reread']`],
 ...[901,1000,1077,1181,1227].map(w=>['the English top bar fits at '+w,'with',w,'en',show('home')+`
   const top=document.querySelector('#top'),bad=[];if(top.scrollWidth>top.clientWidth+1||document.documentElement.scrollWidth>innerWidth)bad.push('overflows');
   const k=[...top.children].filter(e=>e.getBoundingClientRect().width).map(e=>e.getBoundingClientRect());for(let i=1;i<k.length;i++)if(k[i].left<k[i-1].right-1)bad.push('items overlap');return bad`]),
 ['the share of reference papers is shown wherever a score is','with',1440,'zh',show('home')+`
   const bad=[],has=(e,w)=>{const x=e?.textContent||'';if(!/超过 \\d+% 的参考论文|处在参考论文的最低一档/.test(x))bad.push(w+': missing');if(/ICLR/.test(x))bad.push(w+': names the venue')};
   has(stage.querySelector('.verdict .beats'),'under the big number');has(stage.querySelector('.mate'),'beside the comparison paper');
   jump({view:'peers'});route();stage.querySelectorAll('.wear').forEach(e=>e.paint&&e.paint());[...stage.querySelectorAll('.hd')].forEach((e,i)=>has(e,'comparison header '+(i+1)));if(stage.querySelectorAll('.hd').length!==2)bad.push('two headers expected');
   jump({view:'replay'});route();[...stage.querySelectorAll('.heads .hd')].forEach((e,i)=>has(e,'trial '+(i?'after':'before')));
   if(X.ref.length)bad.push('reference values were put in the page data');return bad`],
 ['the structure map draws parallel points side by side with a question on each link','with',1440,'zh',show('home')+`
   const bad=[],m=stage.querySelector('.maps .map');if(m.querySelectorAll('.step.fan .arm').length<2)bad.push('no parallel group');
   const e=[...m.querySelectorAll('.edge')].map(x=>x.textContent.trim()).slice(1);if(!e.length||e.some(x=>!x))bad.push('a link has no question');
   const h=stage.querySelector('section.second h2').textContent;if(!/合成贡献/.test(h))bad.push('headline does not name a point: '+h);
   for(const x of m.querySelectorAll('.node .t'))if(x.scrollWidth>x.clientWidth+1)bad.push('a card cuts its words');return bad`],
 ['each paper gets one concrete observation of what is easy and what is hard','with',1440,'zh',show('peers')+`
   const bad=[],c=[...stage.querySelectorAll('.two')].find(e=>/容易被复述/.test(e.textContent)),k=c?[...c.children]:[];
   if(k.length!==2)return ['expected two columns'];
   if(!k[0].textContent.includes(own.good[0].zh)||!k[0].textContent.includes(own.hard[0].zh))bad.push("the author's paper has no observation of its own");
   const P=peers.find(p=>p.id===X.focus).paper;if(!k[1].textContent.includes(P.good[0].zh)||!k[1].textContent.includes(P.hard[0].zh))bad.push('the comparison paper has no observation of its own');return bad`],
 ['a conclusion stands above the two extra checks','full',1440,'zh',show('peers')+`
   const p=stage.querySelector('section.probes .say2');return p&&p.textContent.trim().length>12&&p.nextElementSibling?.classList.contains('two')?[]:['no conclusion above the bars']`],
 ['similar Findings papers are listed and not analysed','with',1440,'zh',show('peers')+`
   const g=[...document.querySelectorAll('#app .group')].find(e=>e.querySelector('h3')?.textContent==='Findings，只列出，不分析'),bad=[];
   if(!g)return ['no Findings group'];if(g.querySelectorAll('a,button').length!==3)bad.push('expected three titles');
   if(/评分|\\d\\.\\d/.test(g.textContent.replace(g.querySelector('h3').textContent,'')))bad.push('a Findings paper shows a score');
   if(peers.some(p=>p.listed&&p.paper))bad.push('a Findings paper was read');if(peers.find(p=>p.id===X.focus).listed)bad.push('a Findings paper was chosen');return bad`],
 ['the comparison paper is labelled as the published version','with',1440,'zh',show('peers')+`
   const m=stage.querySelector('.meta')?.textContent||'';return /终稿/.test(m)?[]:['label missing']`],
 ['the published-version label in English','with',1440,'en',show('peers')+`
   const m=stage.querySelector('.meta')?.textContent||'';return /Published version/.test(m)?[]:['label missing']`],
];
(async()=>{
 const profile=fs.mkdtempSync(path.join(os.tmpdir(),'rb-contract-'));
 const browser=spawn(chrome,['--headless=new','--no-first-run','--disable-background-networking','--disable-sync','--disable-extensions','--hide-scrollbars','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
 let ws;const out={};
 try{
  const portfile=path.join(profile,'DevToolsActivePort');for(let n=0;n<200&&!fs.existsSync(portfile);n++)await pause(50);
  const port=fs.readFileSync(portfile,'utf8').split('\n')[0],tabs=await(await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);
  let seq=0;const pending=new Map(),errors=[];
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){const p=pending.get(m.id);pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)}
   if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text)};
  const send=(method,params={})=>new Promise((resolve,reject)=>{pending.set(++seq,{resolve,reject});ws.send(JSON.stringify({id:seq,method,params}))});
  await send('Runtime.enable');await send('Page.enable');
  await send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  let at='';
  for(const [name,file,width,lang,body] of CHECKS){
   if(at!==file+width){at=file+width;
    await send('Emulation.setDeviceMetricsOverride',{width,height:width<=900?900:1100,deviceScaleFactor:1,mobile:false});
    await send('Page.navigate',{url:pathToFileURL(path.resolve(folder,file+'.html')).href});
    for(let n=0;n<300;n++){const r=await send('Runtime.evaluate',{expression:'document.readyState==="complete"&&!!document.querySelector("#nav button")',returnByValue:true});if(r.result.value)break;await pause(30)}}
   const r=await send('Runtime.evaluate',{expression:`(async()=>{const LANG=${JSON.stringify(lang)};${body}})()`,returnByValue:true,awaitPromise:true});
   out[name]=r.exceptionDetails?['check failed to run: '+(r.exceptionDetails.exception?.description||r.exceptionDetails.text).slice(0,300)]:r.result.value;
  }
  out['no page errors']=errors;
  console.log(JSON.stringify(out));
 }finally{ws?.close();browser.kill();await pause(300);fs.rmSync(profile,{recursive:true,force:true,maxRetries:4})}
})().catch(e=>{console.error(e);process.exitCode=1});
