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
 const go=async(op,args,then)=>{say.hidden=true;try{return then(await hubAsk(op,{kind:s.kind,...args}))}catch(e){fail(e)}}
 if(!s.address){
  const row=el(box,'div','','row'),where=el(row,'input');where.value='127.0.0.1:'+s.port;where.maxLength=300;where.autocomplete='off';where.spellcheck=false;where.setAttribute('aria-label','Address of '+s.name)
  let key;if(s.key){key=el(el(box,'div','','row'),'input');key.type='password';key.maxLength=400;key.autocomplete='off';key.placeholder='Key (API token), only if '+s.name+' asks for one';key.setAttribute('aria-label','Key of '+s.name)}
  const connect=confirm=>go('serverconnect',{address:where.value,confirm,token:key?.value||''},r=>{
   if(r.confirm){
    ask.replaceChildren();el(ask,'p',r.confirm,'toolerror').setAttribute('role','alert');const b=el(ask,'div','','row')
    btn(b,'plug','Connect anyway',()=>connect(true));btn(b,'x','Do not connect',()=>{ask.replaceChildren();where.focus()}).focus();icons();return
   }
   return hubRefresh().then(()=>PAGES.Model()).then(()=>message('Connected to '+s.name+'.'))
  })
  btn(row,'plug','Connect',()=>connect(false));const ask=el(box,'div');where.oninput=()=>ask.replaceChildren();icons();return
 }
 const line=el(box,'p',(s.local?'Connected to ':'Connected to another computer: ')+s.address.split('://')[1]);line.setAttribute('role','status')
 const list=el(box,'div','','checks')
 const load=()=>go('servermodels',{},r=>{
  if(!list.isConnected)return
  line.textContent=(s.local?'Connected to ':'Connected to another computer: ')+s.address.split('://')[1]+' · version '+(r.version||'unknown')+(s.token?' · key saved in your Keychain':'')
  list.replaceChildren();if(!r.models.length)el(list,'p','It has no models yet. Add one in '+s.name+'.','muted')
  for(let m of r.models){
   const row=el(list,'div','','check'+(m.why?' warn':''));icon(row,m.why?'circle-x':'box');const t=el(row,'div'),used=v.active?.runtime===s.kind&&v.active.model===m.model
   el(t,'b',m.model);el(t,'span',(m.label?' · '+m.label:'')+(m.size?' · '+gb(m.size):''));if(m.why)el(t,'small',m.why)
   if(used)el(t,'span','In use','pill granted');else if(!m.why)btn(el(t,'div','','row'),'check','Use this model',()=>go('useserver',{model:m.model},()=>hubRefresh().then(()=>PAGES.Model()).then(()=>message(s.name+' answers from now on, with '+m.model+'.'))))
  }
  icons()
 })
 const row=el(box,'div','','row');btn(row,'refresh-cw','Refresh list',load)
 btn(row,'x','Disconnect',()=>go('serverforget',{},r=>hubRefresh().then(()=>PAGES.Model()).then(()=>message(r.notice||'Disconnected from '+s.name+'. Nothing was changed there.'))))
 icons();load()
}
