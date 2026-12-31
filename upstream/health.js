// Diagnostics & System Health, and Setup & permissions. Every button asks the app to do the real thing.
const healthAsk=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('health',{op,id,...args})})
const HEALTH_ICON={OK:'circle-check',WARN:'triangle-alert',FAIL:'circle-x'}
// A repair: first what will change, where, what stays and whether it can be undone. Cancel is chosen, and until the yes nothing is changed.
// Afterwards the app makes the same check again, and the page says how it ended.
const REPAIR_END={solved:['circle-check','ok','Solved'],'still there':['triangle-alert','warn','Still there'],'not known':['circle-help','warn','Not known']};let repairEnd=null
async function repairBox(what,page='Diagnostics',why=''){try{repairAsk(what,(await healthAsk('plan',{what})).plan,page,why)}catch(e){repairSay({error:e.message},page)}}
function repairAsk(what,p,page,why=''){
 modalStart(p.title);if(why)el(modal,'p',why)
 for(let t of [...p.blocked,...(p.nothing?[p.nothing]:[])])el(modal,'p',t,'muted');if(p.nothing){command('check','OK',()=>{}).focus();icons();return}
 let box=el(modal,'dl','','plan');for(let [name,text] of [['What changes',p.changes],['Where',[p.where]],['What stays',[p.stays]],['Can it be undone?',[p.undo]]]){el(box,'dt',name);for(let t of text)el(box,'dd',t)}
 command(REPAIR_ICON[what]||'wrench',p.label,async()=>{modalStart(p.title);let wait=el(modal,'p','Working…','muted');wait.setAttribute('role','status');let v
  try{v=await healthAsk('do',{what,token:p.token})}catch(e){v={error:e.message}}
  if(v.plan)repairAsk(what,v.plan,page,'Something has changed since this was shown, so nothing was done. This is how it is now.');else repairSay(v,page,wait.isConnected&&modal.open)}).className='primary'+(what==='history'?' danger':'')
 command('x','Cancel',()=>{}).focus();icons()
}
const REPAIR_ICON={restart:'rotate-ccw',reload:'rotate-cw',safe:'life-buoy',unsafe:'life-buoy',history:'eraser',undo:'undo-2'},repairText=v=>v.error||v.name+(v.undone?' undone':'')+'. Checked again: '+REPAIR_END[v.result][2]+'. '+v.said
function repairSay(v,page,open=true){if(!open)return message(repairText(v));repairEnd=v;settings(page);$('repairline')?.focus()}
function repairLine(parent){let v=repairEnd,box=el(parent,'div','','repairline');repairEnd=null;box.id='repairline';box.tabIndex=-1;box.setAttribute('role','status');box.hidden=!v;if(v){let [i,c]=v.error?['circle-x','fail']:REPAIR_END[v.result];box.classList.add('check',c);icon(box,i);el(box,'span',repairText(v))}}
function healthRows(box,checks,first=false){for(let c of checks.slice().reverse()){let r=document.createElement('div');r.className='check '+c.status.toLowerCase();first?box.prepend(r):box.insertBefore(r,box.firstChild);icon(r,HEALTH_ICON[c.status]||'circle');let t=el(r,'div');el(t,'b',c.label);el(t,'span',' · '+c.detail);if(c.fix)el(t,'small',c.fix)}icons()}
function healthWhen(t){if(!t)return'never';let s=(Date.now()/1000-t)|0;return s<60?'just now':s<3600?Math.round(s/60)+' min ago':new Date(t*1000).toLocaleString()}
PAGES['Diagnostics']=()=>{
 el(pane,'p','Checks run on this Mac. Nothing is sent anywhere, and reports never contain your chats or files.','muted')
 let top=el(pane,'div','','healthtop'),acts=el(pane,'div','','healthacts');repairLine(pane);let err=el(pane,'p','','toolerror'),done=el(pane,'div','','healthdone'),list=el(pane,'div','','checks'),bar=el(pane,'progress');bar.id='healthbar';bar.max=100;bar.hidden=true;err.hidden=true;err.setAttribute('role','alert');done.setAttribute('role','status')
 let hist=el(pane,'details','','healthlog');el(hist,'summary','Recent events and crash history');let log=el(hist,'div')
 const show=v=>{if(!pane.contains(top))return;top.replaceChildren();for(let [a,b] of [['Version',v.version],['AI engine',v.engine+(v.busy?' · answering':'')],['Mode',v.safe?'Safe mode':'Normal'+(v.nextsafe?' · safe mode at next start':'')],['Last full check',healthWhen(v.last)]]){let r=el(top,'div','','shortcut');el(r,'span',a);el(r,'small',b)}
  if(v.checks?.length){list.replaceChildren();healthRows(list,v.checks)}
  if(v.done?.length){done.replaceChildren();for(let d of v.done)el(done,'p',d)}
  log.replaceChildren();if(!v.events.length)el(log,'p','No events yet.','muted');for(let e of v.events.slice().reverse()){let r=el(log,'div','','shortcut');el(r,'span',e.kind.replaceAll('_',' ')+(e.detail?' — '+e.detail:''));el(r,'small',new Date(e.t*1000).toLocaleString())}
  relabel(safeBtn,v.nextsafe?'Leave safe mode':'Enter safe mode');restoreBtn.hidden=!v.waiting.restore;keepBtn.hidden=!v.waiting.removal
  undoBtn.hidden=!v.undo;if(v.undo)undoBtn.title='Undo the last repair: '+v.undo.name+', '+healthWhen(v.undo.at),undoBtn.setAttribute('aria-label',undoBtn.title)}
 // The check that runs by itself when the page opens leaves the buttons usable: Help may be pointing at one of them.
 const run=async(op,args,busyText,itself)=>{err.hidden=true;done.replaceChildren();let b=document.activeElement;if(!itself)for(let x of acts.querySelectorAll('button'))x.disabled=true;let wait=busyText&&el(done,'p',busyText,'muted');if(op==='models')bar.hidden=false;try{let v=await healthAsk(op,args);if(op!=='run'&&op!=='status'&&v.checks)healthRows(list,v.checks,true);show(op==='status'||op==='run'?v:{...v,checks:null,last:lastSeen})}catch(e){err.textContent=e.message;err.hidden=false}finally{if(wait)wait.remove();bar.hidden=true;if(pane.contains(acts))for(let x of acts.querySelectorAll('button'))x.disabled=false;if(document.activeElement===document.body)b?.focus?.()}}
 let lastSeen=0
 btn(acts,'stethoscope','Run Full Diagnostics',()=>run('run',{},'Checking…').then(()=>lastSeen=Date.now()/1000))
 btn(acts,'rotate-ccw','Restart AI Engine',()=>repairBox('restart'))
 btn(acts,'fingerprint','Verify Model Files',()=>run('models',{},'Reading every model file. A large model takes a minute or two…'))
 btn(acts,'shield-check','Check Application Integrity',()=>run('integrity',{},'Checking the app’s signature and files…'))
 btn(acts,'wrench','Repair Recoverable Issues',()=>repairBox('tidy'))
 let undoBtn=btn(acts,'undo-2','Undo the last repair',()=>repairBox('undo')),restoreBtn=btn(acts,'x','Give up the restore…',()=>repairBox('restore')),keepBtn=btn(acts,'x','Keep the data…',()=>repairBox('removal'));undoBtn.hidden=restoreBtn.hidden=keepBtn.hidden=true
 btn(acts,'file-down','Export Diagnostic Report',()=>run('export'))
 btn(acts,'folder-open','Open Logs',()=>run('logs'))
 let safeBtn=btn(acts,'life-buoy','Enter safe mode',()=>repairBox(safeBtn.lastChild.textContent.startsWith('Enter')?'safe':'unsafe'))
 btn(hist,'eraser','Clear diagnostic history',()=>repairBox('history'))
 healthAsk('status').then(v=>{lastSeen=v.last;show(v);run('run',{},'Checking…',true)}).catch(e=>{err.textContent=e.message;err.hidden=false})
 icons()
}
const PERMISSIONS=[
 ['folder-open','Files and folders','Not needed','Only the files and folders you pick, drop or paste. DENBOX AI does not ask for Full Disk Access, Documents or Downloads.','Nothing changes; you choose each file.',null],
 ['mic','Microphone','mic','Live voice chat. Sound stays in memory on this Mac and is turned into text here. The small helper DENBOX Microphone asks macOS the first time you start voice chat.','Voice chat is unavailable; typing works as before.','Privacy_Microphone'],
 ['mouse-pointer-click','Accessibility','hands','Computer use: lets the helper DENBOX Control read and press controls in apps you allow, only during such a task.','Computer use is unavailable.','Privacy_Accessibility'],
 ['monitor','Screen Recording','hands','Optional for Computer use: a picture of the one app the agent is using.','The agent works from the app’s controls without pictures.','Privacy_ScreenCapture'],
 ['key-round','Keychain','On request','Passwords for connections you add are kept in your macOS Keychain, not in DENBOX files.','You cannot save passwords for connections.',null],
 ['globe','Network','Optional','Getting a model, the model catalogue, web search, web pages, Browse tasks, connections, law lookup and Git. If you choose a cloud model, or a program on another computer, it gets the text you agree to each time. Otherwise chats and files stay on this Mac.','Everything else works offline.',null],
 ['bell','Notifications','Not used','DENBOX AI does not send notifications.','',null],
 ['camera','Camera','Not used','DENBOX AI does not use the camera.','',null]]
