// The DENBOX engine, the small model that belongs to the app (docs/ENGINE_PAGE.md): its page in Preferences, its part of “How this answer was made”, the line under a correction, the question before
// anything goes to an outside AI, and the word to the app that a finished answer stands on the page. Everything shown is what the app reported; null is “not known”, never a guess.
const engineAsk=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('engine',{op,id,args})})
const engineUI={offers:new Map(),lates:new Map(),outside:null,open:new Set(),view:null,pick:null}
// ---- does the answer stand there? The app names the answers it waits for. Each is confirmed after the page was painted, with the text that was really drawn; nothing is said while the window is hidden.
const drawnWait=new Map
function drawnAsk(list){drawnWait.clear();for(let [t,r] of list||[])drawnWait.set(t,r);drawnSoon()}
function drawnSoon(){if(drawnWait.size&&!document.hidden)requestAnimationFrame(()=>setTimeout(drawnTell))}
function drawnTell(){
 if(document.hidden)return
 for(let [turn,revision] of [...drawnWait]){
  let r=rows.find(r=>r[0]===turn),reply=r&&r[2]!==null&&document.querySelector('#thread>#t'+turn+'>.assistant');if(!reply||reply.stands!==r[2])continue
  if(r[2].trim()&&(!reply.textContent.trim()||chat.getClientRects().length&&!reply.offsetHeight))continue   // the chat can lie under the Code page: then it counts that the text is there
  drawnWait.delete(turn);engineAsk('drawn',{turn,revision,chars:[...r[2]].length}).catch(()=>{})
 }
}
document.addEventListener('visibilitychange',drawnSoon)
// ---- small words
const ENGINE_STATE={working:'It is working on something now.',resting:'Ready. It starts when something has to be worked out, and rests otherwise.',checking:'Its file is being checked.',waiting:'It waits.',missing:'Its model is not here. The plain rules below still work.',broken:'Its model cannot be used. The plain rules below still work.',off:'Switched off.',unknown:'Not known.'}
const ENGINE_GROUP={A:'Answers that do not come, repeat themselves or are not shown',B:'Steps that need more thought',C:'Tools, pages and tasks',D:'Your corrections',E:'Current information',F:'The app and this Mac'}
const ENGINE_SCOPE={task:'Only for one task',chat:'Only in one chat',project:'In one project',person:'For you, everywhere',app:'About the app itself'}
const ENGINE_LEARNT={candidate:'On trial, not used by itself yet',proven:'Worked in tests',used:'In use',retired:'No longer used'},ENGINE_BY={code:'plain code, no model',small:'the small model',deep:'the stronger model',person:'you'},ENGINE_END={done:'',failed:'did not work',unknown:'not known how it ended'}
const engineDay=t=>new Date(t*1000).toLocaleDateString([],{dateStyle:'medium'}),engineWhen=t=>new Date(t*1000).toLocaleString([],{dateStyle:'medium',timeStyle:'short'}),engineTimes=n=>n===1?'once':n+' times',engineLine=(...a)=>a.filter(Boolean).join(' · '),engineEnd=t=>/[.!?…]$/.test(t)?t:t+'.'
const engineHere=()=>modal.open&&settingsPage==='DENBOX engine'&&!!$('enginebody')
// ---- the page in Preferences
PAGES['DENBOX engine']=()=>{
 el(pane,'p','The DENBOX engine is a small AI model that comes with the app. Fixed rules notice when something goes wrong and put it right where they can. In this version they work alone. Where no rule settles something, the engine may be asked one day, and then it may only offer a button or leave it to you. It repairs nothing by itself, and it gets nothing of your messages. Everything stays on this Mac.')
 el(pane,'p','It is not your model. Your model writes every answer in your chats; whatever you download, choose or remove changes nothing here, and the engine never takes its place.','muted')
 let err=el(pane,'p','','toolerror');err.id='engineerror';err.hidden=true;err.setAttribute('role','alert')
 let fix=el(pane,'label','','consentline'),tick=el(fix,'input');tick.type='checkbox';tick.id='replyrepair';tick.checked=prefs['replies.repair']!=='Off';let say=el(fix,'span');el(say,'b','Try once more when an answer stops or repeats itself');el(say,'small','With the same model, once for each message. When this is off, DENBOX still says what is going on, and Stop still works.');tick.onchange=()=>setPref('replies.repair',tick.checked?'':'Off')
 let body=el(pane,'div','','enginebody');body.id='enginebody';if(engineUI.view)engineDraw(engineUI.view);else el(body,'p','Asking the engine…','muted').setAttribute('role','status')
 engineLoad()
}
async function engineLoad(){let v;try{v=await engineAsk('view')}catch(e){if(engineHere()){engineDraw(null);engineSay(e.message)}return}engineShow(v)}
function engineShow(v){engineUI.view=v;if(engineHere())engineDraw(v)}
function engineSay(t){let e=$('engineerror');if(!engineHere()||!e)return message(t);e.textContent=t;e.hidden=false;e.scrollIntoView({block:'nearest'})}
// One press: the buttons of its row rest until the app has answered, and the page shows what is so then. A button that rests loses the keyboard, so its place is noted before.
async function engineDo(row,op,args,said){
 let e=$('engineerror'),back=engineHere()?keepFocus($('enginebody')):()=>{};if(e)e.hidden=true;for(let b of row?.querySelectorAll('button,input')||[])b.disabled=true
 try{let v=await engineAsk(op,args);row?.querySelector('.engineedit')?.classList.remove('engineedit');engineShow(v);if(engineHere())back();if(said)announceText(said);return v}catch(x){if(engineHere()){engineDraw(engineUI.view);for(let b of row?.isConnected?row.querySelectorAll('.engineedit button,.engineedit input'):[])b.disabled=false;back()}engineSay(x.message)}
}
const engineRow=(box,key,title,...lines)=>{let r=el(box,'div','','note'),t=el(r,'div');r.dataset.key=key;el(t,'b',title);for(let l of lines)if(l)el(t,'small',l);return r}
const engineTick=(r,on,name,fn)=>{let c=document.createElement('input');c.type='checkbox';c.checked=on;c.setAttribute('aria-label',name);c.onchange=()=>fn(c.checked);r.prepend(c);return c}
// A part that opens. It stays open when the page is drawn again.
function enginePart(box,key,title,about,list,none,draw){
 let d=el(box,'details','','enginepart');d.dataset.part=key;el(d,'summary',title+(list?.length?' ('+list.length+')':''));d.open=engineUI.open.has(key);d.ontoggle=()=>engineUI.open[d.open?'add':'delete'](key)
 if(about)el(d,'p',about,'muted');if(!list)el(d,'p','Not known.','muted');else if(!list.length)el(d,'p',none,'muted');else draw(d,list);return d
}
// Forgetting cannot be undone, so the row asks once, in its own place.
function engineForget(row,ask,label,fn){let was=[...row.childNodes];row.replaceChildren();el(row,'div',ask).setAttribute('role','alert');btn(row,'trash-2',label,()=>fn(row)).classList.add('danger');btn(row,'x','Cancel',()=>{row.replaceChildren(...was);row.querySelector('button')?.focus()}).focus();icons()}
function engineDraw(v){   // held: a row where somebody writes or reads just now. It is put back as it is
 let box=$('enginebody'),held=box.querySelector('.engineedit')?.closest('.note'),at=held?.contains(document.activeElement)&&document.activeElement,back=keepFocus(box),fact=(a,b)=>{let r=el(box,'div','','shortcut');el(r,'span',a);el(r,'small',b)},e=v?.engine;box.replaceChildren()
 if(v?.trouble)el(box,'p',v.trouble,'toolerror').setAttribute('role','status')
 fact('Now',e?engineEnd(e.why&&['unknown','off'].includes(e.state)?e.why:ENGINE_STATE[e.state]+(e.why?' '+e.why:'')):'Not known.')
 fact('Its model',e?.model?engineLine(e.model,e.bytes===null?'size not known':bytes(e.bytes)):'Not known.');let mine=hubState?.active;if(!hubState)hubRefresh().then(()=>engineHere()&&hubState&&engineDraw(engineUI.view),()=>{});fact('Your model',mine?modelName(mine):hubState?'None chosen yet':'Not known.')
 el(box,'h3','What you allow');engineAllow(box,v)
 el(box,'h3','Lately');engineLately(box,v?.lately)
 enginePart(box,'rules','What it watches','Each rule can be paused, removed and put back. None of them gives a new permission.',v?.rules,'No rule is there.',engineRules)
 enginePart(box,'memory','What it remembers','Corrections and preferences, each with where it counts and where it comes from. The notes for your own model are in Preferences, Memory.',v?.memory,'Nothing yet.',engineMemory)
 if(v?.memory?.some(m=>m.edit))btn(el(box.querySelector('[data-part=memory]'),'div','','row'),'file-down','Save as a file…',async()=>{try{if((await engineAsk('export')).saved)message('Saved')}catch(x){engineSay(x.message)}})
 enginePart(box,'learnt','Ways that worked','When you pressed a button that the engine offered, and a look at the app showed that it helped, that button is offered at once the next time, without the model. Nothing is done before you press it.',v?.procedures,'None yet.',engineWays)
 enginePart(box,'waiting','Questions waiting for a connection','They come from a message that could not be looked up, when you said that it should be done later. Each is looked up once when there is a connection again, if looking things up is still allowed then.',v?.waiting,'None.',(d,l)=>{for(let w of l){let sure=w.state==='waiting',r=engineRow(d,'q'+w.id,w.question,engineLine('asked '+engineWhen(w.at),sure&&'dropped after '+engineWhen(w.until)),!sure&&(w.state==='sending'?'It is being looked up now.':'It was broken off and may have been looked up already, so it is not repeated by itself.'));btn(r,sure?'x':'trash-2',sure?'Withdraw':'Remove',()=>engineDo(r,'withdraw',{id:w.id},sure?'Withdrawn. It will not be looked up.':'Removed'),(sure?'Withdraw the question: ':'Remove the question: ')+w.question)}})
 enginePart(box,'knowledge','Facts that age','Looked up for a question of yours and kept with their source. While one is good, it goes along with a message that asks for the same.',v?.knowledge,'None.',(d,l)=>{for(let k of l){let r=engineRow(d,'k'+k.id,k.claim,engineLine(k.source||'source not known',k.fetched===null?'date not known':'from '+engineDay(k.fetched),k.old?'too old to rely on':k.until&&'good until '+engineDay(k.until)));btn(r,'trash-2','',()=>engineDo(r,'knowledge',{id:k.id,do:'forget'},'Forgotten'),'Forget: '+k.claim)}})
 enginePart(box,'versions','Versions and details','',v&&(v.versions||[]),'',()=>{});engineVersions(box.querySelector('[data-part=versions]'),v)
 if(held)[...box.querySelectorAll('.note')].find(n=>n.dataset.key===held.dataset.key)?.replaceWith(held)
 icons();at&&at.isConnected?at.focus({preventScroll:true}):back()
}
// Two switches of the engine alone; the second one is there only when something can use it, or to switch it off. The settings for your own model (looking things up for a message, cloud answers) are others: they open nothing here, and nothing here changes them.
const ENGINE_ALLOW=[['research','engineweb','Looking things up on the web',(on)=>on?'Allowed. The engine may look up short public questions, never your files or a private word, in a browser that is signed in nowhere. Each time you see the exact words first, and nothing goes out without your yes.':'Off. The engine looks nothing up.','This is for the engine only. What a message of yours may look up is set in Preferences, Privacy.'],
 ['outside','engineout','Asking an outside AI',(on,v)=>(on?'Allowed when neither model here can go on. Each time you see the provider, the exact text, the purpose and the cost first, and nothing goes out without your yes.':'Off. No question about a trouble goes to an outside AI. If you switch it on, each text still needs your yes after you have seen it.')+engineWho(v.service),'At present it counts for one thing: when your model cannot finish an answer, you can ask an online model why. Cloud models for your chats are set under “Cloud AI” in Preferences, Model.']]
