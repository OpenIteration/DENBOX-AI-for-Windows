// Preferences → Models: another AI program the owner already runs (servers.py). Nothing is contacted before Connect is pressed.
const serverAt=a=>(hubState?.servers?.find(s=>s.kind===a.runtime)?.name||a.runtime)+' at '+a.address.split('://')[1]
const serverHere=a=>hubState?.servers?.find(s=>s.kind===a.runtime)?.local===true
function drawServers(pane,v){
 if(!v.servers?.length)return
 el(pane,'h3','Another AI program (optional)')
 for(let s of v.servers){let box=el(pane,'section','','linkcard servercard');box.dataset.server=s.kind;drawServer(box,s,v)}
}
function drawServer(box,s,v){
 box.replaceChildren();el(box,'b',s.name)
 el(box,'p',`If you already use ${s.name}, it can answer here. ${s.name} then sees your message, the recent conversation and text read from your attachments. It loads the model in its own memory, which DENBOX AI cannot count or free, and what it keeps or passes on is up to its own settings. ${s.about}`,'muted')
 el(box,'p','DENBOX AI contacts only the address you enter here and never switches to another engine by itself. It has not been tested with the real '+s.name+' yet. Not used for legal cases, Knowledge, live voice or coding tasks, nor in a chat that holds any of them. If the address is not on this Mac, you see the exact text and decide before each answer.','muted')
 const say=el(box,'p','','toolerror');say.hidden=true;say.setAttribute('role','alert')
 const fail=e=>{say.textContent=e.message;say.hidden=false}
 const go=async(op,args,then,failed=fail)=>{say.hidden=true;try{return then(await hubAsk(op,{kind:s.kind,...args}))}catch(e){failed(e)}}
 const keyField=(at,words)=>{const k=el(el(at,'div','','row'),'input');k.type='password';k.maxLength=400;k.autocomplete='off';k.placeholder=words;k.setAttribute('aria-label','Key of '+s.name);return k}
 if(!s.address){
  const row=el(box,'div','','row'),where=el(row,'input');where.value='127.0.0.1:'+s.port;where.maxLength=300;where.autocomplete='off';where.spellcheck=false;where.setAttribute('aria-label','Address of '+s.name)
  const key=s.key?keyField(box,'Key (API token), only if '+s.name+' asks for one'):null
  const connect=confirm=>go('serverconnect',{address:where.value,confirm,token:key?.value||''},r=>{
   if(r.confirm){
    ask.replaceChildren();el(ask,'p',r.confirm,'toolerror').setAttribute('role','alert');const b=el(ask,'div','','row')
    btn(b,'plug','Connect anyway',()=>connect(true));btn(b,'x','Do not connect',()=>{ask.replaceChildren();where.focus()}).focus();icons();return
   }
   return hubRefresh().then(()=>PAGES.Model()).then(()=>message('Connected to '+s.name+'.'))
  })
  btn(row,'plug','Connect',()=>connect(false));const ask=el(box,'div');where.oninput=()=>ask.replaceChildren();icons();return
 }
 // Connected is said only after the program has answered.
 const at=s.address.split('://')[1],line=el(box,'p','Set up for '+at+(s.local?'':', another computer')+'. Asking it for its models…');line.setAttribute('role','status')
 const again=el(box,'div'),list=el(box,'div','','checks')
 // The program wants a key, or another one: it is saved for this same address, and the chosen model stays.
 const askKey=()=>{
  again.replaceChildren();const key=keyField(again,'Key (API token) of '+s.name)
  const save=()=>key.value.trim()?go('serverconnect',{address:s.address,confirm:!s.local,token:key.value},()=>hubRefresh().then(()=>PAGES.Model()).then(()=>message('The key of '+s.name+' is saved.'))):key.focus()
  btn(key.parentNode,'key-round','Save key',save);key.onkeydown=e=>{if(e.key==='Enter')save()};icons()
 }
 const load=()=>go('servermodels',{},r=>{
  if(!list.isConnected)return
  again.replaceChildren()
  line.textContent=(s.local?'Connected to ':'Connected to another computer: ')+at+' · version '+(r.version||'unknown')+(s.token?' · key saved in your Keychain':'')
  list.replaceChildren();if(!r.models.length)el(list,'p','It has no models yet. Add one in '+s.name+'.','muted')
  for(let m of r.models){
   const row=el(list,'div','','check'+(m.why?' warn':''));icon(row,m.why?'circle-x':'box');const t=el(row,'div'),used=v.active?.runtime===s.kind&&v.active.model===m.model
   el(t,'b',m.model);el(t,'span',(m.label?' · '+m.label:'')+(m.size?' · '+gb(m.size):''));if(m.why)el(t,'small',m.why)
   if(used)el(t,'span','In use','pill granted');else if(!m.why)btn(el(t,'div','','row'),'check','Use this model',()=>go('useserver',{model:m.model},()=>hubRefresh().then(()=>PAGES.Model()).then(()=>message(s.name+' answers from now on, with '+m.model+'.'))))
  }
  icons()
 },e=>{fail(e);list.replaceChildren();line.textContent='Set up for '+at+(s.local?'':', another computer')+', but its models could not be read now.';if(s.key&&/\bkey\b/.test(e.message)&&!again.firstChild)askKey()})
 const row=el(box,'div','','row');btn(row,'refresh-cw','Refresh list',load)
 btn(row,'x','Disconnect',()=>go('serverforget',{},r=>hubRefresh().then(()=>PAGES.Model()).then(()=>message(r.notice||'Disconnected from '+s.name+'. Nothing was changed there.'))))
 icons();load()
}
