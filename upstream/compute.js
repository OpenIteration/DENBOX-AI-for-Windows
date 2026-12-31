// Compute, beside Send: what the owner sets for one answer, for this chat, or for a model (compute.py). What can be set, every bound and every reason comes from there.
// Nothing changes before Apply. A setting for one answer waits here with its chat and goes along once, with the message it was made for.
const computeOnce=new Map(),COMPUTE_SCOPES=[['answer','This answer','For the next message in this chat only.'],['chat','This chat','For every answer in this chat, until you change it.'],['model','Model default','For this model in every chat that has no settings of its own.']]
const COMPUTE_ENGINES={bundled:'MLX, built in',llama:'llama.cpp, built in',omlx:'your own oMLX',ollama:'Ollama',lmstudio:'LM Studio',cloud:'a cloud provider'}
const computeNumber=(o,n)=>n.toLocaleString('en-US')+' '+(n===1?o.unit.replace(/s$/,''):o.unit)
const computeSet=v=>v&&Object.keys(v).length?v:null
function computeTake(){let v=computeSet(computeOnce.get(current));if(!v)return{};computeOnce.delete(current);computeChip();return{compute:v}}
function computeBack(v,room=current){if(computeSet(v)){computeOnce.set(room,v);computeChip()}}
function computeChip(){
 let b=$('computeButton');if(!b)return;let r=routeNow(),n=Object.keys(computeOnce.get(current)||{}).length
 b.hidden=!r?.key||!!caseOf(current)||!!agentFor;if(b.hidden)return
 let mark=n?'set':'';if(b.dataset.set!==mark)b.dataset.set=mark
 let text='Compute'+(n?': '+n+(n===1?' setting':' settings')+' for the next answer':': what the next answer may use');if(b.title!==text){b.title=text;b.setAttribute('aria-label',text)}
}
async function computeOpen(){
 let room=current,key=routeNow()?.key||'',pictures=memSees(),ask=0,v=null,scope='answer',draft={answer:{...computeOnce.get(room)}}
 modalStart('Compute');modal.classList.add('wide');const body=el(modal,'div','','computebody');el(body,'p','Reading what this model takes…','muted')
 const open=()=>body.isConnected&&modal.open
 async function load(more={}){
  let mine=++ask;try{let got=await healthAsk('compute',{key,room,pictures,...more});if(mine!==ask||!open())return false;v=got;return true}
  catch(e){if(mine===ask&&open()){let p=body.querySelector('[role=alert]')||el(body,'p','','toolerror');p.setAttribute('role','alert');p.textContent=e.message}return false}
 }
 if(!await load())return
 draft.chat={...v.chat};draft.model={...v.usual}
 const saved=()=>({answer:computeOnce.get(room)||{},chat:v.chat,model:v.usual}),offer=f=>v.offers.find(o=>o.id===f)
 const fits=(o,n)=>!o.why&&(o.values?o.values.includes(n):n>=o.least&&n<=o.most)
 // What counts for a field, looked for from `from` on: [value, where it is from]. The same order as in compute.py.
 function counts(f,from=0){let o=offer(f);for(let [s,name] of COMPUTE_SCOPES.slice(from)){let n=draft[s][f];if(n!==undefined&&fits(o,n))return[n,name]}
  if(f==='context'&&+v.app)return[(v.steps.find(s=>s.tokens>=+v.app)||{}).tokens||0,'Memory for answers'];return[0,'']}
 const said=(o,[n,from])=>from?(o.id==='context'&&!n?'No limit':computeNumber(o,n))+' · '+from:'Auto'
 const pending=()=>COMPUTE_SCOPES.flatMap(([s,name])=>v.offers.flatMap(o=>{let a=saved()[s][o.id],b=draft[s][o.id];return a===b?[]:[name+': '+o.name.toLowerCase()+' '+(b===undefined?'as inherited':computeNumber(o,b))]}))
 function draw(focus){
  body.replaceChildren();let n=COMPUTE_SCOPES.findIndex(s=>s[0]===scope),top=el(body,'div','','computehead');icon(top,'cpu');let head=el(top,'div');el(head,'b',v.model||'The model');el(head,'small',(COMPUTE_ENGINES[v.engine]||v.engine)+(v.adapter?' · with your version “'+v.adapter.name+'”':'')+' · changes count from the next run','muted')
  let tabs=el(body,'div','','computetabs');tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','Where the settings count')
  COMPUTE_SCOPES.forEach(([s,name],i)=>{let b=btn(tabs,null,name,()=>{scope=s;draw('tab')});b.setAttribute('role','tab');b.setAttribute('aria-selected',s===scope);b.tabIndex=s===scope?0:-1;if(computeSet(draft[s]))b.append(Object.assign(document.createElement('i'),{className:'computedot',title:'has settings'}))
   b.onkeydown=e=>{let d={ArrowRight:1,ArrowLeft:-1}[e.key];if(!d)return;e.preventDefault();scope=COMPUTE_SCOPES[(i+d+3)%3][0];draw('tab')}})
  let panel=el(body,'div','','computerows');panel.setAttribute('role','tabpanel');panel.setAttribute('aria-label',COMPUTE_SCOPES[n][1]);el(panel,'p',COMPUTE_SCOPES[n][2]+(scope==='model'?' Another edition of the model starts without them.':''),'muted')
  for(let o of v.offers)if(!o.why){
   let row=el(panel,'label','','computerow'),text=el(row,'span');el(text,'b',o.name);el(text,'small',o.evidence+(o.when.startsWith('the engine')?' The engine starts anew for it.':''),'muted')
   let pick=el(row,'select');pick.dataset.field=o.id;el(pick,'option',(n<2?'As inherited: ':'As in the app: ')+said(o,counts(o.id,n+1))).value=''
   let list=o.values||Array.from({length:o.most-o.least+1},(_,i)=>o.least+i),now=draft[scope][o.id]
   for(let x of list){let s=o.id==='context'&&v.known&&v.steps.find(s=>s.tokens===x);el(pick,'option',computeNumber(o,x)+(s?' · up to '+memNeeds(s.gb)+(s.state==='fits'?'':', '+MEM_SAY[s.state]):'')).value=x}
   if(now!==undefined&&!list.includes(now)){el(pick,'option',computeNumber(o,now)+' · not possible with this model now').value=now;row.classList.add('failed')}
   pick.value=now===undefined?'':String(now);pick.onchange=()=>{if(pick.value==='')delete draft[scope][o.id];else draft[scope][o.id]=+pick.value;draw(o.id)}
  }
  let lost=COMPUTE_SCOPES.flatMap(([s,name])=>v.offers.filter(o=>o.why&&draft[s][o.id]!==undefined).map(o=>[s,name,o]))
  for(let [s,name,o] of lost){let p=el(panel,'p','','toolerror');el(p,'span',name+' has '+o.name.toLowerCase()+' '+computeNumber(o,draft[s][o.id])+', which counts for nothing now. '+o.why+' ');btn(p,null,'Remove it',()=>{delete draft[s][o.id];draw()})}
  let off=v.offers.filter(o=>o.why);if(off.length){let d=el(panel,'details');el(d,'summary',off.length+(off.length===1?' setting is':' settings are')+' not possible here');for(let o of off)el(d,'p',o.name+': '+o.why,'muted')}
  let facts=el(body,'div','','computefacts'),fact=(a,b)=>{let p=el(facts,'p');el(p,'b',a+' ');p.append(b)}
  let c=counts('context'),step=v.steps.find(s=>s.tokens===c[0])||v.steps.at(-1);if(v.own&&v.known&&step)fact('Memory','up to '+memNeeds(step.gb)+', '+MEM_SAY[step.state]+'. Worked out, not measured.')
  fact('Performance',(v.mode||'')+', for the whole app.'+(v.why?' '+v.why:''));fact('Not possible','a percentage of the processor or the graphics chip. No engine in DENBOX can keep one, so none is offered. Fewer threads or layers do not promise less load or fewer watts.')
  computeSeen(facts)
  let foot=el(body,'div','','computefoot'),line=el(foot,'p',pending().length?'Not applied yet: '+pending().join(' · '):'Nothing is changed.','computepending');line.setAttribute('role','status')
  let end=el(foot,'div','','row');let reset=btn(end,'rotate-ccw','Reset to inherited values',()=>{draft[scope]={};draw('reset')});reset.dataset.field='reset';reset.disabled=!computeSet(draft[scope])
  if(v.own)btn(end,'memory-stick','Memory details',()=>{modal.close();memOpen()});el(end,'div','','grow');btn(end,null,'Cancel',()=>modal.close());let go_=btn(end,'check','Apply',apply);go_.className='primary';go_.disabled=!pending().length;icons()
  let at=focus==='tab'?tabs.querySelector('[aria-selected=true]'):focus&&body.querySelector('[data-field="'+focus+'"]:not(:disabled)');(at||(focus?go_.disabled?tabs.querySelector('[aria-selected=true]'):go_:body.querySelector('select')||tabs.querySelector('[aria-selected=true]'))).focus()
 }
 async function apply(){
  let was=saved(),same=(a,b)=>JSON.stringify(Object.entries(a).sort())===JSON.stringify(Object.entries(b).sort())
  for(let s of ['chat','model'])if(!same(was[s],draft[s])&&!await load({do:'set',scope:s,values:draft[s]}))return
  if(computeSet(draft.answer))computeOnce.set(room,{...draft.answer});else computeOnce.delete(room)
  computeChip();modal.close();announceText('Compute settings applied. They count from the next answer.')
 }
 draw()
}
// What the last answer in this chat really used. Asked for, taken and measured stand apart, and what nobody measured is called not known.
function computeSeen(box){
 let row=rows.findLast(r=>r[8]&&r[2]!==null),s=row&&JSON.parse(row[8]);if(!s?.compute)return
 let p=el(box,'p');el(p,'b','Last answer ');p.append(computeSaid(s).join(' · '))
}
const COMPUTE_NAMES={context:['conversation','tokens'],answer:['answer','tokens'],threads:['threads for writing',''],prompt_threads:['threads for reading',''],gpu_layers:['layers on the graphics chip','']}
function computeSaid(s){let c=s.compute;return[...Object.entries(c.asked).map(([f,a])=>{let n=COMPUTE_NAMES[f],t=c.took[f];return n[0]+': asked for '+a.value.toLocaleString('en-US')+', '+(t===undefined?'what the engine took is not known':'the engine took '+t.toLocaleString('en-US')+(f==='gpu_layers'&&c.of?' of '+c.of:''))}),...c.left.map(l=>COMPUTE_NAMES[l.field][0]+' of '+(l.scope==='chat'?'this chat':'the model default')+' not used: '+l.why),s.memory?'measured: '+s.memory+' GB of memory, '+s.speed+' tokens per second':'memory: not measured']}