PAGES['Setup']=()=>{
 el(pane,'p','What DENBOX AI needs on this Mac, and why. macOS asks you itself; DENBOX AI never approves anything for you.','muted')
 let checks=el(pane,'div','','checks');el(checks,'p','Checking this Mac…','muted');let perms=el(pane,'div','','perms'),err=el(pane,'p','','toolerror');err.hidden=true
 healthAsk('run').then(v=>{if(!pane.contains(checks))return;checks.replaceChildren();healthRows(checks,v.checks.filter(c=>['os','chip','memory','disk','write','database','runtime','model','integrity','network'].includes(c.key)));drawPerms(v.mic,null)}).catch(e=>{err.textContent=e.message;err.hidden=false})
 // macOS decides. DENBOX says where, and looks afterwards whether it worked; it never opens the question of macOS from here.
 const look=async(name,kind)=>{let yes=null,why='';err.hidden=true
  try{if(kind==='mic'){let v=await healthAsk('mic');if(v.mic)known.mic=v.mic;yes=v.mic==='granted'||(v.mic==='not asked'||!v.mic?null:false);if(v.mic==='not asked')why='macOS was not asked yet. It asks when you start voice chat for the first time.'}
   else{known.hands=await new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('hands',{op:'status',id,args:{}})});yes=known.hands[name==='Accessibility'?'access':'screen']??null}
  }catch(e){why=e.message}
  if(!pane.contains(perms))return;known.said={name,text:yes?'Solved: macOS allows it now.':yes===false?'Still there: macOS does not allow it. Choose Open System Settings, switch on '+(kind==='mic'?'DENBOX Microphone':'DENBOX Control')+' there, then check again. If it is on already, remove it there with the minus button and ask macOS again.':'Not known: '+(why||'there was no answer. Try again.')}
  drawPerms(known.mic,known.hands,known.said);announceText(name+': '+known.said.text);[...perms.querySelectorAll('button')].find(b=>b.title==='Check now: '+name)?.focus()}
 const known={mic:'',hands:null}
 const drawPerms=(mic,hands,said)=>{known.mic=mic;perms.replaceChildren();el(perms,'h3','Permissions')
  for(let [i,name,kind,why,decline,page] of PERMISSIONS){let card=el(perms,'section','','linkcard perm');let h=el(card,'div','','row');icon(h,i);el(h,'b',name)
   let status=kind==='mic'?{granted:'Granted',denied:'Denied',restricted:'Restricted','not asked':'Not requested'}[mic]||'Not requested':kind==='hands'?(hands?(hands[name==='Accessibility'?'access':'screen']?'Granted':'Not granted'):'Not checked'):kind
   el(h,'span',status,'pill '+status.toLowerCase().replace(/ /g,''));el(card,'small',why);if(decline)el(card,'small','If you decline: '+decline,'muted')
   let row=el(card,'div','','row');if(page)btn(row,'settings','Open System Settings',()=>post('health',{op:'privacy',page}));if(page)btn(row,'refresh-cw','Check now',()=>look(name,kind),'Check now: '+name);let told=el(card,'p','','permsaid');told.setAttribute('role','status');if(said?.name===name)told.textContent=said.text;else told.hidden=true
  }
  let end=el(perms,'div','','row');btn(end,'check','Done',()=>{setPref('setup.done','1');modal.close()}).className='primary';icons()}
}
function safeOffer(){repairBox('safe','Diagnostics','DENBOX AI ended unexpectedly several times. Safe mode starts it with less, so you can check what is wrong. Your chats and files are kept.')}
// PerfLimiter, an optional app next to DENBOX: only its limit for GPU memory is read. What each state means and what to do about it.
const agoText=s=>s<10?'just now':s<60?s+' seconds ago':s<3600?Math.round(s/60)+' min ago':Math.round(s/3600)+' h ago',mbText=n=>(n/1024).toFixed(1).replace('.0','')+' GB'
const LINK_TEXT={
 off:'PerfLimiter is a separate app that can change how much memory AI models may use on this Mac. If you connect it, DENBOX reads that limit and shows which models fit. It only reads this one number and never changes a setting. DENBOX works without it.',
 asking:'Asking PerfLimiter…',ready:'Connected. DENBOX reads this limit and never changes it. To change it, open PerfLimiter.',
 missing:'PerfLimiter was not found on this Mac. Install it, then choose Read again.',old:'This PerfLimiter does not know the question DENBOX asks. Update PerfLimiter, then choose Read again.',
 denied:'DENBOX did not use this copy of PerfLimiter.',hung:'PerfLimiter did not answer within 5 seconds. Choose Read again to try once more.',
 malformed:'PerfLimiter gave an answer that cannot be a memory limit of this Mac, so DENBOX did not use it. Update PerfLimiter, then choose Read again.'}
