// Preferences → Models. The first start is in firstrun.js. Every button asks the app to do the real thing.
const hubAsk=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('models',{op,id,...args})})
let hubState=null,hubProgress={},doctorReport=null
// The compatibility doctor's report (doctor.py): what it found in a model folder, in words, with what to do about each problem.
const DOCTOR_VERDICT={blocked:['circle-x','Cannot be used yet'],attention:['triangle-alert','Can be used, with warnings'],passed:['circle-check','Passed the file checks']}
const DOCTOR_CAP={declared:'described by the model, not yet tested',unsupported:'not usable',supported:'tested'}
function drawDoctor(parent,r,act){
 let box=el(parent,'section','','doctor '+r.verdict);box.id='doctor';box.setAttribute('aria-labelledby','doctorhead')
 let h=el(box,'h3','Compatibility report · '+r.folder);h.id='doctorhead';h.tabIndex=-1
 let [ic,words]=DOCTOR_VERDICT[r.verdict]||['circle-help',r.verdict],v=el(box,'p','','doctorverdict');icon(v,ic);el(v,'b',words)
 let f=r.facts,bits=[f.format||'format unknown',f.architecture||'architecture unknown',f.kind,f.quantization?.bits?f.quantization.bits+'-bit':null,f.weights_bytes?gb(f.weights_bytes)+' of weights':null,f.memory_estimate_gb?'about '+f.memory_estimate_gb+' GB memory (estimate)':null,f.license?'license '+f.license:'license not stated'].filter(Boolean)
 el(box,'p',bits.join(' · '),'muted')
 let caps=el(box,'ul','','doctorcaps');for(let [k,c] of Object.entries(r.capabilities||{}))el(caps,'li',(k==='text'?'Text':k==='pictures'?'Pictures':k)+': '+(DOCTOR_CAP[c.status]||c.status)+'. '+c.why)
 let list=el(box,'ul','','doctorfind');if(!r.findings.length)el(list,'li','No problems found.')
 for(let x of r.findings){let li=el(list,'li','','doctor-'+x.level);el(li,'b',(x.level==='blocker'?'Problem: ':x.level==='warning'?'Warning: ':'Note: ')+x.text);el(li,'small',' '+x.code);el(li,'p','What to do: '+x.action,'muted')}
 el(box,'p','Checked '+String(r.checked).replace('T',' ').slice(0,16)+' for the '+(r.scope||'built-in runtime')+', by reading the files only. No code from the folder was run and nothing was sent anywhere.','muted')
 let b=el(box,'div','','row'),bad=r.verdict==='blocked';if(!bad&&!r.adding)btn(b,'check','Use this model',()=>act('import',{again:1})).className='primary';if(bad)btn(b,'refresh-cw','Check again',()=>act(r.adding?'import':'doctor',{again:1})).className='primary';btn(b,'save','Save report…',()=>act('doctorSave',{}));btn(b,'x','Close report',()=>{doctorReport=null;box.remove()})
 icons()
}
function doctorShown(){let h=$('doctorhead');if(!h)return;h.scrollIntoView({block:'start'});h.focus();announceText('Compatibility report: '+(DOCTOR_VERDICT[doctorReport?.verdict]||['',''])[1]+'. '+doctorReport.findings.filter(x=>x.level==='blocker').length+' problem(s).')}
const gb=n=>n==null?'unknown':(n/1e9).toFixed(n<1e9?2:1)+' GB'   // files and disks, in the units macOS uses for them; memory is gb1
const modelName=a=>!a?'No model chosen':(a.repo||a.model||'').split('/').pop()+(a.variant?' · '+a.variant:'')
// The suggested models have a short name for the places one looks at all the time; the full one stays in the tip and in Preferences.
const shortName=n=>hubState?.short?.[n]||n
function modelLabel(){let r=routeNow(),a=r?r.model:hubState?.active;return routeWords(r)?routeWords(r)+(r.why?'':' · On this Mac'):!a?setupWords()?.[0]||(hubState?.installed?.length?'No AI model chosen':'No AI model yet'):shortName(modelName(a))+(a.runtime==='cloud'?' · Cloud (Hugging Face)':a.address?' · goes to '+serverAt(a)+(serverHere(a)?' on this Mac':', not this Mac · asks each time'):' · On this Mac')}
let hubTurn=0,hubSeen=0   // an answer that was asked for earlier can come later: it would say again that nothing has begun
function hubRefresh(){let turn=++hubTurn;return hubAsk('list').then(v=>{if(turn<hubSeen)return hubState;hubSeen=turn;hubState=v;statusText.parentElement.classList.toggle('nomodel',!v.active);if(v.route)route=v.route;modelLine();routeShow();memLook();setupBar();return v})}
const STATE_TEXT={BUSY:'Another download is running',DOWNLOADING:'Downloading',VERIFYING:'Checking files',INSTALLED:'Downloaded',LOADING:'Loading','SMOKE TEST':'Test answer',READY:'Ready',FAILED:'Failed',PAUSED:'Paused',CANCELED:'Canceled'}
function updateTransferBar(bar,v){
 if(!bar)return
 bar.hidden=false
 if(v.total>0&&Number.isFinite(v.done)){
  bar.max=v.total
  bar.value=Math.min(v.total,Math.max(0,v.done))
 }else bar.removeAttribute('value')
 bar.setAttribute('aria-valuetext',progressText(v))
}
let hubNew='',hubAdding=false
function hubReceive(v){hubProgress[v.key]=v;let row=document.querySelector(`[data-model="${CSS.escape(v.key)}"]`);if(row){let s=row.querySelector('.mstate');if(s)s.textContent=progressText(v);updateTransferBar(row.querySelector('progress'),v)}
 let known=hubState?.installed?.find(m=>m.key===v.key)
 if(!row&&!known&&hubNew!==v.key&&['LOADING','SMOKE TEST'].includes(v.state)&&pane?.dataset.page==='Model'&&!hubState?.downloads?.some(d=>d.key===v.key)){hubNew=v.key;PAGES.Model();return firstProgress(v)}   // a folder that was just added stands in the list while it is tested
 if(v.tight||['READY','FAILED','PAUSED','CANCELED'].includes(v.state)&&(!v.testing||v.state==='READY'&&(hubState?.first?.key===v.key||known&&known.state!=='READY'))){   // a model can be used from its test answer on, while the tests after it still run
  hubRefresh().then(()=>{if(pane?.dataset.page==='Model')PAGES.Model()})}
 firstProgress(v)}
