// Local catalog import follows rb3/peers.py. No manuscript or catalog leaves this page.
function rankCatalog(list,title,abstract,ownId="",venue=""){
 if(!Array.isArray(list))throw new TypeError("Expected a catalog array");
 const accept=new Set(["accept","accepted","poster","oral","spotlight","main","acl main","main conference",
  "accept poster","accept oral","accept spotlight","accepted poster","accepted oral","accepted spotlight"]);
 const stop=new Set((
  "a an and are as at be been being but by can could did do does during each for "+
  "from has have had how if in into is it its more most no not of on or our other "+
  "out over than that the their these this those through to under using use used "+
  "was we were which while will with within without you your also across all "+
  "abstract approach approaches based conference demonstrate paper "+
  "papers propose proposed problem present results show shows study work method "+
  "methods experiments evaluation performance new existing significant state art"
 ).split(" "));
 const clean=s=>typeof s==="string"?s.replace(/[\p{White_Space}\x1c-\x1f]+/gu," ").replace(/^ | $/g,""):"";
 // Unicode full casefold, including sharp s, Greek sigma, dotless i and Cherokee.
 const foldCase=s=>s.replace(/[^ı\u13a0-\u13fd\uab70-\uabbf]+|./gu,x=>{
  if(x==="ı")return x;
  if(/^[\u13a0-\u13fd\uab70-\uabbf]$/.test(x))return x.toUpperCase();
  return x.toUpperCase().toLowerCase().replace(/ß/g,"ss").replace(/ς/g,"σ");
 });
 const norm=s=>foldCase(s.normalize("NFKC"));
 const titleKey=s=>norm(s).replace(/[^\p{L}\p{N}]/gu,"");
 const numeric=/^[\p{N}㐅㒃㠪㭍一七万三九二五亖亿什仟仨伍佰億兆兩八六十千卄卅卌叁参參叄四壱壹幺廾廿弌弍弎弐拾捌柒漆玖百肆萬貮貳贰阡陆陌陸零𠀁𠁤𠃢𠄡𠤪𠦃𠦌𠦜𠫪𠫽𠬙𢎐𢦘𣬛𦉭]+$/u;
 function counts(heading,body){
  const words=new Map();
  for(const [text,weight] of [[body,1],[heading,2]]){
   const add=w=>words.set(w,(words.get(w)||0)+weight);
   for(const token of norm(text).match(/[\u3400-\u9fff]+|(?:(?![\u3400-\u9fff])[\p{L}\p{N}])+/gu)||[]){
    if(stop.has(token)||token.length<2||token.codePointAt(0)>65535&&token.length===2||numeric.test(token))continue;
    if(/^[\u3400-\u9fff]/.test(token)){
     for(let i=1;i<token.length;i++)add(token.slice(i-1,i+1));
    }else add(token);
   }
  }
  return words;
 }
 function cmp(a,b){
  for(let i=0;i<a.length&&i<b.length;){
   const x=a.codePointAt(i),y=b.codePointAt(i);
   if(x!==y)return x-y;
   i+=x>65535?2:1;
  }
  return a.length-b.length;
 }
 // Compensated addition avoids order-dependent ties in cosine rankings.
 function sum(values){
  let s=0,correction=0;
  for(const x of values){
   const next=s+x;
   correction+=s>=x?s-next+x:x-next+s;
   s=next;
  }
  return s+correction;
 }
 function scores(value){
  const parts=typeof value==="string"?(clean(value)?clean(value).split(/[;, ]+/):[]):
   Array.isArray(value)?value:value==null?[]:[value];
  const raw=[],notes=[];
  for(let x of parts){
   if(typeof x==="string"){
    const val=clean(x).replace(/\p{Nd}/gu,ch=>{
     const n=ch.codePointAt(0);
     if(n<128)return ch;
     let start=n;
     while(/\p{Nd}/u.test(String.fromCodePoint(start-1)))start--;
     return String((n-start)%10);
    }).replace(/(?<=\d)_(?=\d)/g,"");
    x=/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(val)?Number(val):NaN;
   }
   if(Number.isFinite(x))raw.push(x||0);
   else if(!notes.length)notes.push("Ignored invalid rating entries.");
  }
  const ratings=raw.filter(x=>x>0);
  if(ratings.length!==raw.length)notes.push("Zero and negative ratings are excluded from valid scores.");
  return {ratings,ratings_raw:raw,rating_note:notes.join(" "),mean:ratings.length?sum(ratings.map(x=>x/ratings.length)):null};
 }
 function metadata(row){
  const {id,heading,record,eligible,decision}=row,source=clean(record.venue)||venue;
  const acl=/^acl([0-9]{2})-(long|short)-([1-9][0-9]*)$/.exec(id);
  const url=acl&&source.toLowerCase()==="acl 20"+acl[1]?
   "https://aclanthology.org/20"+acl[1]+".acl-"+acl[2]+"."+acl[3]+"/":"https://openreview.net/forum?id="+id;
  const first=scores(Object.hasOwn(record,"initial_ratings")?record.initial_ratings:record.initial_rating);
  const initial=first.ratings.length>0;
  const ratings=initial?first:scores(Object.hasOwn(record,"rating")?record.rating:record.ratings);
  return {id,title:heading,venue:source,decision,...ratings,
   rating_stage:initial||record.rating_stage==="initial"?"initial":"unspecified",eligible,url};
 }
 const own=titleKey(title),query=titleKey(abstract),words=counts(title,abstract);
 if(!words.size)return [];
 const ownKeys=new Set(own?[own]:[]);
 if(ownId)for(const r of list)if((r?.id||r?.openreview_forum)===ownId)ownKeys.add(titleKey(clean(r.title)));
 const candidates=[];
 for(const record of list){
  if(!record||typeof record!=="object"||Array.isArray(record)||!["","main"].includes(foldCase(clean(record.track))))continue;
  const id=record.id||record.openreview_forum;
  if(typeof id!=="string"||!id||id.length>64||/[^a-zA-Z0-9_-]/.test(id)||id===ownId)continue;
  const heading=clean(record.title),key=titleKey(heading);
  if(!key||ownKeys.has(key)||key===query||(!own&&[...key].length>=24&&query.startsWith(key)))continue;
  const decision=clean(record.status)||clean(record.decision),status=(norm(decision).match(/[a-z0-9]+/g)||[]).join(" ");
  const eligible=accept.has(status);
  if(eligible||status==="reject"||status==="rejected")candidates.push({key,id,heading,record,eligible,decision});
 }
 candidates.sort((a,b)=>Number(b.eligible)-Number(a.eligible)||cmp(a.id,b.id)||cmp(a.key,b.key));
 const ids=new Set(),titles=new Set(),df=new Map(),rows=[];
 for(const row of candidates){
  if(ids.has(row.id)||titles.has(row.key))continue;
  ids.add(row.id);titles.add(row.key);
  const terms=counts(row.heading,clean(row.record.abstract));
  let intersects=false;
  for(const term of terms.keys()){
   df.set(term,(df.get(term)||0)+1);
   if(words.has(term))intersects=true;
  }
  if(intersects)rows.push({row,terms});
 }
 if(!rows.length)return [];
 for(const [term,n] of df)df.set(term,1+Math.log((ids.size+1)/(n+1)));
 function vector(terms){
  const result=new Map(),squares=[];
  for(const [word,n] of terms)if(df.has(word)){
   const value=(1+Math.log(n))*df.get(word);
   result.set(word,value);squares.push(value*value);
  }
  const scale=Math.sqrt(sum(squares));
  for(const [word,x] of result)result.set(word,x/scale);
  return result;
 }
 const q=vector(words);
 const ranked=rows.map(({row,terms})=>{
  const overlap=[];
  for(const [word,v] of vector(terms))if(q.has(word))overlap.push([word,v*q.get(word)]);
  overlap.sort((a,b)=>b[1]-a[1]||cmp(a[0],b[0]));
  const similarity=Number(Math.min(1,sum(overlap.map(x=>x[1]))).toFixed(8));
  return {row,similarity,terms:overlap.slice(0,5).map(x=>x[0])};
 });
 ranked.sort((a,b)=>b.similarity-a.similarity||cmp(a.row.id,b.row.id));
 return [...ranked.filter(x=>x.row.eligible).slice(0,10),...ranked.filter(x=>!x.row.eligible).slice(0,3)]
  .map(({row,similarity,terms})=>({...metadata(row),similarity,terms}));
}
