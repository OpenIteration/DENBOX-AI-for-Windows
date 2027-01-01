// Tasks that DENBOX works through alone (workroom.py). They run in the place of the agent and are drawn by agent.js. This file adds their own card, their own line
// of control and their result, by going around some functions of the page. Those are named here with what they take: tests/test_workpage.py turns red when one of
// them, or one that is only used, is no longer there like this.
const WORK_AROUND={agentMenu:'e',extraCommands:'',pickAgent:'mode',agentSend:'',guardInto:'box,v',agentApproval:'box,w',agentTurn:'section,answer,stats',agentStart:'op,args',agentStep:'box,s,over',chatLive:''}
const WORK_USES={menu:'e,items',liveInto:'box,log',agentReport:'box,reply,facts,own,imported',agentSteps:'box,steps,over',composer:'',fill:'v,all',routeShow:'',easyNow:'',easyGo:'o,about=o.about,more={}',hubRefresh:'',modelLabel:'',easyShow:'',settings:'page=settingsPage'}
const workUI={goOn:null,results:new Map()},WORK_STATE={asks:'has a question for you',partly:'not everything is settled',stopped:'stopped',failed:'could not finish',interrupted:'interrupted'}
AGENT_FOR.Work=['sparkles','DENBOX does it alone','What should DENBOX do?','It looks things up, reads files you attach, calculates and writes new files. It asks you before it goes on the web, writes a file or runs a program.'];AWAY.push('Work')
Object.assign(STEP,{work_search:['search','Searched the web for','Searching the web for'],work_page:['globe','Read the page','Reading the page'],work_files:['folder-open','Looked which files there are','Looking which files there are'],work_file:['file-text','Read the file','Reading the file'],work_find:['text-search','Searched your files for','Searching your files for'],work_write:['file-plus','Wrote the file','Writing the file'],work_sum:['calculator','Calculated','Calculating'],work_program:['square-terminal','Ran a small program','Running a small program'],work_check:['clipboard-check','Compared the answer with what was found','Comparing the answer with what was found']})
document.head.append(Object.assign(document.createElement('style'),{textContent:'.approval.workcard,#agentchat .approval.workcard{gap:2px;max-width:none;padding:7px 13px}.workresult .quote{display:block}.workcard details{font-size:12px;line-height:1.4}.workcard details small{display:block;overflow-wrap:anywhere}.workcard>b{line-height:1.3}.workcard .may{font-size:13px;line-height:1.4}.workcard h4{margin:2px 0 0;font-size:13px;line-height:1.3}.workcard .row{margin-top:4px}.workcard .row button{padding-block:4px}.workcard .task{line-height:1.4;white-space:pre-wrap;overflow-wrap:anywhere;max-height:120px;overflow:auto}.workadd{flex-basis:100%;display:flex;gap:8px}.workadd input{flex:1;min-width:0}#chatguard.work{flex-wrap:wrap}.workresult{display:grid;gap:6px;margin:10px 0;font-size:13px}.workresult .row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.workresult .row>.grow{flex:1;min-width:0;overflow-wrap:anywhere}.workresult pre{max-height:220px;overflow:auto;white-space:pre-wrap}'}))
const workAround=(name,make)=>{let was=globalThis[name];if(typeof was!=='function')throw Error('work.js: '+name+' is missing');globalThis[name]=make(was)}
const workStep=(name,what)=>(STEP[name]?.[2]||'Working on')+' '+what   // the words of a step while it runs
const workPick=(run=null)=>{pickAgent('Work');if(agentFor!=='Work')return;workUI.goOn=run;if(run!==null){$('q').placeholder='Your answer, or what else DENBOX should do';let t=$('agentfor').querySelector('span');t.replaceChildren();el(t,'b','DENBOX goes on with this task. ');t.append('It keeps what it has found and asks you again before it goes on the web, writes a file or runs a program.')}}
// ---- starting
// A task that goes on takes its files and notes with it, whichever button it was: the message before shows them no longer.
workAround('agentStart',was=>async(op,args)=>{let ok=await was(op,args);if(ok&&args.resume!=null){workUI.results.clear();document.querySelector('.workresult[data-run="'+args.resume+'"]')?.remove()}return ok})
workAround('agentMenu',was=>e=>{let plain=menu;menu=(e,items)=>plain(e,[items[0],['sparkles','DENBOX does it alone',()=>workPick()],...items.slice(1)]);try{was(e)}finally{menu=plain}})
workAround('extraCommands',was=>()=>{command('sparkles','Task that DENBOX does alone',()=>setTimeout(()=>workPick()));was()})
workAround('pickAgent',was=>mode=>{workUI.goOn=null;was(mode);if(agentFor!=='Work')return;let a=$('agentfor'),r=route?.coding;for(let n of a.querySelectorAll('.farnote'))n.remove();if(r?.why)el(a.querySelector('span'),'span',' '+r.name+' cannot do this now: '+r.why,'farnote')})
workAround('agentSend',was=>async()=>{
 if(agentFor!=='Work')return was()
 let text=q.value.trim(),goOn=workUI.goOn;if(!text)return message('Write what DENBOX should do')
 if(await workModel())return
 if(await agentStart('start',{task:text,mode:'Work',...(goOn!==null?{resume:goOn}:{})})){workUI.results.clear();clearTimeout(draftTimer);draftSave=null;pickAgent('');if(q.value.trim()===text){q.value='';q.style.height='auto'}composer()}
})
// No model yet: the line above the message box says that sending starts the download, so it does for a task too. The task stays in the box; nothing of it is sent anywhere.
// The connection may have changed since the line was drawn: what speaks against a download is read again first, and the app looks once more itself.
// starts: false for a task in Mac apps or on the web. The line says that only the button starts a download for it, because the models that come by themselves did not pass our test for such tasks.
async function workModel(starts=true){
 if(hubState&&!hubState.active)try{await hubRefresh()}catch{}
 let s=easyNow();if(!s&&!(hubState&&!hubState.active&&firstNow()))return false
 if(starts&&s?.get&&!s.lost&&hubState.auto&&!hubState.auto.why&&!hubState.auto.busy&&!easyAsks)await easyGo(s.get,s.get.about,{task:true})
 if(firstNow())message('Your task stays here. Send it when the AI model is ready.');else{message('DENBOX needs an AI model for this. The line above the message box shows the way to one.');easyShow()}
 return true
}
// ---- while it works
workAround('guardInto',was=>(box,v)=>{
 if(v?.mode!=='Work'){if(box.classList.contains('work')){box.classList.remove('work');box.replaceChildren();box.dataset.is=''}return was(box,v)}
 let g=v.guard,says=v.paused?'Paused. Nothing goes on until you press Continue.':v.waiting?'DENBOX waits for your answer.':'DENBOX works alone'+(g?' · '+g.used+' of at most '+g.of+' actions':''),is='work'+v.id+(v.paused?'paused':'on')
 box.hidden=false;if(box.dataset.is===is){let t=box.querySelector('.grow');if(t.textContent!==says)t.textContent=says;return}
 let old=box.querySelector('input'),typed=box.dataset.is?.startsWith('work'+v.id)?old?.value||'':'',at=box.contains(document.activeElement)&&(document.activeElement===old?'input':'button')
 box.dataset.is=is;box.classList.add('work');box.replaceChildren();icon(box,v.paused?'circle-pause':'shield-check');el(box,'span',says,'grow');let b=btn(box,v.paused?'play':'pause',v.paused?'Continue':'Pause',()=>agentTry('pause',{on:!v.paused})),r=el(box,'div','','workadd'),i=el(r,'input');i.placeholder='Add something for DENBOX to know…';i.maxLength=2000;i.value=typed;i.setAttribute('aria-label','Add something to the task')
 let add=async()=>{let text=i.value.trim();if(text&&await agentTry('add',{text})){i.value='';message('DENBOX takes it in at its next step')}};btn(r,'corner-down-left','Add',add);i.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();e.stopPropagation();add()}};icons();if(at)(at==='input'?i:b).focus({preventScroll:true})
})
// A step that waits for a yes: agent.js would say “Wants to change”, which is for files of a project.
workAround('agentStep',was=>(box,s,over)=>was(box,!over&&s.name.startsWith('work_')&&agentUI.live?.waiting?.step===s.n?{...s,title:workStep(s.name,s.target).trim()}:s,over)||workBody(box,s))
// What was written or run: only when the step is opened.
function workBody(box,s){
 let d=s.body&&box.querySelector(':scope>details.agentstep');if(!d)return
 let was=d.querySelector('pre'),t=document.createElement('small'),p=document.createElement('pre');t.textContent=s.name==='work_program'?'The program':'What was written';p.textContent=clearText(s.body)+(s.body.length>=4000?'\n…':'');d.firstChild.after(t,p);if(was){let o=document.createElement('small');o.textContent='What came of it';was.before(o)}
}
// The step under way stands in the chat. Below the message box stays the name of the model, so that the same line is not there twice.
workAround('chatLive',was=>()=>{was();if(agentUI.live?.turn&&agentUI.live.mode==='Work'){let t=modelLabel(),n=$('statusText');if(n.textContent!==t)n.textContent=t;let says=agentUI.live.paused?'Paused':agentUI.live.status;if(workUI.said!==says){workUI.said=says;announceText(says)}}})
workAround('agentApproval',was=>(box,w)=>{
 if(w.kind!=='start')return was(box,w)
 let a=el(box,'div','','approval workcard');a.setAttribute('role','group');a.setAttribute('aria-label','DENBOX asks before it starts');el(a,'b',w.again?'Go on with this task?':'Start this task?')
 el(a,'h4','What it will do');el(a,'div',w.task,'task');if(w.first)el(a,'small','First step: '+workStep(...w.first))
 el(a,'h4','What it may do, for this task only');let may=(w.may||[]).join(', ').replace('search the web',s=>s+(w.most?' (at most '+w.most+' searches)':''));el(a,'div',may?may[0].toUpperCase()+may.slice(1)+'.':'','may')
 if(w.search?.length){
  if(w.search.some(s=>!s.told))el(a,'small','Search words go to '+w.search.map(s=>s.name).join(' and ')+'.')
  let told=w.search.filter(s=>s.told).map(s=>(s.told.startsWith(s.name)?'':s.name+': ')+s.told);if(told.length)el(a,'small',told.join(' '))
  for(let s of w.search)if(s.paid)el(a,'small','Each search counts toward your plan with '+s.name+'.')
  let more=w.search.filter(s=>s.terms||s.privacy);if(more.length){let d=el(a,'details');el(d,'summary','Terms and privacy of '+more.map(s=>s.name).join(' and '));for(let s of more)el(d,'small',s.name+': '+[s.terms,s.privacy].filter(Boolean).join(' and '))}}
 if(w.hint)el(a,'small',w.hint);el(a,'h4','What it never does without a further yes from you');el(a,'small',w.never)
 const reply=ok=>{if(a.contains(document.activeElement)){a.tabIndex=-1;a.focus({preventScroll:true})}for(let b of a.querySelectorAll('button'))b.disabled=true;askAgent('decide',{ask:w.ask,ok,always:false,note:''})}
 let r=el(a,'div','','row');btn(r,'check',w.again?'Go on':'Start',()=>reply(true)).className='primary';btn(r,'x','Do not start',()=>reply(false));if(w.hint)btn(r,'settings','Add a search service',()=>settings('Privacy'));let o=new ResizeObserver(()=>{if(!a.isConnected)o.disconnect();else if(a.offsetParent)a.scrollIntoView({block:'end'})});o.observe(chat)   // the line of control below takes its room at some later moment
})
// ---- afterwards
workAround('agentTurn',was=>(section,answer,stats)=>{
 let info=null;try{info=JSON.parse(stats)}catch{}
 if(info?.mode!=='Work')return was(section,answer,stats);if(answer===null||!info.state)return
 let d=el(section,'details','','agentsteps');el(d,'summary','DENBOX worked alone · '+Math.max(0,info.steps-1)+(info.steps===2?' step':' steps')+(WORK_STATE[info.state]?' · '+WORK_STATE[info.state]:''));let ready=workResult(info.run)
 d.ontoggle=async()=>{if(!d.open||d.dataset.done)return;d.dataset.done=1;let r=await ready;if(!r)return void el(d,'p','The steps are no longer there.','muted');agentSteps(d,r.steps,true);icons()}
 ready.then(r=>{if(r&&section.isConnected)workShow(section,info,r)})
})
// The result is read once for each task: the page is drawn anew after every message.
function workResult(run){if(!workUI.results.has(run)){let r=askAgent('result',{run}).catch(()=>{workUI.results.delete(run);return null});workUI.results.set(run,r)}return workUI.results.get(run)}
function workShow(section,info,r){
 let box=document.createElement('div');box.className='workresult';box.dataset.run=info.run
 for(let f of r.files){let d=el(box,'details'),h=el(d,'summary');el(h,'b',f.name);el(h,'span',' · '+(f.size<1024?f.size+' bytes':Math.round(f.size/1024)+' KB'));el(d,'pre',f.text);btn(d,'folder-open','Show in Finder',()=>agentTry('show',{run:info.run,name:f.name}))}
 if(r.sources.length){el(box,'b',r.sources.length===1?'Source':'Sources');r.sources.forEach((s,n)=>{let a=el(box,'div','','row'),t=el(a,'span','','grow');el(t,'span',s.title||s.url);el(t,'small',' '+s.url+' · read on '+s.at+(s.when?' · page from '+s.when:''));if(s.quote)el(t,'small','It says: “'+s.quote+'”','quote');if(s.opens)btn(a,'external-link','Open',()=>agentTry('source',{run:info.run,n}),'Open this page in your browser: '+s.url)})}
 if(r.kept&&['asks','partly','done'].includes(info.state))btn(box,info.state==='asks'?'message-circle-reply':'step-forward',info.state==='asks'?'Answer':'Go on with this task',()=>{if(busy)return message('Finish or stop the current task first');workPick(info.run)})
 if(['partly','done'].includes(info.state))el(box,'small','It can be wrong. Check figures, tables, plans and anything important.','quote')
 if(!box.childElementCount)return;let tools=section.querySelector(':scope>.tools');tools?tools.before(box):section.append(box);icons()
}
// ---- Preferences, Privacy: the search service that somebody may add for these tasks. Nothing is asked before a key or address is entered and used.
const workPrivacy=PAGES.Privacy;PAGES.Privacy=()=>{workPrivacy();let box=el(pane,'section','','linkcard websearch');pane.insertBefore(box,pane.querySelector(':scope>label'));workSearch(box)}
SETTINGS_INDEX.Privacy+=' web search service key internet tavily brave searxng'
async function workSearch(box,v){
 if(!v){try{v=await askAgent('searching')}catch(e){return void el(box,'p',e.message,'toolerror')}if(!box.isConnected)return}
 const had=box.contains(document.activeElement),back=keepFocus(box);box.replaceChildren();const head=el(box,'h3','Web search')
 let few=v.standard.join(' and ');el(box,'p',v.kind?'Tasks that DENBOX does alone search with '+v.name+', then with '+few+'.':'Tasks that DENBOX does alone search '+few+'. These need no key, but do not know shops, prices, opening hours and news. For those, add one search service of your own.');if(v.chat)el(box,'p','A message in a chat that needs something current also asks DuckDuckGo, whose page DENBOX opens in its own browser. DuckDuckGo has not agreed to that and may stop it.')
 const say=el(box,'p','','toolerror');say.hidden=true;say.setAttribute('role','alert')
 const go=async(op,args={},done)=>{say.hidden=true;try{let r=await askAgent(op,args);if(done){await workSearch(box,r);message(done)}}catch(e){say.textContent=e.message;say.hidden=false}}
 if(v.kind){let s=v.offers.find(o=>o.kind===v.kind);el(box,'small',s.told);let r=el(box,'div','','row');btn(r,'search','Try it',()=>{message('Asking '+v.name+'…');go('searchtry')},'Sends one search about the opening hours of a public library');btn(r,'x','Remove',()=>go('searchdrop',{},v.name+' is no longer used, and its key is gone.'))}
 else btn(el(box,'div','','row'),'trash-2','Delete a stored key',()=>go('searchdrop',{},'No key of a search service is stored any more.'),'Removes keys of search services from your Keychain, for example one that was still there when a backup came back')
 for(let s of v.offers){
  if(s.kind===v.kind)continue
  let d=el(box,'details');d.dataset.kind=s.kind;el(d,'summary',(v.kind?'Use '+s.name+' instead':'Add '+s.name));el(d,'small',s.setup+' '+s.told)
  let row=el(d,'div','','row'),i=el(row,'input');i.style.cssText='flex:1;width:auto;min-width:0';i.autocomplete='off';i.spellcheck=false;i.maxLength=300;if(s.kind==='searx')i.placeholder='https://…';else{i.type='password';i.placeholder='Your key'}i.setAttribute('aria-label',s.kind==='searx'?'Address of your SearXNG':'Key of '+s.name)
  let use=()=>{if(i.value.trim())go('searchuse',{kind:s.kind,given:i.value},s.name+' is used from the next task on.')};btn(row,'check','Use',use);i.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();use()}}
  if(s.terms){let l=el(d,'div','','row');btn(l,'external-link','Terms',()=>go('searchpage',{kind:s.kind,page:'terms'}),'Opens the terms of '+s.name+' in your browser');btn(l,'external-link','Privacy',()=>go('searchpage',{kind:s.kind,page:'privacy'}),'Opens the privacy page of '+s.name+' in your browser');el(l,'small','The contract and any cost are between you and '+s.name+'.')}
 }
 el(box,'small','A key is kept in your Keychain and goes only to that company. Each search counts toward your plan there; a task makes at most '+v.most+' before it has to ask again. The card before a task that searches names who gets the words.');icons();back();if(had&&document.activeElement===document.body){head.tabIndex=-1;head.focus({preventScroll:true})}
}