const LINK_WORD={asking:'Asking…',ready:'Connected',missing:'Not found',old:'Too old',denied:'Not trusted',hung:'No answer',malformed:'Answer not usable'}
// The other direction: the assistant in PerfLimiter may use the models of DENBOX. It has to ask, and this page can say no.
const LEND_TEXT={none:'The assistant in PerfLimiter does not use your models. If you connect it there, it is listed here.',
 on:'The assistant in PerfLimiter may use the models on this Mac. It gets answers and the list of models, never your chats, files or notes. The model you chose for DENBOX stays as it is.',
 off:'You switched this off. The assistant in PerfLimiter cannot use your models until you allow it again and connect it there.',
 damaged:'The record of this permission cannot be read, so the assistant in PerfLimiter cannot use your models. Connect it again there.'}
const linkText=v=>LINK_TEXT[v.state]+(v.state==='denied'?' '+v.why+' Install PerfLimiter again, then choose Read again.':'')+(['off','asking','ready'].includes(v.state)?'':' Everything else in DENBOX works as usual.')
// Model processes of DENBOX that began under another limit. A program keeps the limit from its start, so this says who is affected and offers to load only what is idle.
const OLDER_TEXT={voice:n=>'The model kept ready for voice chat was loaded when the limit was '+n+'. It keeps that limit until it is loaded again.',answer:n=>'An answer is being written. It may keep the earlier limit of '+n+' until it is finished. It is not interrupted, and the next answer uses the new limit.',agent:n=>'The agent is working. It may keep the earlier limit of '+n+' until it is finished. It is not interrupted, and the next task uses the new limit.'}
function drawOlder(parent){
 let box=el(parent,'div','','older'),say=el(box,'p');say.setAttribute('role','status');repairLine(box)
 let again=btn(el(box,'div','','healthacts'),'rotate-cw','Load it again',()=>repairBox('reload','Performance'))
 again.setAttribute('aria-label','Load it again: the model for voice chat');again.hidden=true
 const show=v=>{let old=v.older||[],voice=old.some(o=>o[0]==='voice'),t=old.map(([k,mb])=>OLDER_TEXT[k](mbText(mb))+(k==='voice'&&v.busy?' An answer is being written now, so it is left alone until that is finished.':'')).join(' ');if(say.textContent!==t)say.textContent=t;again.hidden=!voice||v.busy}
 return show
}
function drawLink(here){
 el(pane,'h3','PerfLimiter (optional)');let about=el(pane,'p','','muted'),rows=el(pane,'div','','healthtop'),older=drawOlder(pane),acts=el(pane,'div','','healthacts'),turn=0,on=null;about.id='linkabout';about.setAttribute('role','status')
 const row=a=>{let r=el(rows,'div','','shortcut');el(r,'span',a);return el(r,'small','')},state=row('Connection'),limit=row('Memory limit'),read=row('Last good reading')
 const say=(n,t)=>{if(n.textContent!==t)n.textContent=t}   // unchanged text is left alone, so VoiceOver does not repeat it
 const show=v=>{let a=v.assistant;lend.hidden=!a;refuse.hidden=!a||a.state!=='on';allow.hidden=!a||a.state!=='off';if(a)say(lend,LEND_TEXT[a.state]||LEND_TEXT.damaged);on=v.on;prefs.perflimiter=on?'1':'0';say(about,linkText(v));rows.hidden=again.hidden=off.hidden=!v.on;join.hidden=v.on;older(v);if(!v.on)return;say(state,LINK_WORD[v.state]);say(limit,v.mb===null?'Not known':mbText(v.mb)+' of '+mbText(v.total)+(v.used?'':' · not used now'));say(read,v.age===null?'Never':agoText(v.age))}
 const ask=async(what,focus)=>{let mine=++turn;if(what)say(about,LINK_TEXT.asking);try{let v=await healthAsk('companion',{do:what});if(mine!==turn||!here.isConnected||pane!==here)return;show(v);if(focus==='lend')(allow.hidden?refuse.hidden?lend:refuse:allow).focus();else if(focus)(v.on?again:join).focus()}catch(e){if(mine===turn&&here.isConnected)say(about,e.message)}}
 const join=btn(acts,'plug','Connect PerfLimiter',()=>ask('connect',true)),again=btn(acts,'refresh-cw','Read again',()=>ask('read')),off=btn(acts,'unplug','Disconnect',()=>ask('disconnect',true))
 let lend=el(pane,'p','','muted'),lendacts=el(pane,'div','','healthacts');lend.id='lendabout';lend.setAttribute('role','status')
 const refuse=btn(lendacts,'unplug','Stop lending models',()=>ask('refuse','lend')),allow=btn(lendacts,'plug','Allow it to ask again',()=>ask('lend','lend'))
 again.setAttribute('aria-label','Read again: the memory limit from PerfLimiter');off.setAttribute('aria-label','Disconnect PerfLimiter')
 show(prefs.perflimiter==='1'?{on:true,state:'asking',mb:null,age:null}:{on:false,state:'off'});ask();return()=>on&&ask()   // while the page is open; PerfLimiter is not asked while disconnected
}
// Performance: the mode, how closely videos are looked at, and what this Mac is doing now. Nothing is estimated: what cannot be read is left out.
const POWER_TEXT={'Balanced':'Normal settings. In this mode DENBOX always saves power by itself while this Mac is hot, or runs on battery at 20% or less.','Maximum performance':'More room for deep thinking, more pictures of a video, and this Mac stays awake while an answer is written. It uses more power.','Battery saver':'No automatic deep thinking, fewer pictures of a video, and live voice loads its model anew for each turn, so it answers later.'}
// DENBOX adapts to this Mac: off until chosen. A mode chosen by hand stays until the owner gives it back. Every change DENBOX made is listed with its reason.
function drawAdapt(here,done){
 el(pane,'h3','Adapt to this Mac');let about=el(pane,'p','','muted'),acts=el(pane,'div','','healthacts'),list=el(pane,'div','','adapted'),turn=0;about.id='adaptabout';about.setAttribute('role','status')
 const say=(n,t)=>{if(n.textContent!==t)n.textContent=t}
 const show=v=>{let a=v.adapt;prefs.adaptive=a.on?'1':'0';prefs['adaptive.hold']=a.held?'1':'0'
  say(about,!a.on?'DENBOX can save power while this Mac is hot, memory is short, the battery is low or Low Power Mode is on, and let scheduled tasks wait meanwhile. It only changes how DENBOX itself works, never a setting of your Mac or of another app, and it tells you each time. This is off. Balanced alone still saves power while this Mac is hot or runs on battery at 20% or less; the other two modes do not change by themselves.':a.held?'You decide: DENBOX keeps the mode you chose and changes nothing by itself.':v.why||'DENBOX adapts when it has to. At the moment nothing is changed.')
  start.hidden=a.on;keep.hidden=!a.on||a.held;back.hidden=!a.held;off.hidden=!a.on
  let mark=JSON.stringify(a.log);if(list.mark!==mark){list.mark=mark;list.replaceChildren();el(list,'small','Changed by DENBOX itself','muted');for(let c of a.log){let r=el(list,'div','','shortcut');el(r,'span',c.text);el(r,'small',new Date(c.at*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}))}}list.hidden=!a.on||!a.log.length}
 const act=(what,next)=>async()=>{let mine=++turn;try{let v=await healthAsk('adapt',{do:what});if(mine!==turn||!here.isConnected||pane!==here)return;show(v);done(v);next().focus()}catch(e){if(here.isConnected)say(about,e.message)}}
 const start=btn(acts,'gauge','Let DENBOX adapt',act('on',()=>keep)),keep=btn(acts,'hand','Keep my mode',act('hold',()=>back)),back=btn(acts,'rotate-ccw','Let DENBOX adapt again',act('resume',()=>keep)),off=btn(acts,'x','Turn off',act('off',()=>start))
 off.setAttribute('aria-label','Turn off: DENBOX adapts by itself');list.setAttribute('role','group');list.setAttribute('aria-label','What DENBOX changed by itself')
 show({adapt:{on:prefs.adaptive==='1',held:prefs['adaptive.hold']==='1',log:[]}});return{turn:()=>turn,show:(v,mine)=>{if(mine===turn&&v.adapt)show(v)}}
}
PAGES['Performance']=()=>{
 const here=pane;paneDropdown('Performance mode','power',Object.keys(POWER_TEXT));let mode=pane.lastChild,about=el(pane,'p','','muted');about.setAttribute('role','status')
 paneDropdown('Look at videos','video',['Balanced','Quick','Thorough']);el(pane,'p','Quick: up to 12 pictures and 15 minutes of sound. Balanced: 36 pictures and 1 hour. Thorough: 108 pictures and 3 hours, which can take many minutes. Each answer says what was covered.','muted')
 const adapt=drawAdapt(here,v=>told(v))
 el(pane,'h3','This Mac now');let now=el(pane,'div','','healthtop load'),err=el(pane,'p','','toolerror');err.hidden=true;err.setAttribute('role','alert')
 el(pane,'h3','Last answers');let last=el(pane,'div','','healthtop')
 const line=(box,a,b)=>{let r=el(box,'div','','shortcut');el(r,'span',a);el(r,'small',b)},size=b=>(b/2**30).toFixed(b<2**34?1:0)+' GB',middle=a=>a.slice().sort((x,y)=>x-y)[a.length>>1]
 const text=m=>m==='Balanced'&&prefs.adaptive==='1'?'Normal settings.':POWER_TEXT[m]
 function told(v){let other=v.mode&&v.mode!==mode.value,t=(other?'In use now: '+v.mode+'. ':'')+(!v.adapt?.on&&v.why||text(other?v.mode:mode.value));if(about.textContent!==t)about.textContent=t}
 const change=mode.onchange;mode.onchange=()=>{change();told({});setTimeout(look,300)};told({})
 const look=async()=>{try{let mine=adapt.turn(),v=await healthAsk('load');if(!here.isConnected||pane!==here)return;err.hidden=true;if(mine===adapt.turn()){adapt.show(v,mine);told(v)}now.replaceChildren()
   if(v.cpu!==null)line(now,'Processor',v.cpu+'%');if(v.gpu!==null)line(now,'Graphics',v.gpu+'%');if(v.memory!==null)line(now,'Memory in use',size(v.memory)+' of '+size(v.total));if(v.pressure)line(now,'Memory pressure',v.pressure+(v.swap?' · '+Math.round(v.swap)+' MB swapped':''))
   if(v.heat!==null)line(now,'Temperature',['normal','warm','hot','too hot'][v.heat]??'unknown');line(now,'Power',v.battery===null?'No battery':v.battery+'%'+(v.plugged?', plugged in':', on battery'));if(v.low!==null)line(now,'Low Power Mode',v.low?'on':'off');line(now,'Free disk space',size(v.free)+' of '+size(v.disk))
   last.replaceChildren();if(!v.speeds.length)el(last,'p','No answers measured yet.','muted');else{let s=v.speeds,load=s.map(x=>x.load).filter(x=>typeof x==='number');line(last,'Latest',s.at(-1).speed+' tokens a second · '+s.at(-1).tokens+' tokens');line(last,'Middle of the last '+s.length,middle(s.map(x=>x.speed))+' tokens a second');if(load.length)line(last,'Loading the model',middle(load)+' s')}
  }catch(e){if(pane===here){err.textContent=e.message;err.hidden=false}}}
 const link=drawLink(here),again=async()=>{await look();if(pane===here&&here.isConnected&&modal.open){link();setTimeout(again,3000)}};again()
}
