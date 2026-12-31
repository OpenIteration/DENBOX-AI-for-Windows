// Which model answers, shown before anything is sent. routing.py makes the decision for every way to ask; this file shows it, lets the owner
// change it, and sends along which model was on screen, so that the app stops when another one would answer.
let route=null,routeOnce=''   // routeOnce: a model for the next message only; '-' means the usual one instead of the one this message had
const ROUTE_TASKS=[['chat','Chats'],['documents','Messages with documents'],['coding','Coding and agent tasks']]
// What answers the message in the box, or (with a row of the chat) what answers when that message is retried.
function routeNow(row){
 if(!route)return null
 if(!row&&agentFor)return route.coding
 if(!row&&routeOnce&&routeOnce!=='-'){let m=hubState?.installed?.find(m=>m.key===routeOnce);return{source:'once',about:'only for this message',why:'',key:routeOnce,name:m?modelName(m):routeOnce,model:m||null}}
 let was=row||editing&&rows.find(r=>r[0]===editing),pick=was&&routeOnce!=='-'&&route.picks[was[0]]
 return pick||(staged.length&&!row||was&&JSON.parse(was[9]||'[]').length?route.documents:route[route.plain])
}
function routeSend(v,row,fresh){   // fresh: a new message that goes on with the answer in this row
 let pick=fresh&&route?.picks[row[0]],r=fresh?pick||route?.[route.plain]:routeNow(row)
 return{...v,...(r?.key?{shown:r.key}:{}),...(pick?{model:pick.key}:!row&&routeOnce?{model:routeOnce==='-'?'':routeOnce}:{}),...(row?{}:computeTake())}
}
function routeTake(v){route=v;if(v.room===current)routeShow();if(!$('agentpane').hidden)agentBar()}
// The line below the message box and the chip in it: which model answers, or how far the first one is. Also called for each step of a download.
function modelLine(){
 if(!busy&&statusText.textContent!=='Stopping…'){
  let a=hubState?.active,wait=!a&&setupWords(),t=(caseOf(current)?'Case workspace · ':'')+modelLabel();if(statusText.textContent!==t)statusText.textContent=t
  statusText.title=a?modelName(a):'';statusText.parentElement.setAttribute('aria-live',wait?'off':'polite')   // the percent would be read out without end; the line above the message box says each step once
  let b=$('getOne');b.hidden=!!(a||wait||!hubState||routeNow()?.key);b.textContent=hubState?.installed?.length?'Choose one':'Get one'}
 let r=routeNow(),chip=$('modelChip');if(r&&chip)chip.querySelector('span').textContent=r.name?shortName(r.name):setupWords()?.[1]||(hubState?.installed?.length?'No model':'Get a model')
}
function routeWords(r){return r?.source&&r.source!=='app'?shortName(r.name)+(r.why?' · cannot answer now':'')+' · '+r.about:''}
function routeShow(){
 let chip=$('modelChip');if(!chip||!route)return;let r=routeNow();chip.hidden=!r
 modelLine();chip.setAttribute('aria-pressed',r.source==='once');chip.classList.toggle('failed',!!r.why)
 chip.title=r.name?r.name+(r.why?' was chosen but cannot answer now':' answers')+(r.about?', '+r.about:'')+'. Click to choose another model.':'There is no AI model yet. Click to go to the button that gets one.';chip.setAttribute('aria-label',chip.title)
 for(let b of thread.querySelectorAll('[data-retry]')){   // retrying says which model it asks, in words if it is not the one that wrote the answer
  let row=rows.find(r=>r[0]===+b.dataset.retry),a=row&&routeNow(row);if(!a)continue
  let by=row[8]?JSON.parse(row[8]).model:'',small=b.querySelector('small')||el(b,'small');small.textContent=a.name&&(a.why||a.source==='once'||by&&by!==a.name)?'with '+a.name:'';small.hidden=!small.textContent;b.setAttribute('aria-description',a.name?'Asks '+a.name:'')
 }
 memLook();computeChip()
}
async function routeMenu(e){
 let at={preventDefault(){},stopPropagation(){},currentTarget:e.currentTarget};e.stopPropagation()
 if(busy)return message('Finish or stop the current task first')
 try{await hubRefresh()}catch(x){return message(x.message)}
 if(!hubState.active&&!hubState.installed.some(m=>m.state==='READY'))return easyShow()
 let r=routeNow(),pick=k=>()=>{routeOnce=k;routeShow();$('q').focus()}
 menu(at,[...(agentFor?[]:hubState.installed.filter(m=>m.state==='READY').map(m=>[r?.source==='once'&&r.key===m.key?'check':'cpu','Only this message: '+modelName(m),pick(m.key),false,r?.source==='once'&&r.key===m.key])),
  !agentFor&&r?.source==='once'&&['rotate-ccw','Use the usual model',pick(editing&&route.picks[editing]?'-':'')],'-',['folder-cog','Models for projects and tasks…',()=>routePage()],['flask-conical','Model Lab…',()=>labOpen()]])
}
function routePage(){settings('Model');setTimeout(()=>$('routes')?.scrollIntoView({block:'start'}),400)}
// Preferences, Models: a table of choices. A place without a choice of its own uses the one for all projects, and that the model chosen above.
function drawRoutes(pane){
 let h=el(pane,'h3','Models for projects and tasks');h.id='routes';el(pane,'p','Choose a model on this Mac for a kind of task, everywhere or in one project. It is used when you send, regenerate, branch or schedule there, and its name is shown at the message box before anything is sent. If it cannot answer, DENBOX AI says so and asks you; it never uses another model instead. Cloud models and other programs cannot be chosen here.','muted')
 let box=el(pane,'div'),err=el(pane,'p','','toolerror');err.hidden=true;err.setAttribute('role','alert');let shown=new Set()
 const load=()=>hubAsk('routes').then(v=>{if(box.isConnected)draw(v)}).catch(e=>{err.textContent=e.message;err.hidden=false})
 const draw=v=>{box.replaceChildren()
  let mine=all.find(r=>r[0]===current)?.[2]||'',rest=[]
  for(let s of v.scopes){
   if(s.id&&!Object.keys(s.set).length&&s.id!==mine&&!shown.has(s.id)){rest.push(s);continue}
   let c=el(box,'section','','linkcard routes');el(c,'b',s.name||'Everywhere')
   for(let [t,label] of ROUTE_TASKS){
    if(s.id.startsWith('folder:')&&t!=='coding')continue
    let row=el(c,'label','','row');el(row,'span',label,'grow');let pick=el(row,'select'),now=s.set[t];pick.setAttribute('aria-label',label+' in '+(s.name||'all projects'))
    el(pick,'option',s.id?'Same as everywhere':'The model chosen above').value=''
    for(let m of v.models)if(m.tasks.includes(t))el(pick,'option',m.name).value=m.key
    if(now?.bad)el(pick,'option',now.name+' (cannot answer now)').value=now.key
    pick.value=now?.key||'';pick.onchange=async()=>{err.hidden=true;try{hubState=await hubAsk('route',{scope:s.id,task:t,model:pick.value});routeTake(hubState.route);announceText('Saved')}catch(e){err.textContent=e.message;err.hidden=false}load()}
    if(now?.bad)el(c,'small','“'+now.name+'” is not ready on this Mac or cannot do this. Nothing is answered here until you choose again.','toolerror')
   }
  }
  if(rest.length){let more=el(box,'select');more.setAttribute('aria-label','Choose models for a project');el(more,'option','Choose models for a project…').value='';for(let s of rest)el(more,'option',s.name).value=s.id;more.onchange=()=>{if(more.value){shown.add(more.value);draw(v)}}}
 }
 load()
}
// The chosen model cannot answer: said in words, with the choices. Nothing was asked, and closing this asks nothing.
function routeQuestion(v){
 let a=v.routeAsk;notice.hidden=true;modalStart('Choose a model for this message');el(modal,'p',a.why)
 const again=extra=>{
  if(v.keep!==undefined&&q.value===v.keep){clearTimeout(draftTimer);draftSave=null;setEditing(0);q.value='';q.style.height='auto';staged=[];routeOnce='';submitting=true;clearTimeout(submitTimer);submitTimer=setTimeout(()=>{if(submitting){submitting=false;composer()}},15000);drawAttach()}
  post('ask',{...a.ask,shown:a.key,...extra})}
 const last=()=>{if(a.fit)command('play','Try '+a.name+' anyway',()=>again({anyway:true}));command('folder-cog','Change the choice in Preferences…',routePage);command('x','Cancel',()=>{}).focus();icons()}
 let list=el(modal,'div');hubRefresh().then(h=>{if(!list.isConnected)return;for(let m of h.installed)if(m.state==='READY'&&m.key!==a.key)list.append(command('cpu','Only this message: '+modelName(m),()=>again({model:m.key,shown:m.key})));icons()},()=>{});last()
}
