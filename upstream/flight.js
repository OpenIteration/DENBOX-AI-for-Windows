// Flight mode: the button below the message box, its place in Preferences, Privacy, and the line that says what is true now (flight.py).
let flight=null,flightTurn=0   // {on,others,damaged,left}: as the app last said. turning: pressed, and not everything is closed yet
const FLIGHT_NOT='It is a switch for DENBOX, not for this Mac: other apps, macOS and iCloud go online as before. To switch off the network of the whole Mac, use Control Center.'
const NET_GONE='No internet at the moment. Everything on this Mac still works.'
const flightWords=()=>{let f=flight;return!f?'':f.damaged?'The file of flight mode cannot be read, so DENBOX stays off the internet until you choose again.':f.turning?'Turning on… Nothing new goes online, and what is connected is being closed.':!f.on?(navigator.onLine?'':NET_GONE+' ')+'Flight mode is off. DENBOX goes online only for what you ask it to.'+(f.stopped?.length?' Switched off: '+f.stopped.map(g=>f.groups.find(x=>x[0]===g)[1]).join(', ')+'.'+(f.left.length?' Still connected: '+f.left.join(', ')+'.':''):''):f.left.length?'Not complete yet. Nothing new goes online, but still connected: '+f.left.join(', ')+'.':'Flight mode is on. DENBOX makes no internet connections.'+(f.others?' Other programs on this Mac that you connected may still go online by themselves.':'')}
function flightShow(){
 let b=$('flightButton'),f=flight;if(!b)return;b.hidden=!f;if(!f)return
 let whole=f.on&&!f.turning&&!f.left.length,say=f.turning?'Turning on…':whole?'Flight mode':f.on?'Flight mode: not complete':''
 b.querySelector('span').textContent=say;b.classList.toggle('on',f.on);b.setAttribute('aria-pressed',f.on);b.setAttribute('aria-label','Flight mode'+(f.on&&!whole?', '+(f.turning?'turning on':'not complete yet'):''));b.title=flightWords()+(f.on?' Click to turn it off.':' Click to turn flight mode on: then nothing in DENBOX goes online.')
 flightPage?.()
}
let flightPage=null   // draws the part in Preferences while it is open
function flightTake(v){let was=flight;if(v.turning&&!was?.on||!v.turning)flight=v;flightShow();if(typeof hubRefresh==='function'&&was&&was.on!==v.on)hubRefresh()}
// what: {on} or {others} or {terminals:1}
async function flightSet(what){
 let mine=++flightTurn;if(what.on)flight={...flight,on:true,damaged:false,left:[],turning:true};flightShow()
 try{let v=await healthAsk('flight',what);if(mine!==flightTurn)return;flight=v;flightShow();if(what.on!==undefined)message(flightWords()+(v.on||what.on?'':' Nothing goes on by itself: press Resume for a paused download.'))}
 catch(e){if(mine!==flightTurn)return;message(e.message);let v=await healthAsk('flight').catch(()=>null);if(v&&mine===flightTurn){flight=v;flightShow()}}
}
const flightPress=()=>flight&&flightSet({on:!flight.on})
function flightPrivacy(){
 const box=el(pane,'div','','flightbox'),line=el(box,'div','','shortcut'),name=el(line,'label','Flight mode'),on=el(line,'input'),say=el(box,'p'),acts=el(box,'div','','healthacts')
 const close=btn(acts,'square-terminal','Close the open terminals',()=>flightSet({terminals:1})),more=el(box,'label','','checkline'),others=el(more,'input')
 on.type=others.type='checkbox';on.id='flightOn';on.setAttribute('role','switch');name.htmlFor='flightOn';on.setAttribute('aria-describedby','flightSay');say.id='flightSay';say.setAttribute('role','status')
 el(more,'span','During flight mode, still allow other programs on this Mac, such as Ollama, LM Studio, Claude Code or a service at 127.0.0.1. DENBOX cannot see what they send on.')
 const some=el(box,'details','','flightgroups'),sum=el(some,'summary','Switch off single ways online'),told=el(some,'p','','muted'),boxes=new Map
 el(box,'p',FLIGHT_NOT+' Chats, models, files, Knowledge, voice and the local API on this Mac work as always.','muted');on.onchange=()=>flightSet({on:on.checked});others.onchange=()=>flightSet({others:others.checked})
 const draw=flightPage=()=>{if(!box.isConnected){if(flightPage===draw)flightPage=null;return}let f=flight;box.hidden=!f;if(!f)return;on.checked=f.on;others.checked=f.others;let t=flightWords();if(say.textContent!==t)say.textContent=t;acts.hidden=!f.left.includes('an open terminal')
  for(let [g,label] of f.groups||[])if(!boxes.has(g)){let l=el(some,'label','','checkline'),i=el(l,'input');i.type='checkbox';el(l,'span',label);boxes.set(g,i);i.onchange=()=>flightSet({group:g,may:i.checked})}
  for(let [g,i] of boxes)i.checked=!f.stopped.includes(g);let n=f.stopped.length;sum.textContent='Switch off single ways online'+(n?' ('+n+' off)':'')
  told.textContent=(f.on?'Flight mode is on, so none of these goes online now. What you choose here counts when it is off again.':'What has a tick may go online when you ask for it.')+(f.others||f.on?'':' “Connections” means those to the internet, not a service on this Mac.')}
 draw();healthAsk('flight').then(v=>{if(!flight?.turning)flight=v;flightShow()}).catch(()=>{})
}
// “Ready without internet?” (ready.py): looked at only when the owner asks. What the buttons do:
const READY_DO={models:()=>settings('Model'),catalogue:()=>{hubOpen=true;settings('Model')},knowledge:()=>settings('Knowledge'),backup:()=>post('backupMake'),diagnostics:()=>settings('Diagnostics')}
const READY_SAYS={yes:['check','Yes'],no:['x','No'],unknown:['circle-help','Not known']}
let readyRows=null
function flightReady(){
 const box=el(pane,'section','','linkcard readybox');el(box,'h3','Ready without internet?');el(box,'p','DENBOX looks at what is needed when there is no connection, and tries it where it can. Nothing is sent or changed.','muted')
 const list=el(box,'ul','','readylist'),said=el(box,'p');said.setAttribute('role','status');const go=btn(el(box,'div','','healthacts'),'list-checks','Check now',async()=>{
  go.disabled=true;said.textContent='Checking…'
  try{readyRows=(await healthAsk('ready')).rows;if(!box.isConnected)return;draw();let good=readyRows.filter(r=>r.state==='yes').length;said.textContent=good<readyRows.length?good+' of '+readyRows.length+' are ready.':'Everything here is ready.'}catch(e){said.textContent=e.message}
  go.disabled=false})
 const draw=()=>{list.replaceChildren();list.hidden=!readyRows;for(let r of readyRows||[]){let li=el(list,'li','',r.state),mark=el(li,'b','','readymark');icon(mark,READY_SAYS[r.state][0]);el(mark,'span',READY_SAYS[r.state][1]);let t=el(li,'div');el(t,'b',r.name);el(t,'p',r.text)
  if(r.fix)btn(t,'arrow-right',r.fix.label+(r.fix.online?' (needs the internet)':''),()=>r.fix.do.startsWith('help:')?helpOpen(r.fix.do.slice(5)):READY_DO[r.fix.do]())}icons()}
 draw()
}
// The connection of this Mac, as macOS tells the page. It is said once for a loss, never while flight mode is on, and it never turns flight mode on.
let netLost=0,netSaid=0
addEventListener('offline',()=>{clearTimeout(netLost);netLost=setTimeout(()=>{if(navigator.onLine||flight?.on)return;flightShow();if(Date.now()-netSaid<6e5)return;netSaid=Date.now();message(NET_GONE)},5000)})
addEventListener('online',()=>{clearTimeout(netLost);flightShow()})
{const old=PAGES.Privacy;PAGES.Privacy=()=>{flightPrivacy();flightReady();old()}}
{const old=extraCommands;extraCommands=()=>{if(flight)command('plane',flight.on?'Turn flight mode off':'Turn flight mode on',()=>flightPress());old()}}
setTimeout(()=>healthAsk('flight').then(flightTake).catch(()=>{}))