const engineWho=s=>!s?' Which service it would ask is not known.':!s.name?' '+s.missing:' Chosen: '+engineEnd(s.name+(s.model?', with the model '+s.model:''))+(s.missing?' It cannot be asked now: '+s.missing:s.told?' '+s.told:'')
// Which service: only those that are connected already, so no key is entered here. Choosing one sends nothing and allows nothing.
function engineService(c,v){
 let s=v?.service;if(!s)return;let row=el(c,'div','','row')
 let pick=btn(row,'plug',s.name?'Choose another service…':'Choose a service…',()=>{if(engineUI.pick){engineUI.pick.remove();engineUI.pick=null;pick.setAttribute('aria-expanded',false)}else enginePick(c,pick)});pick.setAttribute('aria-expanded',!!engineUI.pick)
 if(s.name){btn(row,'x','Use none',()=>engineDo(row,'service',{kind:'none',model:null,company:null},'No service is chosen now'),'Use no AI service for the engine')
  let l=el(c,'label','','consentline'),i=el(l,'input'),t;i.type='checkbox';i.checked=s.free;i.id='enginefree';el(el(l,'span'),'b','Only ask what costs nothing');t=el(c,'small',s.free?'A price that the service does not say counts as paid, and then it is not asked.':'It may ask a model that costs money. What it can cost stands in each question, before your yes.');t.id='enginefreesay';i.setAttribute('aria-describedby',t.id)
  i.onchange=()=>engineDo(l,'free',{on:i.checked},'Only ask what costs nothing: '+(i.checked?'on':'off'))}
 if(engineUI.pick)c.append(engineUI.pick)
}
async function enginePick(c,button){
 let d=engineUI.pick=el(c,'div','','enginepick');d.setAttribute('role','group');d.setAttribute('aria-label','Services you have connected');button.setAttribute('aria-expanded',true);el(d,'p','Looking which services are connected…','muted').setAttribute('role','status')
 let v;try{v=await engineAsk('services')}catch(e){if(engineUI.pick===d){d.remove();engineUI.pick=null;button.setAttribute('aria-expanded',false)}return engineSay(e.message)}if(engineUI.pick!==d)return
 const choose=async(s,m)=>{engineUI.pick=null;if(await engineDo(d,'service',{kind:s.kind,model:m.model,company:m.company},s.name+' is chosen. Nothing was sent.'))$('engineout')?.querySelector('[aria-expanded]')?.focus({preventScroll:true});else if(engineHere()){engineUI.pick=d;for(let b of d.querySelectorAll('button,input'))b.disabled=false;engineDraw(engineUI.view);$('engineerror').hidden=false}}
 d.replaceChildren();el(d,'p',v.rows.length?'These are connected already, and the engine uses that connection. Choosing one sends nothing: every question still shows you its exact words and where they go, and asks.':'You have connected no AI service yet. Ollama, LM Studio and a Hugging Face account are connected in Preferences, Model. Then they can be chosen here, without entering a key again.','muted')
 if(!v.rows.length)btn(el(d,'div','','row'),'','Open that page',()=>settings('Model'))
 for(let s of v.rows){
  let r=engineRow(d,'s'+s.kind,s.name,engineLine(s.place,s.here?'on this Mac':'not on this Mac')),l=el(r,'div','','row'),say=el(r,'small');say.setAttribute('role','status');let had=new Set
  const offer=m=>{let k=m.model+' '+(m.company||'');if(had.has(k))return;had.add(k);btn(l,'check',m.model+(m.company?', run by '+m.company:''),()=>choose(s,m),'Choose '+m.model+(m.company?', run by '+m.company:'')+', at '+s.name)}
  for(let m of s.models)offer(m)
  if(s.kind!=='huggingface'){say.textContent='Asking '+s.name+' for its models…';hubAsk('servermodels',{kind:s.kind}).then(x=>{let ok=x.models.filter(m=>!m.why);for(let m of ok)offer({model:m.model,company:null});say.textContent=ok.length?'':'It has no model that can be used here.';icons()},e=>{say.textContent=e.message});continue}
  let f=el(r,'div','','row'),name=el(f,'input');name.maxLength=200;name.placeholder='owner/name of a model';name.autocomplete='off';name.spellcheck=false;name.setAttribute('aria-label','Model at Hugging Face, as owner/name')
  const look=async()=>{let model=name.value.trim();if(!model)return name.focus();say.textContent='Asking Hugging Face which companies run it…';try{let x=await hubAsk('cloudproviders',{model});for(let company of x.providers)offer({model,company});say.textContent='Choose the company that runs it. The text of a question would go there.';icons()}catch(e){say.textContent=e.message}}
  btn(f,'search','Show who runs it',look);name.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();look()}}
 }
 icons();if(document.activeElement===document.body)button.focus({preventScroll:true})
}
function engineAllow(box,v){
 for(let [what,id,title,say,other] of ENGINE_ALLOW){if(what==='outside'&&!v?.asks&&!v?.allowed?.outside)continue;let on=v?.allowed?.[what]??null,c=el(box,'section','','linkcard'),l=el(c,'label','','consentline'),i=el(l,'input'),s
  c.id=id;i.type='checkbox';el(el(l,'span'),'b',title);s=el(c,'small',on===null?'Not known.':say(on,v)+(other&&' '+other));s.id=id+'say';i.setAttribute('aria-describedby',s.id);i.checked=!!on;i.disabled=on===null
  i.onchange=()=>engineDo(null,'allow',{what,on:i.checked},title+': '+(i.checked?'on':'off'));if(what==='outside')engineService(c,v)}
}
function engineLately(box,l){
 if(!l)return void el(box,'p','Not known.','muted');let n=[['Noticed',l.noticed],['Solved',l.solved],['You were asked',l.asked],['Still open',l.open]],known=n.filter(x=>x[1]!==null),since=l.since===null?'':' since '+engineWhen(l.since)
 el(box,'p',known.length===n.length&&known.every(x=>!x[1])&&!l.lines.length?'Nothing went wrong'+since+'.':(since?'S'+since.slice(2)+': ':'')+n.map(([w,k],i)=>(i||!since?w:w.toLowerCase())+' '+(k===null?'not known':k)).join(' · '))
 const line=(p,x)=>{let r=el(p,'div','','shortcut');el(r,'span',x.text);el(r,'small',engineWhen(x.at))};for(let x of l.lines.slice(0,3))line(box,x)
 if(l.lines.length>3){let d=el(box,'details','','enginepart');d.open=engineUI.open.has('lately');d.ontoggle=()=>engineUI.open[d.open?'add':'delete']('lately');el(d,'summary','Earlier ('+(l.lines.length-3)+')');for(let x of l.lines.slice(3))line(d,x)}
}
function engineRules(d,list){
 for(let [g,name] of Object.entries(ENGINE_GROUP)){let mine=list.filter(r=>r.group===g);if(!mine.length)continue
  let key='rules.'+g,off=mine.filter(r=>r.state!=='on').length,s=el(d,'details','','enginepart'),drawn=false;s.dataset.part=key;el(s,'summary',name+' ('+mine.length+(off?', '+off+' off':'')+')')
  // There are many rules, so the rows of a group are made when it is opened.
  const fill=()=>{if(drawn)return;drawn=true;let all=el(s,'div','','row'),on=off===mine.length;all.dataset.key='g'+g;btn(all,on?'play':'pause',on?'Switch all of these on':'Pause all of these',()=>engineDo(all,'rule',{id:g,do:on?'on':'off'},on?'On':'Paused'),(on?'Switch on: ':'Pause: ')+name)
  for(let x of mine){let gone=x.state==='removed',r=engineRow(s,'r'+x.id,x.title,...(gone?['Removed. Nothing is watched here.']:['Looks at: '+engineEnd(x.notices),'May do: '+engineEnd(x.may)+(x.model?' If that does not help, the engine may offer a button.':'')]))
   if(gone){btn(r,'undo-2','Put back',()=>engineDo(r,'rule',{id:x.id,do:'restore'},'Put back'),'Put back: '+x.title);continue}
   engineTick(r,x.state==='on','Watch: '+x.title,on=>engineDo(r,'rule',{id:x.id,do:on?'on':'off'},on?'On':'Paused'));btn(r,'trash-2','',()=>engineDo(r,'rule',{id:x.id,do:'remove'},'Removed. You can put it back.'),'Remove: '+x.title)}icons()}
  s.open=engineUI.open.has(key);if(s.open)fill();s.ontoggle=()=>{engineUI.open[s.open?'add':'delete'](key);if(s.open)fill()}}
}
function engineMemory(d,list){
 for(let [s,name] of Object.entries(ENGINE_SCOPE)){let mine=list.filter(m=>m.scope===s);if(!mine.length)continue;el(d,'h4',name)
  for(let m of mine){
   let r=engineRow(d,'m'+m.id,m.text,engineLine(m.where&&(s==='project'?'Project “':'“')+m.where+'”',m.when&&'when: '+m.when),engineLine('From: '+(m.source||'not known'),m.at===null?'date not known':engineDay(m.at),m.used===null?'':m.used?'used '+engineTimes(m.used):'not used yet'),m.why&&'Believed because: '+engineEnd(m.why))
   engineTick(r,m.on,'Use: '+m.text,on=>engineDo(r,'memory',{id:m.id,do:on?'on':'off'},on?'Used again':'Not used any more'));if(m.edit)btn(r,'pencil','',()=>engineEdit(r,m),'Change: '+m.text);btn(r,'trash-2','',()=>engineForget(r,'Forget “'+m.text+'”? This cannot be undone.','Forget',row=>engineDo(row,'memory',{id:m.id,do:'forget'},'Forgotten')),'Forget: '+m.text)}}
}
function engineEdit(r,m){
 r.replaceChildren();let t=el(r,'div','','engineedit'),a=el(t,'textarea');a.value=m.text;a.rows=2;a.setAttribute('aria-label','Change what is remembered');let row=el(t,'div','','row'),save=btn(row,'check','Save',()=>a.value.trim()?engineDo(r,'memorytext',{id:m.id,text:a.value.trim()},'Saved'):a.focus());save.className='primary';fitsIn(a,300,save)
 const leave=()=>{t.classList.remove('engineedit');engineDraw(engineUI.view);[...pane.querySelectorAll('.note')].find(n=>n.dataset.key==='m'+m.id)?.querySelector('button')?.focus()};btn(row,'x','Cancel',leave);a.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();leave()}};icons();a.focus()
}
function engineWays(d,list){
 for(let p of list){let r=engineRow(d,'p'+p.id,p.name,p.when&&'When: '+engineEnd(p.when),engineLine(ENGINE_LEARNT[p.state],p.tried===null||p.worked===null?'how often it worked is not known':p.tried>1?'worked '+p.worked+' of '+p.tried+' times':p.tried?'tried once, '+(p.worked?'and it worked':'and it did not work'):'not tried yet',p.version&&'for version '+p.version))
  if(p.state!=='retired')engineTick(r,p.on,'Use: '+p.name,on=>engineDo(r,'procedure',{id:p.id,do:on?'on':'off'},on?'Used again':'Not used any more'));btn(r,'trash-2','',()=>engineForget(r,'Forget “'+p.name+'”? This cannot be undone.','Forget',row=>engineDo(row,'procedure',{id:p.id,do:'forget'},'Forgotten')),'Forget: '+p.name)}
}
const ENGINE_VERSION={active:'Used now',before:'The one before',kept:'Kept',rejected:'Not good enough, never used'}
function engineVersions(d,v){
 let e=v?.engine,fact=(a,b)=>{let r=el(d,'div','','shortcut');el(r,'span',a);el(r,'small',b)},size=(n,f)=>n==null?'Not known.':f(n);if(!v)return;d.querySelector('p')?.remove()
 for(let x of v.versions||[]){let r=engineRow(d,'v'+x.id,x.name,engineLine(ENGINE_VERSION[x.state],x.at!==null&&engineDay(x.at)),x.note);if(x.state==='before')btn(r,'undo-2','Go back to this one',()=>engineDo(r,'version',{to:x.id},'The engine uses '+x.name+' now'),'Go back to the one before: '+x.name)}
 fact('Memory while it works',size(e.memory,bytes));fact('How much it can read at a time',size(e.context,n=>n.toLocaleString('en-US')+' tokens'));if(e.deep?.here)fact('Stronger model for hard steps',engineLine(e.deep.name,e.deep.bytes!==null&&bytes(e.deep.bytes)));fact('Exact build',e.revision||'Not known.')
}
// ---- “How this answer was made”: work stands before the sources, rest after them
async function engineMade(work,rest,turn,room,v){
 let m=null,why='',places=turnInfo(rows.find(r=>r[0]===turn)?.[8]||'')?.chat;try{m=await engineAsk('made',{turn,room})}catch(e){why=e.message}if(!work.isConnected)return
 const by=v.groups[0]?.rows.find(r=>r.name==='Model')?.value
 const show=(m,a=keepFocus(work))=>{work.replaceChildren();rest.replaceChildren()
  el(work,'h3','The DENBOX engine');el(work,'p',by?'The answer was written by '+by+'. What the engine did beside it:':'Which model wrote the answer is not known. What the engine did beside it:','muted')
  if(!m?.did)el(work,'p','Not known.'+(why?' '+why:' Nothing was recorded for this answer.'));else if(!m.did.length)el(work,'p','Nothing. It was not needed.')
  else{let o=el(work,'ol','','runtools');for(let x of m.did){let i=el(o,'li',x.text);el(i,'small',' · '+engineLine(ENGINE_BY[x.by],ENGINE_END[x.state],x.at!==null&&engineWhen(x.at)),'muted')}}
  if(m)engineMarks(work,m,turn,room,show)
  let from=[...(v.sources.length?[]:(places?.places||[]).map(s=>({name:s.title||s.url||'',place:s.url?turnHost(s.url):'',seen:s.at}))),...(m?.sources||[])]
  if(from.length){el(rest,'h3',v.sources.length?'More sources':'Sources');let o=el(rest,'ul','','runtools');for(let s of from)el(o,'li',engineLine(s.name,s.place,s.seen?'checked at '+s.seen:s.at&&'checked '+engineWhen(s.at)))}
  el(rest,'h3','Outside help');if(!m?.outside)el(rest,'p','Not known whether the engine asked an outside AI.');else if(!m.outside.length)el(rest,'p','None. The engine asked no outside AI.');else{let o=el(rest,'ul','','runtools');for(let x of m.outside)el(o,'li',engineLine(x.provider,x.purpose,x.chars===null?'':x.chars.toLocaleString('en-US')+' characters sent',x.cost===null?'cost not known':x.cost,x.at!==null&&engineWhen(x.at)))}
  let open=[...(places?.open||[]),...(m?.uncertain||[])];el(rest,'h3','What is uncertain');if(open.length){let o=el(rest,'ul','','runtools');for(let t of open)el(o,'li',engineEnd(t))}else el(rest,'p',m?.uncertain?'Nothing was marked as uncertain. That is no proof that all of it is right.':'Not known.')
  icons();a()}
 show(m)
}
// null: there is nothing in this message that could be remembered, and then it is not shown.
const ENGINE_MARK=[['remember','bookmark','Remember this','Keeps how you want things done from now on. You can take it back here or in Preferences, DENBOX engine.']]
function engineMarks(box,m,turn,room,show){
 let set=ENGINE_MARK.filter(x=>m[x[0]]!==null);if(!set.length)return;let l=el(box,'div','','enginemarks')
 for(let [what,i,t,about] of set){let b=btn(l,i,t,async()=>{let back=keepFocus(box);for(let x of l.querySelectorAll('button'))x.disabled=true;try{show(await engineAsk('mark',{turn,room,what,on:!m[what]}),back);announceText(t+(m[what]?': taken back':': noted'))}catch(e){show(m,back);message(e.message)}});b.setAttribute('aria-pressed',m[what]);let s=el(l,'small',about,'muted');s.id='enginemark'+what;b.setAttribute('aria-describedby',s.id)}
}
// ---- a correction in the chat: one line under its message, never a window. Until one is pressed nothing is kept.
function engineOffers(){
 for(let o of engineUI.offers.values()){
  let s=o.room===current&&document.querySelector('#thread>#t'+o.turn);if(!s||s.querySelector(':scope>.engineoffer:not(.enginelate)'))continue
  let a=el(s,'div','','engineoffer');a.tabIndex=-1;a.setAttribute('role','group');a.setAttribute('aria-label','Your correction');if(o.said){engineSaid(a,o);continue}
  el(a,'span','Should DENBOX keep “'+o.text+'”?','grow');let r=el(a,'div','','row')
  for(let [where,i,t] of [['here','message-square','Only here'],o.project&&['project','folder','Remember for this project','Remember for the project “'+o.project+'”'],['always','globe','Remember for all chats'],['no','x','Not now']].filter(Boolean))btn(r,i,t,async()=>{
   for(let b of r.children)b.disabled=true;try{o.said=(await engineAsk('keep',{id:o.id,where})).said;if(where==='no')engineUI.offers.delete(o.id)}catch(e){for(let b of r.children)b.disabled=false;return message(e.message)}
   let had=a.contains(document.activeElement)||document.activeElement===document.body;if(where==='no'){a.remove();if(had)$('q').focus();return}engineSaid(a,o);if(had)a.focus({preventScroll:true});announceText(o.said)},where==='project'?'Remember for the project “'+o.project+'”':t)
 }
 icons()
}
// ---- what could not be looked up without a connection: an offer to do it later, with the exact words, and then to answer again with what was found
function engineLates(){
 for(let o of engineUI.lates.values()){
  let s=o.room===current&&document.querySelector('#thread>#t'+o.turn);if(!s||s.querySelector(':scope>.enginelate'))continue
  let a=el(s,'div','','engineoffer enginelate');a.tabIndex=-1;a.setAttribute('role','group');a.setAttribute('aria-label','Looking it up later')
  const go=async(ok,b)=>{for(let x of a.querySelectorAll('button'))x.disabled=true;try{let v=await engineAsk('lateron',{id:o.id,ok});if(ok){o.state='waiting';o.said=v.said}else engineUI.lates.delete(o.id);a.remove();engineLates();if(ok)document.querySelector('#t'+o.turn+'>.enginelate')?.focus({preventScroll:true});else $('q').focus();announceText(v.said)}catch(e){for(let x of a.querySelectorAll('button'))x.disabled=false;message(e.message)}}
  if(o.state==='ask'){
   el(a,'span','There was no connection. Shall DENBOX look this up when there is one again? “'+o.question+'”'+(o.allowed?'':' Looking things up is switched off for the DENBOX engine.'),'grow');let r=el(a,'div','','row')
   if(o.allowed)btn(r,'search','Look it up later',()=>go(true));else btn(r,'settings-2','Open the setting',()=>{settings('DENBOX engine')},'Open the setting for looking things up');btn(r,'x','No',()=>go(false),'Do not look it up')
  }else{
   icon(a,o.state==='waiting'?'clock':'search');el(a,'span',o.state==='waiting'?o.said:'“'+o.question+'”: '+o.said,'grow');let again=o.state==='found'&&rows.find(r=>r[0]===o.turn)
   if(again)btn(a,'refresh-cw','Answer again with this',()=>{engineUI.lates.delete(o.id);s.querySelector('[data-retry="'+o.turn+'"]')?.click()});if(o.state!=='waiting')btn(a,'x','',()=>{engineUI.lates.delete(o.id);a.remove();$('q').focus()},'Close').className='ghost'
  }
 }
 icons()
}
function engineSaid(a,o){a.replaceChildren();icon(a,'check');el(a,'span',o.said,'grow');btn(a,'','Show',()=>{engineUI.open.add('memory');settings('DENBOX engine')},'Show what the engine remembers').className='ghost';icons()}
workAround('draw',was=>()=>{was();if(engineUI.offers.size){for(let [i,o] of engineUI.offers)if(o.said&&o.room!==current)engineUI.offers.delete(i);engineOffers();if(followLatest)chatEnd()}if(engineUI.lates.size){engineLates();if(followLatest)chatEnd()}})
// ---- before a message is sent: the corrections that go with it, in one quiet line above the message box, with “Not this time” beside each. Nothing is read out while somebody writes.
const engineAlong={key:'',t:0}
function alongSoon(){
 let text=q.value.trim(),room=current,key=room+' '+agentFor+' '+text;if(key===engineAlong.key)return;engineAlong.key=key;clearTimeout(engineAlong.t);if(!text||agentFor||chatComing||typeof room!=='number')return alongDraw([])
 engineAlong.t=setTimeout(async()=>{let rows=[];try{rows=(await engineAsk('along',{room,text:text.slice(0,12000)})).rows}catch{}if(engineAlong.key===key)alongDraw(rows,room)},400)
}
function alongDraw(rows,room){
 let box=$('enginealong');if(!rows.length)return void box?.remove();let open=box?.querySelector('details')?.open,back=box?keepFocus(box):()=>{};if(!box){box=document.createElement('div');box.id='enginealong';box.setAttribute('role','group');box.setAttribute('aria-label','Your corrections that go with this message');composerBox.insertBefore(box,$('attachbar'))}
 box.replaceChildren();let at=box;if(rows.length>1){at=el(box,'details');at.open=!!open;el(at,'summary')}
 const head=()=>{if(at!==box){let n=rows.filter(x=>x.on).length;at.firstChild.textContent=(n===rows.length?n:n+' of '+rows.length)+' of your corrections go along'}};head()
 for(let x of rows){let r=el(at,'div','','alongrow'),t=el(r,'span','','grow'),b=btn(r,'','',async()=>{b.disabled=true;try{let v=await engineAsk('leave',{id:x.id,room,out:x.on});x.on=!x.on;draw();head();announceText(v.said)}catch(e){message(e.message)}b.disabled=false;b.focus({preventScroll:true})})
  const draw=()=>{t.textContent=(x.on?'Your correction goes along: “':'Left out this time: “')+x.text+'”';t.title=x.text;b.textContent=x.on?'Not this time':'Use it again';b.setAttribute('aria-label',b.textContent+': '+x.text)};draw()}
 back()
}
workAround('composer',was=>(...a)=>{let r=was(...a);alongSoon();return r})
// ---- before anything goes to an outside AI: provider, purpose, cost and the exact text. It waits behind a notice, so it never comes up under somebody's hands. Closing it in any way means no.
function engineOutside(o){engineUI.outside=o;noticeKeep('engineoutside',(o.what==='web'?'The DENBOX engine would like to look something up on the web.':'The DENBOX engine cannot go on alone and would like to ask an outside AI.')+' Nothing has been sent.','Look at it',()=>engineQuestion(o))}
function engineQuestion(o){
 if(engineUI.outside?.id!==o.id)return message('That question is no longer open. Nothing was sent.')
 let decided=false,boxes=[];web=o.what==='web';modalStart(web?'Look this up on the web?':'Ask an outside AI?');el(modal,'p',web?'For this one step the words below would go to the web search. Nothing has been sent yet.':'For this one step the text below would go to another company. Nothing has been sent yet. Your model stays as it is, and it still writes your answer.')
 askedFacts(modal,[['Provider',o.provider],['Goes to',o.place],...(web?[]:[['Model',o.model||'Not known']]),['Purpose',o.purpose],['Cost',o.cost||'Not known. It may cost money.']])
 for(let p of o.parts){let d=el(modal,'details','','cloudpart');d.open=true;el(d,'summary',p.title+' · '+p.text.length.toLocaleString()+' characters');boxes.push(askedText(d,p.text,p.title))}
 for(let t of [o.told,...o.left])if(t)el(modal,'p',t,'muted');let gate=el(modal,'div')
 const answer=ok=>{decided=true;engineUI.outside=null;engineAsk('outside',{id:o.id,mark:o.mark,ok}).then(v=>message(v.said),e=>message(e.message))}
 let yes=command('send',web?'Look this up once':'Send this text once',()=>answer(true));yes.className='primary';askedGate(gate,boxes,ready=>{yes.disabled=!ready});command('x','Do not send it',()=>answer(false)).focus()
 let shut=()=>{if(modal.open)return;modal.removeEventListener('close',shut);if(!decided)answer(false)};modal.addEventListener('close',shut);icons()   // the event of a card before can come late, when this one is open already: that is no answer to this one
}
function engineTake(v){
 if(v.offer){if(!engineUI.offers.has(v.offer.id)){engineUI.offers.set(v.offer.id,v.offer);engineOffers();if(v.offer.room===current){announceText('You corrected something. Under your message you can choose whether DENBOX keeps it.');if(followLatest)chatEnd()}}return}
 if(v.later){let o=v.later,here=o.room===current;engineUI.lates.set(o.id,o);document.querySelector('#t'+o.turn+'>.enginelate')?.remove();engineLates();if(o.state==='found'||o.state==='over')here?announceText('Looked up: '+o.said):message('Looked up: “'+o.question+'”. It stands under your message.');else if(here&&o.state==='ask')announceText('This could not be looked up. Under your message you can choose to have it looked up later.');if(here&&followLatest)chatEnd();return}
 if(v.outside)return engineOutside(v.outside)
 if(v.gone){engineUI.offers.delete(v.gone);if(engineUI.lates.delete(v.gone))for(let a of document.querySelectorAll('.enginelate'))a.remove();if(engineUI.outside?.id===v.gone){engineUI.outside=null;if(noticeKept.delete('engineoutside'))noticeRest()}for(let a of document.querySelectorAll('.engineoffer'))a.remove();engineOffers();engineLates();return}
 if(v.changed){engineAlong.key='';alongSoon();if(engineHere())engineLoad()}
}
engineAsk('open').then(v=>{for(let o of v.offers)engineTake({offer:o});for(let o of v.later)engineUI.lates.set(o.id,o);engineLates();if(v.outside)engineTake({outside:v.outside})},()=>{})   // what was open before the page was loaded again