// The model in the owner's oMLX: tested only when somebody presses this.
let controlTesting=false
function controlTest(box,key,done){let b=btn(box,'refresh-cw',controlTesting?'Testing…':'Test it now',async()=>{if(controlTesting)return;controlTesting=true;b.disabled=true;b.querySelector('span').textContent='Testing…';b.setAttribute('aria-label','Testing…');message('Testing with four questions. The model is loaded as for an answer.');try{let v=await hubAsk('controls',{key});message(v.notice)}catch(e){message(e.message)}finally{controlTesting=false;done()}});b.disabled=controlTesting;b.title='Four questions about working with controls. The model is loaded as for an answer.';return b}
function progressText(v){let t=STATE_TEXT[v.state]||v.state;if(v.state==='DOWNLOADING'&&v.total)t+=` ${gb(v.done)} of ${gb(v.total)} (${Math.floor(100*v.done/v.total)}%)`+(v.speed?` · ${(v.speed/2**20).toFixed(1)} MB/s`:'')+(v.eta?` · about ${Math.ceil(v.eta/60)} min left`:'');if(v.note)t+=' · '+v.note;if(v.message&&v.state!=='DOWNLOADING')t+=' · '+v.message.replace(/^\w+Error: /,'');if(v.testing)t+=' · testing '+{text:'text',picture:'pictures',structured:'answers as data',tools:'tools',controls:'controls by number'}[v.testing];if(v.check?.ok&&v.state==='READY')t+=` · test answer passed, ${gb1(v.check.peak_gb*1e9)} memory used`;return t}
// Memory: what each model needs against what is there (models.py, fit). Ranges, because a conversation differs between models. Every part says where its number comes from.
let fitNow=null,fitSent=0,fitShown=0,fitOlder=()=>{}
const FIT_WORD={fits:'Fits.',tight:'May not fit.',over:'Does not fit.',unknown:''},gb1=n=>(n/2**30).toFixed(1)+' GB',fitSpan=(a,b)=>gb1(a)===gb1(b)?gb1(a):gb1(a).slice(0,-3)+' to '+gb1(b)
const FIT_PART={model:{measured:'Model with a short test answer (measured on this Mac)',file:'Weights (size of the files)',unknown:'Weights'},work:{estimate:'Working space (estimate)'},talk:{estimate:'Conversation (estimate)',unknown:'Conversation'},picture:{estimate:'One picture (estimate)',unknown:'Pictures'}}
function fitText(f){return f.high===null?(f.low>2**28?'Needs at least '+gb1(f.low)+' (estimate). How much more is not known for this model.':'How much memory it needs is not known.'):'Needs about '+fitSpan(f.low,f.high)+' with a conversation of '+f.context.toLocaleString('en-US')+' tokens (estimate).'}
function paintFit(d){
 let f=fitNow?.fits[d.dataset.fit],mark=JSON.stringify([f,fitNow?.room]);d.hidden=!f;if(!f||d.mark===mark)return;d.mark=mark;let [s,box]=d.children;s.replaceChildren();box.replaceChildren();d.dataset.verdict=f.verdict
 if(FIT_WORD[f.verdict])el(s,'b',FIT_WORD[f.verdict]+' ');el(s,'span',fitText(f))
 for(let p of f.parts){let r=el(box,'div','','shortcut');el(r,'span',FIT_PART[p.name][p.source]);el(r,'small',p.high===null?'not known':fitSpan(p.low,p.high))}
 let r=el(box,'div','','shortcut');el(r,'span','Room for a model');el(r,'small',gb1(fitNow.room))
}
function drawFit(parent,key){let d=el(parent,'details','','fit');el(d,'summary');el(d,'div');d.dataset.fit=key;paintFit(d)}
// A model refused only for its size: the reason in the words of the line above it, and it follows a changed limit. Whether it is refused is decided in models.py, not here.
const tooBig=m=>m.status==='incompatible'&&m.need&&m.reasons?.length===1&&m.reasons[0].startsWith('Needs about ')
function bigText(repo,need){
 let f=fitNow?.fits[repo]?.verdict,r=fitNow?.room;if(r&&need*2**30<=r)return'The memory limit has changed since this was checked. Open this page again to check anew.'
 return'Not offered, because it '+(f==='over'?'does not fit':f==='fits'?'fits only with a short conversation':'may not fit')+': it can need '+need.toFixed(1)+' GB (estimate)'+(r?', and DENBOX plans with '+gb1(r)+' for a model.':'.')
}
function drawBig(n,m){n.dataset.big=m.need;n.dataset.repo=m.repo;n.textContent=bigText(m.repo,m.need)}
const planned=()=>+prefs['hub.context']||8192
async function fitAsk(args={}){let mine=++fitSent,v=await hubAsk('fit',{context:planned(),...args});if(mine<fitShown||!v?.fits)return v;fitShown=mine;fitNow=v;for(let d of modal.querySelectorAll('[data-fit]'))paintFit(d);fitSay();return v}
// While a page with estimates is open and PerfLimiter is connected, its limit is read again every 5 seconds and the estimates follow. Nothing runs when the page is closed.
function fitWatch(node){fitAsk().catch(()=>{});const look=async()=>{if(!node.isConnected||!modal.open)return;try{let v=await fitAsk({read:true});if(!v?.link?.on)return}catch{}setTimeout(look,5000)};look()}
function fitSay(){
 let a=$('fitroom'),b=$('fitbest'),v=fitNow,say=(n,t)=>{if(n&&n.textContent!==t)n.textContent=t};if(!v)return
 fitOlder(v.link);for(let n of modal.querySelectorAll('[data-big]'))say(n,bigText(n.dataset.repo,+n.dataset.big))
 say(a,v.link.used?'A model started now may use '+mbText(v.link.mb)+', read from PerfLimiter.'+(v.room<v.link.mb*2**20-2**20?' DENBOX plans with '+gb1(v.room)+', so that macOS and your other apps keep some.':''):'DENBOX plans with '+gb1(v.room)+', 80% of this Mac’s memory.'+(v.link.on?' The limit from PerfLimiter could not be read: see Preferences, Performance.':' To plan with the real limit, connect PerfLimiter in Preferences, Performance.'))
 say(b,v.preferred?'Best choice for this Mac now: '+v.preferred.split('/').pop():'')
}
function hubError(box,e){let p=el(box,'p',e.message,'toolerror');p.setAttribute('role','alert');return p}
PAGES['Model']=async()=>{
 const back=keepFocus(pane);pane.dataset.page='Model';pane.replaceChildren();el(pane,'p','The AI model that answers your messages. Local models run on this Mac and work offline once downloaded. Cloud models send your messages to an online provider and only run when you choose one.','muted')
 if(doctorReport)drawDoctor(pane,doctorReport,(op,args)=>act(op,args))   // at the top, where the page opens after a check
 let v;try{v=await hubRefresh()}catch(e){return hubError(pane,e)}
 if(pane.dataset.page!=='Model')return
 let cur=el(pane,'section','','linkcard');el(cur,'label','Answering now');el(cur,'b',modelName(v.active));el(cur,'small',v.active?(v.active.runtime==='cloud'?'Cloud · Hugging Face Inference Providers · your messages leave this Mac':v.active.address?serverAt(v.active)+(serverHere(v.active)?', on this Mac':', which is not this Mac')+' · that program sees your messages'+(serverHere(v.active)?'':', each time after your yes'):'On this Mac'+(v.active.commit?' · revision '+v.active.commit.slice(0,12):'')):'Choose or download a model below.')
 if(v.trouble)hubError(cur,{message:v.trouble})
 el(pane,'h3','Memory');let space=el(pane,'p','','muted');space.id='fitroom';space.setAttribute('role','status');fitOlder=drawOlder(pane)   // by variable: the page is also drawn after its window was closed
 let plan=el(el(pane,'label','Plan for conversations of '),'select');plan.id='fitplan';for(let n of [4096,8192,16384,32768])el(plan,'option',n.toLocaleString('en-US')+' tokens, about '+(n*.75/1000|0)+',000 words').value=n;plan.value=planned();if(!plan.value)plan.value=8192
 plan.onchange=()=>{setPref('hub.context',plan.value);fitAsk().catch(()=>{})}
 el(pane,'p','This only changes the estimates below, not your chats. Open an estimate to see its parts.','muted')
 el(pane,'h3','On this Mac');let list=el(pane,'div','','checks')
 if(!v.installed.length)el(list,'p','No models yet.','muted')
 for(let m of v.installed){let r=el(list,'div','','check model');r.dataset.model=m.key;icon(r,m.state==='READY'?'circle-check':m.state==='FAILED'?'circle-x':'loader');let t=el(r,'div');el(t,'b',modelName(m)).title=m.imported?m.path||'':m.repo||'';el(t,'span',' · '+gb(m.size)+' · '+(m.kind==='vision'?'text and pictures':'text')+(m.runtime==='omlx'?' · runs with your oMLX':m.runtime==='llama'?' · GGUF':''));el(t,'small',progressText(hubProgress[m.key]||{state:m.state,message:m.error,check:m.check}),'mstate');drawFit(t,m.key)
  if(m.commit&&m.installed&&!m.imported)el(t,'small','Revision '+m.commit.slice(0,12)+' of '+m.repo+'. Its files matched the publisher’s checksums on '+dated(m.installed)+'. Licence: '+(m.license||'not stated')+'.').dataset.revision=m.commit
  if(m.unpaired)el(t,'small',m.unpaired).dataset.unpaired=1
  if(m.state==='READY'&&m.tested)el(t,'small',m.tested.text).dataset.tested=m.tested.state
  let b=el(t,'div','','row');if(m.state==='READY'&&v.active?.key!==m.key)btn(b,'check','Use this model',()=>act('use',{key:m.key}));if(v.active?.key===m.key)el(b,'span','In use','pill granted')
  if(m.runtime==='omlx'&&m.tested?.can?.controls!==true)controlTest(b,m.key,()=>pane?.dataset.page==='Model'&&PAGES.Model())
  if(m.state!=='READY'&&m.runtime!=='omlx'||m.tested?.again||m.spare)btn(b,'refresh-cw',m.state==='READY'?'Test on this Mac':'Check again',()=>act('check',{key:m.key}))
  if(m.imported)btn(b,'x','Remove from list',()=>act('remove',{key:m.key}));else if(!m.key.startsWith('local:'))btn(b,'trash-2','Delete',()=>confirmBox('Delete '+modelName(m)+'?',gb(m.size)+' of model files are deleted from this Mac. Your chats are not affected. You can download it again later.','Delete',()=>act('remove',{key:m.key})))}
 for(let m of v.paused){let r=el(list,'div','','check model warn');r.dataset.model=m.key;icon(r,m.state==='FAILED'?'triangle-alert':'pause');let t=el(r,'div');el(t,'b',modelName(m)||m.key.split('@')[0].split('__').pop());el(t,'small',(m.state==='FAILED'?'Failed: '+(m.error||''):'Paused')+(m.size==null?'':' · '+gb(m.size)),'mstate');let b=el(t,'div','','row');if(m.repo&&m.commit)btn(b,'play','Resume',()=>act('resume',{key:m.key}));btn(b,'x','Discard',()=>confirmBox('Discard this download?',m.size==null?'This download is removed from the list. You can download the model again later.':'The partly downloaded files ('+gb(m.size)+' model) are deleted. You can download it again later.','Discard',()=>act('discard',{key:m.key})))}
 for(let d of v.downloads){
  const r=el(list,'div','','check model');r.dataset.model=d.key;icon(r,'download')
  const t=el(r,'div'),name=d.key.split('@')[0].split('__').pop().replace('--',' · '),previous=hubProgress[d.key]
  const state=previous?.state==='VERIFYING'?previous:d
  el(t,'b',name);el(t,'small',progressText(state),'mstate')
  const bar=el(t,'progress');bar.setAttribute('aria-label','Download progress for '+name)
  updateTransferBar(bar,state)
  const b=el(t,'div','','row')
  btn(b,'pause','Pause',()=>act('pause',{key:d.key}))
  btn(b,'x','Cancel',()=>act('cancel',{key:d.key}))
 }
 let err=el(pane,'p','','toolerror');err.hidden=true;err.setAttribute('role','alert')
 const act=async(op,args)=>{err.hidden=true;try{let v=await hubAsk(op,args);if(v?.doctor!==undefined)doctorReport=v.doctor||null;await PAGES.Model();if(v?.notice)message(v.notice);if(v?.doctor)doctorShown();hubRefresh()}catch(e){if(!err.isConnected||!modal.open)return message(e.message,'OK',()=>{});err.textContent=e.message;err.hidden=false}}
 if(!hubOpen){el(pane,'h3','Browse Hugging Face');el(pane,'p','Find MLX and GGUF models, and see which are recommended for this Mac. DENBOX AI asks huggingface.co only after you open this. It sends the words you type and nothing about you; like any website, huggingface.co sees your internet address.','muted');btn(el(pane,'div','','row'),'search','Open the catalogue',()=>{hubOpen=true;PAGES.Model().then(()=>pane.querySelector('[aria-label="Search models"]')?.focus())})}
 else browseHub(v,err,act)
 if(v.installed.filter(m=>m.state==='READY'&&['bundled','llama'].includes(m.runtime)).length>1)btn(el(list,'div','','row'),'gauge','Measure two models…',()=>benchOpen())
 let imp=el(pane,'div','','row');{let add=btn(imp,'folder-input',hubAdding?'Adding and testing a model…':'Use a model folder already on this Mac',async()=>{hubAdding=true;add.disabled=true;add.querySelector('span').textContent='Adding and testing a model…';try{await act('import',{})}finally{hubAdding=false;if(pane?.dataset.page==='Model'&&!add.isConnected)PAGES.Model();else{add.disabled=false;add.querySelector('span').textContent='Use a model folder already on this Mac'}}});add.disabled=hubAdding}btn(imp,'stethoscope','Check a model folder…',()=>act('doctor',{}));el(pane,'p','A folder with an MLX model, or a GGUF file, from this Mac. It stays where it is. The engines know many kinds of model, such as Llama, Qwen and Gemma, but this version of DENBOX AI was tried with a small Qwen model only. Yours is tested here before it is used.','muted')
 drawServers(pane,v);drawRoutes(pane)
 el(pane,'h3','Cloud AI (optional)');let cl=el(pane,'section','','linkcard');el(cl,'p','Answers come from a model running at an online provider through Hugging Face Inference Providers, using your own Hugging Face account and access token. Before each answer you see the exact text that would be sent (your message, the earlier messages of the chat, your instructions and notes, text read from your files) and decide. Pictures, spoken words, legal cases, answers from Knowledge and what the agent did are never sent. Usage may be charged to your Hugging Face account according to its plan. DENBOX AI never switches to cloud by itself.','muted');cl.classList.add('cloudcard');let intro=cl.firstChild,cmsg
 const reveal=n=>{let d=n?.closest('dialog');if(!d)return;let r=n.getBoundingClientRect(),b=d.getBoundingClientRect();if(r.bottom>b.bottom-12)d.scrollTop+=r.bottom-b.bottom+24;else if(r.top<b.top+12)d.scrollTop-=b.top-r.top+24}
 // Errors and confirmations for this section appear here, next to the controls, not at the top of the page.
 // Consent and token changes redraw only this section, so the page does not jump away from it.
 const cact=async(op,args,done,whole)=>{cmsg.hidden=true;try{let r=await hubAsk(op,args);hubRefresh();if(whole){await PAGES.Model();message(done(r));return}drawCloud(r);if(done){let ok=el(cl,'p',done(r),'muted');ok.setAttribute('role','status');reveal(ok)}}catch(e){cmsg.textContent=e.message;cmsg.hidden=false;reveal(cmsg)}}
 function drawCloud(v){cl.replaceChildren(intro);cmsg=el(cl,'p','','toolerror');cmsg.hidden=true;cmsg.setAttribute('role','alert')
 let cline=el(cl,'label','','consentline'),consent=el(cline,'input');consent.type='checkbox';consent.checked=v.consent;el(cline,'span','I understand that text I agree to is sent to an online provider when a cloud model is chosen.');consent.onchange=()=>cact('consent',{on:consent.checked})
 let tr=el(cl,'div','','row'),tok=el(tr,'input');tok.type='password';tok.placeholder=v.token?'Token saved in your Keychain':'hf_… access token';tok.autocomplete='off';tok.setAttribute('aria-label','Hugging Face access token')
 btn(tr,'key-round',v.token?'Replace token':'Save token',()=>{let t=tok.value.trim();if(!t){cmsg.textContent='Paste your Hugging Face access token into the field first.';cmsg.hidden=false;reveal(cmsg);tok.focus();return}cact('token',{token:t},r=>'Token saved in your Keychain'+(r?.user?' · Hugging Face account: '+r.user:'')+'.')})
 if(v.token)btn(tr,'trash-2','Remove token',()=>cact('token',{token:''},()=>'Token removed from your Keychain. Cloud answers are off.'))
 if(!v.consent&&v.token)el(cl,'small','Tick the box above to choose a cloud model.','muted')
 if(v.consent&&!v.token)el(cl,'small','Save a token to choose a cloud model.','muted')
 if(v.token&&v.consent){let cr=el(cl,'div','','row'),cq=el(cr,'input');cq.placeholder='Find a hosted model';let cres=el(cl,'div','','checks');const cfind=async()=>{cres.replaceChildren();try{let r=await hubAsk('cloudmodels',{text:cq.value});for(let m of r.rows){let row=el(cres,'div','','check');icon(row,'cloud');let t=el(row,'div');el(t,'b',m.repo);let use=btn(t,'check','Use in the cloud',async()=>{use.disabled=true;try{let v=await hubAsk('cloudproviders',{model:m.repo});use.remove();el(t,'small','Which company may run it? Your text goes there through Hugging Face.','muted');let first;for(let p of v.providers){let b=btn(t,'cloud',p,()=>cact('usecloud',{model:m.repo+':'+p},()=>'Cloud model chosen: '+m.repo+', run by '+p+'. Before each answer you see what would be sent, and decide.',true));first??=b}first?.focus()}catch(e){use.disabled=false;hubError(t,e)}})}icons()}catch(e){hubError(cres,e)}};cq.onchange=cfind;btn(cr,'search','Find',cfind)}
 icons()}
 drawCloud(v)
 icons();fitWatch(cur);back()
}
let hubOpen=false   // set when the owner opens the catalogue; until then nothing is asked
function browseHub(v,err,act){
 el(pane,'h3','Recommended for this Mac');let rec=el(pane,'div','','checks');el(rec,'p',`This Mac has ${v.memory} GB of memory and ${v.free} GB free disk space. Checking models…`,'muted')
 hubAsk('recommend').then(r=>{if(!pane.contains(rec))return;rec.replaceChildren();for(let m of r.recommended){let row=el(rec,'div','','check '+(m.status==='supported'?'ok':'warn'));icon(row,m.status==='supported'?'sparkles':'triangle-alert');let t=el(row,'div');el(t,'b',m.repo.split('/').pop());el(t,'span',` · ${m.tier}`+(m.size?` · download ${gb(m.size)}`:'')+(m.status==='unknown'?'':' · licence '+(m.license||'not stated')));el(t,'small',m.note+(m.status==='unknown'?' Could not be checked: '+m.reasons.join(' '):m.reasons?.length&&!tooBig(m)?' Not suitable for this Mac: '+m.reasons.join(' '):''));drawFit(t,m.repo);if(tooBig(m))drawBig(el(t,'small'),m);let b=el(t,'div','','row');if(m.status==='supported'&&!v.installed.some(i=>i.repo===m.repo))btn(b,'download','Download and set up',()=>startDownload(m.repo,m.commit,m.size,err));btn(b,'info','Details',()=>showModel(m.repo))}let best=el(rec,'p','','muted');best.id='fitbest';best.setAttribute('role','status');icons();fitAsk().catch(()=>{})}).catch(e=>{rec.replaceChildren();hubError(rec,e)})
 el(pane,'h3','Browse Hugging Face');let bar=el(pane,'div','','row searchrow'),input=el(bar,'input');input.placeholder='Search models, e.g. qwen, llama, gemma';input.setAttribute('aria-label','Search models')
 let kind=el(bar,'select');for(let [v1,l] of [['','All'],['text-generation','Text'],['image-text-to-text','Text and pictures']])el(kind,'option',l).value=v1
 let sort=el(bar,'select');for(let [v1,l] of [['downloads','Most downloaded'],['likes','Most liked'],['lastModified','Recently updated']])el(sort,'option',l).value=v1
 let form=el(bar,'select');for(let [v1,l] of [['mlx','MLX'],['gguf','GGUF'],['both','MLX and GGUF']])el(form,'option',l).value=v1;form.setAttribute('aria-label','Model format')
 input.maxLength=80;kind.setAttribute('aria-label','Model task');sort.setAttribute('aria-label','Sort models')
 const filters=el(pane,'details');el(filters,'summary','Filter loaded models')
 const grid=el(filters,'div','','catalogFilters')
 const makeFilter=(label,options)=>{
  const wrap=el(grid,'label',label),select=el(wrap,'select')
  select.setAttribute('aria-label',label)
  for(const [value,title] of options)el(select,'option',title).value=value
  select.onchange=()=>applyFilters()
  return select
 }
 const license=makeFilter('Model license',[['','All licenses']])
 const source=makeFilter('Publisher',[['','All publishers']])
 const format=makeFilter('Weight format',[['','All formats']])
 const access=makeFilter('Model access',[['','All access levels'],['public','Public'],['gated','Approval required'],['unknown','Unknown']])
 const size=makeFilter('Size',[['','All sizes'],...SIZES.map(([t],i)=>[''+i,t]),['unknown','Size not known']])
 const memory=makeFilter('Fits this Mac',[['','All'],['within','Should fit (estimate)'],['over','Too large'],['unknown','Not known']])
 const proof=makeFilter('Tested on this Mac',[['','All'],['passed','Passed its text test'],['failed','Failed its text test'],['blocked','Cannot run here'],['untested','Not tested, unknown']])
 const every=[license,source,format,access,size,memory,proof]
 el(filters,'p','These filters sort the models loaded below; load more pages to look further. Sizes are estimates from published parameter counts. “Should fit” leaves room for a short conversation. A test counts for exactly the revision that was tested. Open a model to check its files and compatibility.','muted')
 btn(filters,'rotate-ccw','Reset model filters',()=>{
  for(const f of every)f.value=''
  applyFilters()
 })
 const values=m=>[m.license||'Unknown',m.repo.split('/')[0],m.format||'Unknown',m.gated===false?'public':m.gated?'gated':'unknown',m.weightBytes!=null?''+SIZES.findIndex(([,most])=>m.weightBytes<=most*2**30):'unknown',m.fits,m.tested==='untested'&&m.blocked?'blocked':m.tested]
 const loaded=[]
 el(pane,'p','Downloads and likes show popularity, not quality or safety.','muted')
 const asked=el(pane,'small','','asked');asked.setAttribute('role','status');el(pane,'br')
 const count=el(pane,'small');count.setAttribute('role','status')
 function applyFilters(){
  const filters=every
  let shown=0
  for(const [row,fields] of loaded){
   row.hidden=filters.some((f,i)=>f.value&&f.value!==fields[i])
   if(!row.hidden)shown++
  }
  count.textContent=!loaded.length?'':shown?shown+' of '+loaded.length+' models shown':'No matches in loaded models. Reset filters or load more.'
 }
 const results=el(pane,'div','','checks'),controls=el(pane,'div','','row'),seen=new Set()
 results.setAttribute('aria-label','Model results');results.setAttribute('role','region')
 let seq=0,timer
 const find=async(page=0)=>{
  clearTimeout(timer)
  if(!results.isConnected||!modal.open)return
  const mine=++seq
  if(!page){
   results.replaceChildren();seen.clear();loaded.length=0;count.textContent=asked.textContent=''
   for(const f of [license,source,format])f.options.length=1
  }
  controls.replaceChildren()
  el(controls,'p','Searching…','muted').setAttribute('role','status')
  results.setAttribute('aria-busy','true')
  const retry=e=>{
   hubError(controls,e)
   btn(controls,'rotate-ccw','Retry search',()=>find(page))
  }
  try{
   const r=await hubAsk('search',{text:input.value,kind:kind.value,sort:sort.value,form:form.value,page})
   if(mine!==seq||!results.isConnected)return
   controls.replaceChildren()
   const before=seen.size
   for(const m of r.rows){
    if(seen.has(m.repo))continue
    seen.add(m.repo)
    let row=el(results,'button','','check result');row.onclick=()=>showModel(m.repo);icon(row,'box');let t=el(row,'div');el(t,'b',m.repo);el(t,'span',` · ${m.pipeline==='image-text-to-text'?'text and pictures':m.pipeline||'type unknown'} · ${m.license||'licence unknown'}${m.gated?' · access approval needed':''}`);el(t,'small',`${(m.downloads??0).toLocaleString()} downloads · ${m.likes??0} likes`)
    const fields=values(m)
    loaded.push([row,fields])
    ;[license,source,format].forEach((f,i)=>{
     if(!Array.from(f.options).some(o=>o.value===fields[i]))el(f,'option',fields[i]).value=fields[i]
    })
    el(t,'small',(m.format||'Format unknown')+' · '+(m.weightBytes!=null?'about '+gb(m.weightBytes)+' of weights':m.weightCeiling!=null?'compressed weights, at most '+gb(m.weightCeiling):m.format==='GGUF'?'several sizes, see its page':'Weight size not published')+({within:' · should fit (estimate)',over:' · too large for this Mac'}[m.fits]||' · not known whether it fits'))
    el(t,'small',m.tested!=='untested'?m.testedText:m.blocked?'Cannot run here: '+m.blocked:m.fits==='over'?'Not tested.':'Not tested. Whether it runs here is not known.').dataset.known=m.tested==='untested'&&m.blocked?'blocked':m.tested
   }
   applyFilters()
   if(!seen.size)el(controls,'p','No models found.','muted').setAttribute('role','status')
   asked.textContent=!seen.size?'':r.saved?'Saved copy from '+dated(r.at)+'. It may be out of date.':'From huggingface.co, '+dated(r.at)+'. A copy is kept on this Mac for use without a connection.'
   if(r.warning)retry(new Error(r.warning))
   if((!r.warning||r.saved)&&(r.more??r.rows.length===30)&&seen.size>before)btn(controls,'plus','Load more models',()=>find(page+1))
   if(page&&seen.size>before)(loaded.slice(before).find(([row])=>!row.hidden)?.[0]||controls.querySelector('button')||filters.querySelector('summary')).focus()
  }catch(e){
   if(mine!==seq||!results.isConnected)return
   controls.replaceChildren();retry(e)
  }finally{
   if(mine===seq){results.setAttribute('aria-busy','false');icons()}
  }
 }
 input.oninput=()=>{
  ++seq;clearTimeout(timer);controls.replaceChildren();results.replaceChildren();loaded.length=0;count.textContent=''
  timer=setTimeout(()=>find(),350)
 }
 kind.onchange=sort.onchange=form.onchange=()=>find()
 find()
}
async function startDownload(repo,commit,size,err,variant){try{await hubAsk('download',{repo,commit,variant});message('Downloading '+repo.split('/').pop()+(variant?' · '+variant:'')+' ('+gb(size)+').'+(hubState?.active?' You can keep chatting meanwhile.':' The chat works as soon as the model is ready and chosen.'));if(pane?.dataset.page==='Model')PAGES.Model()}catch(e){if(err){err.textContent=e.message;err.hidden=false}else message(e.message)}}
const diskText=t=>!t?'unknown':gb(t.required)+' with 6 GB of reserve'+(t.shortfall?'; '+gb(t.shortfall)+' too little is free':'')
// The GGUF models of one repository. A split one is one entry. What stands here is from the repository; the files themselves are checked once they are on this Mac.
function drawVariants(box,d){
 el(box,'h3','Variants (GGUF)');el(box,'p','The same model, compressed more or less: smaller files need less memory and answer less well.','muted');let list=el(box,'div','','checks');list.setAttribute('role','list');list.setAttribute('aria-label','Variants')
 for(let m of d.variants){let r=el(list,'div','','check variant '+(m.status==='supported'?'ok':m.status==='unknown'?'warn':'fail'));r.dataset.variant=m.id;r.dataset.status=m.status;r.setAttribute('role','listitem');icon(r,m.status==='supported'?'circle-check':m.status==='unknown'?'info':'circle-x');let t=el(r,'div')
  el(t,'b',m.label);el(t,'span',' · '+(m.size==null?'size unknown':'download '+gb(m.size))+(m.parts>1?' in '+m.parts+' parts':'')+(m.picture?' · with its picture part':''))
  el(t,'small',m.need==null?'Memory: not known':'Memory: about '+m.need.toFixed(1)+' GB, and more for the conversation (estimate)'+({within:' · should fit',tight:'. It may not fit: even a short conversation can be too much for this Mac',over:' · too large for this Mac'}[m.fits]||''))
  if(m.storage)el(t,'small','Free disk space needed: '+diskText(m.storage));if(m.pictureWhy)el(t,'small',m.pictureWhy)
  el(t,'small',m.status==='supported'?'Not tested. The files are checked and the model is tested once they are on this Mac.':(m.status==='unknown'?'Compatibility unverified. ':'Cannot run here: ')+m.reasons.join(' ')).dataset.why=m.status
  if(m.here)el(t,'small',m.here==='installed'?'On this Mac. '+(m.tested||''):m.here==='paused'?'Partly downloaded: resume or discard it in Preferences, Models.':'Downloading now.').dataset.here=m.here
  else if(m.status==='supported'&&!m.storage?.shortfall){let b=btn(el(t,'div','','row'),'download','Download '+gb(m.size),()=>{modal.close();startDownload(d.repo,d.commit,m.size,null,m.id)});b.setAttribute('aria-label','Download '+m.label+', '+gb(m.size)+', licence '+(d.license||'not stated'))}}
}
const SIZES=[['Up to 2 GB',2],['2 to 5 GB',5],['5 to 10 GB',10],['10 to 20 GB',20],['More than 20 GB',1/0]],dated=t=>new Date(t*1000).toLocaleString([],{dateStyle:'medium',timeStyle:'short'})
async function showModel(repo){modalStart(repo.split('/').pop());let box=el(modal,'div');el(box,'p','Reading the model’s details from Hugging Face…','muted');icons()
 try{let d=await hubAsk('details',{repo});if(!modal.open||!box.isConnected)return;box.replaceChildren()
  let row=(a,b)=>{let r=el(box,'div','','shortcut');el(r,'span',a);el(r,'small',b??'unknown')}
  row('Repository',d.repo);row('Published by',d.publisher+' (not checked by DENBOX AI)');if(d.made_from?.length)row('Made from, says the publisher',d.made_from.join(', '));row('Exact revision',d.commit);row('Licence',d.license||'not stated by the publisher')
  const mlx=d.files.some(f=>f.name.endsWith('.safetensors'))||!d.variants.length,here=d.here&&d.here!=='FAILED';if(mlx){row('Takes',d.kind==='vision'?'text and pictures':'text');row('Download size',d.size==null?'Unknown until the publisher lists file sizes':gb(d.size)+' in '+d.files.length+' files');if(!here)row('Free disk space needed',diskText(d.storage));row('Tested on this Mac',d.tested||'No: this revision is not on this Mac')}
  row('Context length',d.context?d.context.toLocaleString()+' tokens':'unknown');row('Access',d.gated?'publisher approval needed':'public')
  if(d.variants.length)drawVariants(box,d);if(mlx){drawFit(box,d.repo);fitOlder=()=>{};fitWatch(box)
  let st=el(box,'p','','check '+(here||d.status==='supported'?'ok':'fail'));icon(st,here||d.status==='supported'?'circle-check':'circle-x');el(st,'span',here?' This model is already on this Mac. You can use, test or delete it in Preferences, Models.':d.status==='supported'?' Initial checks passed. A test answer will run after download.':(d.status==='unknown'?' Compatibility unverified. ':' Incompatible. ')+(d.reasons.join(' ')||'unknown reason'));if(tooBig(d)&&!here)drawBig(st.lastChild,d)}
  let src=el(box,'p');let a=el(src,'a','View on Hugging Face');a.href=d.source;a.href='#';a.onclick=e=>{e.preventDefault();hubAsk('source',{repo:d.repo}).catch(x=>message(x.message))}
  if(d.card){let det=el(box,'details');el(det,'summary','Model card (written by the publisher; shown as text only)');el(det,'pre',d.card).className='card'}
  if(d.status==='supported'&&!here){let go=command('download','Download '+gb(d.size),()=>startDownload(d.repo,d.commit,d.size));go.className='primary'}
  command('x','Close',()=>{});icons()}catch(e){box.replaceChildren();hubError(box,e)}}
setTimeout(()=>hubRefresh().catch(()=>{}),300)
