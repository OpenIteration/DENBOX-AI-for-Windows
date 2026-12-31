// Help: fixed articles from help.json, put into this page by bundle.py, so they are here without an AI model, without a network and
// also when the rest of the app does not answer. No model writes, picks or changes them. "What DENBOX sees now" comes from guide.py.
// The buttons here only open a page of Preferences and point at a control. They never press it.
const HELP=/*HELP*/null,HELP_FAR=/*FAR*/null
let helpAt=null,helpFind='',helpSeen=null
// A place for a character that presents an article later: a function that gets the empty element and the article. Nobody uses it yet.
let helpPresenter=null

const HELP_SKIP=new Set('a about am an and any anything are at be because been but by can could dear did do does doing for from get gets got had has have hello help hi how i if in into is it its just know like mac make me mean my need no not of on one or our out please run running should so some somebody someone something tell than thank thanks that the their them then there these they thing this those to too up us use using want was we were what when where which who why will with would you your denbox ai app cant cannot dont doesnt isnt wont im ive'.split(' '))
const helpWords=s=>(s.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f'’]/g,'').replace(/ł/g,'l').replace(/ø/g,'o').replace(/ı/g,'i').replace(/ß/g,'ss').normalize('NFC').match(/[\p{L}\p{N}]+/gu)||[])
const helpStem=w=>w.length>4&&/^[a-z]+$/.test(w)?w.replace(/(ings?|ed|es|s|e)$/,''):w
const helpPlain=s=>s.replace(/\[\[|\]\]/g,'')
function helpNear(a,b){   // at most one wrong, missing, extra or swapped letter; two in a long word
 let most=a.length>7?2:1;if(Math.abs(a.length-b.length)>most||a[0]!==b[0])return false
 let old=[],row=[...Array(b.length+1).keys()]
 for(let i=1;i<=a.length;i++){let next=[i];for(let j=1;j<=b.length;j++){next[j]=Math.min(row[j]+1,next[j-1]+1,row[j-1]+(a[i-1]!==b[j-1]));if(i>1&&j>1&&a[i-1]===b[j-2]&&a[i-2]===b[j-1])next[j]=Math.min(next[j],old[j-2]+1)}old=row;row=next}
 return row[b.length]<=most
}
// Words of other languages and everyday words, and the words of the help they lead to (from engine/abilities.json). Without them the search still works.
const helpFar=Object.entries(HELP_FAR?.also||{}).map(([k,v])=>[helpWords(k).join(' '),v.split(' ').map(helpStem),helpStem(helpWords(k).join(' '))]),helpAsian=/[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]/
// Everything a search can lead to: the articles, the pages of Preferences and single settings. A word in the name counts most, then the words that lead to it, then the text.
let helpIndex_=null
const helpIndex=()=>helpIndex_||=(()=>{
 let post=new Map,list=[...HELP.articles.map(a=>({id:'help.'+a.id,article:a,k:1.25,name:a.title,words:a.words,text:helpPlain([...a.text,...a.steps.map(s=>s.text),a.after||''].join(' '))})),
  ...Object.entries(typeof SETTINGS_INDEX==='undefined'?{}:SETTINGS_INDEX).map(([page,words])=>({id:'page.'+page,page,k:.9,name:page,words,text:''})),...(HELP_FAR?.settings||[]).map(([id,name,page,words])=>({id,page,label:name,k:.9,name,words,text:''}))]
 for(let x of list){let has=new Map;for(let [s,n] of [[x.text,1],[x.words,6],[x.name,8]])for(let w of helpWords(s))if(!HELP_SKIP.has(w))has.set(helpStem(w),n);for(let [w,n] of has){if(!post.has(w))post.set(w,new Map);post.get(w).set(x,n)}}
 return {n:list.length,post,all:[...post.keys()]}})()
// One search for Help and for Preferences: what fits a question, best first. Only the first 300 letters and 30 words count, so a pasted page is no problem.
function helpSearch(q,most=8){
 let {n:many,post,all}=helpIndex(),terms=new Map,put=(w,k)=>post.has(w)&&terms.set(w,Math.max(terms.get(w)||0,k)),own=[...new Set(helpWords(q.slice(0,300)))].slice(0,30),said=own.join(' ')
 for(let w of own){
  let t=helpStem(w),far=helpFar.filter(([h,,bare])=>!helpAsian.test(h)&&(h.length<4||post.has(t)?w===h||t===bare:w.startsWith(h)));if(far.length){for(let [,to] of far)for(let t of to)put(t,1);continue}   // a word of the help itself is not taken for the beginning of another
  if(HELP_SKIP.has(w)||w.length<2)continue
  if(put(t,1))continue
  let near=all.filter(x=>t.length>3&&x.startsWith(t)||x.length>4&&t.length>4&&t.startsWith(x)).slice(0,6);if(near.length){for(let x of near)put(x,.6);continue}
  if(t.length>4)for(let x of all)if(x.length>3&&helpNear(t,x))put(x,.7)
 }
 if(helpAsian.test(said))for(let [h,to] of helpFar)if(helpAsian.test(h)&&said.includes(h))for(let t of to)put(t,1)
 let hits=new Map;for(let [w,k] of terms){let rows=post.get(w),rare=Math.log(1+(many-rows.size+.5)/(rows.size+.5));for(let [x,n] of rows){let h=hits.get(x)||{x,score:0,n:0,sure:false};h.score+=k*rare*n;h.n++;h.sure||=n>=6;hits.set(x,h)}}   // a word that few places have says more
 let list=[...hits.values()].filter(h=>h.sure);for(let h of list)h.score*=(1+.5*(h.n-1)/Math.max(1,terms.size-1))*h.x.k
 list.sort((a,b)=>b.score-a.score);return list.filter(h=>h.score>=list[0].score*.4).slice(0,most).map(h=>h.x)
}

function helpOpen(id=null){helpAt=id;helpFind='';settings('Help');helpFocus()}
const helpFocus=()=>pane.querySelector(helpAt?'h2':'.helpseek')?.focus()
function helpText(p,tag,s){let e=el(p,tag);s.split(/\[\[|\]\]/).forEach((t,i)=>t&&(i%2?el(e,'b',t):e.append(t)));return e}
// Opens the page and points at the control. Some pages fill in only after the app has answered.
async function helpGo(page,label){
 settings(page);let here=pane
 for(let end=Date.now()+8000;Date.now()<end;){   // by the clock: 60 rounds took 11 seconds in a busy window
  if(pane!==here||!here.isConnected)return
  let all_=[...here.querySelectorAll('button,summary,label,b,h1,h2,h3,h4,span,small')].filter(e=>e.getClientRects().length),is=e=>[e.textContent.trim(),e.getAttribute('aria-label'),e.matches('label')&&e.firstChild?.data?.trim()].includes(label),e=all_.find(is)
  if(e){e=e.querySelector('select,input')||e;if(!e.matches('button,summary,select,input'))e.tabIndex=-1;e.scrollIntoView({block:'center'});e.focus({preventScroll:true});e.classList.add('helpspot');setTimeout(()=>e.classList.remove('helpspot'),4000);announceText(label+', in Preferences, '+page);return}
  await new Promise(ok=>setTimeout(ok,100))
 }
 message('“'+label+'” is not shown on this page now.')
}
// What a search found, best first: an article, a page of Preferences, or one setting on it
function helpFound(p,list){for(let x of list){if(x.article){helpList(p,[x.article]);continue}let name=x.label||x.page,b=btn(p,'settings-2',name+(x.label?' (Preferences, '+x.page+')':' (Preferences)'),()=>x.label?helpGo(x.page,x.label):settings(x.page));b.classList.add('helprow');b.dataset.place=x.id}}
function helpList(p,list){for(let a of list){let b=btn(p,'file-text',a.title,()=>helpShow(a.id));b.classList.add('helprow');b.dataset.article=a.id}}
function helpShow(id){helpAt=id;helpDraw();icons();helpFocus()}
const HELP_STATE={problem:['circle-alert','Needs attention'],unknown:['circle-help','Not known'],off:['circle-minus','Not used'],ok:['circle-check','In order']}
function helpRows(p,rows){
 for(let r of rows){
  let row=el(p,'div','','helpstate '+r.state);row.dataset.key=r.key;icon(row,HELP_STATE[r.state][0]);let t=el(row,'div');el(t,'b',r.name);el(t,'small',(r.state==='problem'?'':HELP_STATE[r.state][1]+'. ')+r.text)
  let a=r.article&&HELP.articles.find(a=>a.id===r.article);if(a)btn(row,'arrow-right',r.state==='problem'?'What to do':'Read more',()=>helpShow(a.id),(r.state==='problem'?'What to do: ':'Read more: ')+a.title)
 }
}
// Readings: the value, what kind of number it is, where it comes from and how old it is now. An estimate is never written like a measurement.
const HELP_KIND={measured:'Measured',estimate:'Estimate, not measured',counted:'Counted',result:'Test result',unknown:''}
const helpAge=r=>r.at?(s=>s<172800?agoText(s):Math.round(s/86400)+' days ago')(Math.max(0,Date.now()/1000-r.at)):r.day?'on '+r.day:r.kind==='unknown'?'':'time not known'
const helpFrom=r=>[...(r.kind==='stated'?['Stated by '+r.source]:r.kind==='unknown'?['It would come from '+r.source]:[HELP_KIND[r.kind],'from '+r.source]),helpAge(r)].filter(Boolean).join(' · ')
function helpReadings(p,list){
 let all_=list.map(r=>{let row=el(p,'div','','helpstate reading '+r.kind);row.dataset.key=r.key;let t=el(row,'div');el(t,'b',r.name+': '+r.value);let from=el(t,'small',helpFrom(r));if(r.page)btn(row,'arrow-right','Show me',()=>helpGo(r.page,r.label),'Show me “'+r.label+'” in Preferences, '+r.page);return [from,r]})
 let turn=setInterval(()=>{if(!p.isConnected)return clearInterval(turn);for(let [e,r] of all_)e.textContent=helpFrom(r)},10000)   // a page left open does not call an old number new
}
// The whole report is on the screen before it can be copied, and what stands there is what is copied.
function helpReport(p,text){
 let open_=btn(p,'clipboard','Report to copy…',()=>{
  open_.hidden=true;let box=el(p,'div','','helpreport');el(box,'p','This is everything in the report. Read it first. You can delete lines. Nothing is sent; you decide where you paste it.')
  let shown=el(box,'textarea');shown.value=text;shown.spellcheck=false;shown.setAttribute('aria-label','Report, exactly as it will be copied')
  let row=el(box,'div','','row');btn(row,'copy','Copy this text',()=>post('copy',{text:shown.value})).className='primary';btn(row,'x','Close the report',()=>{box.remove();open_.hidden=false;open_.focus()});icons();shown.style.height=shown.scrollHeight+4+'px';shown.focus();shown.setSelectionRange(0,0)})   // all of it, without a scroll bar of its own
}
function helpLook(box){
 let draw=()=>{if(box.querySelector('.helpreport'))return   // a report that is being read or shortened stays as it is
  let open_=[...box.querySelectorAll('details[open]')].map(d=>d.id);box.replaceChildren();if(!helpSeen)return
  let bad=helpSeen.rows.filter(r=>r.state==='problem'),rest=helpSeen.rows.filter(r=>r.state!=='problem')
  el(box,'p',bad.length?bad.length===1?'One thing needs attention.':bad.length+' things need attention.':'DENBOX found nothing that needs attention.').setAttribute('role','status')
  helpRows(box,bad);let d=el(box,'details');d.id='helprest';el(d,'summary','Everything else DENBOX looked at');helpRows(d,rest)
  let g=el(box,'details');g.id='helpreadings';el(g,'summary','Readings of this Mac');helpReadings(g,helpSeen.readings);helpReport(box,helpSeen.report);for(let i of open_)$(i).open=true;icons()}
 let ask=()=>{let mine=pane;again.disabled=true;if(!helpSeen){box.replaceChildren();el(box,'p','Looking at this Mac…','muted').setAttribute('role','status')}
  healthAsk('help').then(v=>{helpSeen=v;if(pane===mine&&box.isConnected){draw();helpVersion()}}).catch(e=>{if(pane!==mine||!box.isConnected)return;box.replaceChildren();el(box,'p','DENBOX could not look at this Mac: '+e.message+' The articles below work all the same.','toolerror').setAttribute('role','alert')}).finally(()=>again.disabled=false)}
 let again=btn(box.previousSibling,'refresh-cw','Look again',ask);draw();ask()
}
function helpVersion(){
 let e=$('helpversion');if(!e)return;let v=helpSeen?.version||'',plain=/^\d+\.\d+\.\d+$/.test(v)
 e.textContent='Fixed texts for DENBOX AI '+HELP.version+'. They are part of the app. No AI model writes or changes them.'+(plain&&v!==HELP.version?' This app is version '+v+', so a text may not fit exactly.':v&&!plain?' This is a development copy of the app.':'')
}
function helpDraw(){
 modal.scrollTop=0;pane.replaceChildren();let a=HELP.articles.find(a=>a.id===helpAt);if(!a)helpAt=null
 let slot=el(pane,'div');slot.id='helppresenter';slot.hidden=true
 if(a){
  btn(pane,'arrow-left','All articles',()=>helpShow(null));el(pane,'h2',a.title).tabIndex=-1
  for(let t of a.text)helpText(pane,'p',t)
  let ol=el(pane,'ol','','helpsteps')
  for(let s of a.steps){let li=helpText(ol,'li',s.text);if(s.page)btn(el(li,'div'),'arrow-right','Show me',()=>helpGo(s.page,s.label),'Show me “'+s.label+'” in Preferences, '+s.page)}
  if(a.after)helpText(pane,'p',a.after)
  el(pane,'h3','See also');helpList(pane,a.see.map(id=>HELP.articles.find(x=>x.id===id)))
 }else{
  let seek=el(pane,'input','','helpseek'),count=el(pane,'p','','muted'),list=el(pane,'div');seek.type='search';seek.placeholder='Search Help';seek.setAttribute('aria-label','Search Help');seek.value=helpFind;count.setAttribute('role','status')
  let now=el(pane,'section');el(el(now,'div','','row'),'h3','What DENBOX sees now');let box=el(now,'div'),topics=el(pane,'div')
  for(let t of HELP.topics){el(topics,'h3',t);helpList(topics,HELP.articles.filter(a=>a.topic===t))}
  let sift=()=>{
   helpFind=seek.value;let q=helpFind.trim(),found=q?helpSearch(q):[];list.replaceChildren();now.hidden=topics.hidden=!!q&&found.length>0;count.hidden=!q
   count.textContent=!q?'':found.length?found.length===1?'One article or setting':found.length+' articles and settings, the best match first':'No article matches. Try one or two plain words, such as memory, backup or microphone, or choose a subject below. Help does not send your words anywhere.'
   helpFound(list,found);icons()}
  seek.oninput=sift
  seek.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)list.querySelector('button')?.click();else if(e.key==='Escape'&&seek.value){e.preventDefault();e.stopPropagation();seek.value='';sift()}}
  sift();helpLook(box)
 }
 el(pane,'p','','muted').id='helpversion';helpVersion()
 if(a&&helpPresenter){slot.hidden=false;helpPresenter(slot,a)}
}
PAGES.Help=helpDraw
