// Coding agent panel. It only displays and relays: agent.py decides what is allowed and waits for the owner's answers.
const agentUI={on:false,mode:'Ask',runs:[],live:null,repeats:[],keep:null}
const AGENT_MODES=[['Ask','search','Ask','Looks only. Answers questions about the project.'],['Plan','list-checks','Plan','Looks only. Returns a plan to review.'],['Edit','file-pen-line','Edit','Shows you every change before writing it.'],['Agent','bot','Agent','Writes changes right away and can undo them. Asks before every command and connected tool.'],['Browse','globe','Browse','Uses a separate browser window, with none of your sign-ins or files. Asks before each new site, typing and buttons.'],['Computer','mouse-pointer-click','Computer','Uses Mac apps you allow. Asks before each app, press and text. Stop with ⌃⌥⌘.']]
const AWAY=['Browse','Computer']
const askAgent=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('agent',{op,id,args})}),agentTry=async(op,args)=>{try{return await askAgent(op,args)}catch(e){failure(e);return null}}
function showChat(){if(agentUI.on){agentUI.on=false;dev.chat=true}else dev.chat=!dev.chat;layout()}
async function agentMode(on=!agentUI.on){if(!dev.on)await codeMode(true);agentUI.on=on;layout();if(on){await agentLoad();$('agenttask').focus()}}
function agentModes(e){menu(e,AGENT_MODES.map(([m,n,l,about])=>[m===agentUI.mode?'check':n,l,()=>{agentUI.mode=m;agentBar()},false,m===agentUI.mode]));for(let [i,a] of [...document.querySelectorAll('#menu button')].entries()){el(a,'small',AGENT_MODES[i][3]);a.title=AGENT_MODES[i][3]}$('menu').classList.add('modes')}
async function agentLoad(){let v=await agentTry('view');if(v)agentTake(v);return v}
function agentTake(v){if(v.route)routeTake(v.route);agentUI.runs=v.runs.filter(r=>r.state!=='running');agentUI.live=v.live;agentUI.repeats=v.repeats||[];agentUI.keep=v.keep;drawAgent();chatLive();chatKeep()}
// What to know before a task in an app or on the web with this model.
const farNote=r=>[r?.unproven,r?.model&&r.model.kind!=='vision'?'This model reads text only. It works with the names and numbers of controls, gets no pictures, and cannot point at a place it does not see.':''].filter(Boolean).join(' ')
const agentRoute=()=>AWAY.includes(agentUI.mode)?route?.away:route?.folder
function agentBar(){
 let m=AGENT_MODES.find(m=>m[0]===agentUI.mode),b=$('agentmode'),g=$('agentgo'),on=!!agentUI.live,r=agentRoute(),far=AWAY.includes(agentUI.mode),no=r?.why||far&&r?.outside||'';b.replaceChildren();icon(b,m[1]);el(b,'span',m[2]);b.title=m[3];b.disabled=on;g.replaceChildren();icon(g,on?'square':'arrow-up');g.title=on?'Stop task':'Start task';g.setAttribute('aria-label',g.title)
 $('agenttask').placeholder=agentUI.mode==='Browse'?'What should it do on the web?':agentUI.mode==='Computer'?'What should it do in an app?':'Describe a task for this project…'
 $('agenthint').textContent=on?(agentUI.live.paused?'Paused':agentUI.live.status):m[3]+(r?.name?' · '+(no?r.name+' cannot do this now: '+no:'Model: '+r.name+(r.about?', '+r.about:'')):'');let d=$('agentdoubt'),says=on||no?'':far?farNote(r):r?.doubt||'';d.hidden=!says;if(d.dataset.says!==says+(r?.key||'')+controlTesting){d.dataset.says=says+(r?.key||'')+controlTesting;d.textContent=says;if(says&&far&&r?.unproven){controlTest(d,r.key,()=>agentLoad())}};agentGuard();icons()
}
const STEP={list_files:['folder-open','Looked in','Looking in'],read_file:['file-text','Read','Reading'],search:['text-search','Searched for','Searching for'],use_skill:['graduation-cap','Read the skill','Reading the skill'],tools:['plug','Left out','Left out'],edit_file:['file-pen-line','Edited','Editing'],create_file:['file-plus','Created','Creating'],run_command:['square-terminal','Ran','Running'],open_page:['globe','Opened','Opening'],read_page:['file-text','Read the page','Reading the page'],click:['mouse-pointer-click','Pressed a control','Looking at a control'],press:['mouse-pointer-click','Pressed a control','Looking at a control'],type_text:['text-cursor-input','Typed','Typing'],press_enter:['corner-down-left','Sent a form','Sending a form'],go_back:['arrow-left','Went back','Going back'],look:['eye','Looked at the screen:','Looking at the screen:'],plan:['list-checks','Made a plan','Making a plan'],list_apps:['app-window','Listed open apps','Listing open apps'],use_app:['app-window','Opened','Opening'],read_app:['file-text','Read the window','Reading the window'],read_menu:['menu','Read the menu','Reading the menu'],choose_menu:['menu','Chose a menu item','Looking at the menu'],press_key:['keyboard','Pressed a key','Pressing a key']}
const RECEIPT={verified:['badge-check','Done'],unknown:['circle-help','Sent, result not seen'],failed:['circle-x','Did not work'],canceled:['ban','Not done'],declined:['ban','Declined']}
function receipt(box,r){let [i,t]=RECEIPT[r.state]||RECEIPT.unknown,a=el(box,'small','','receipt came-'+r.state);icon(a,i);el(a,'span',t+': '+r.evidence)}
// Which engine is at work, where, and how far into its limits. Only real counts.
function agentGuard(){guardInto($('agentguard'),agentUI.live);guardInto($('chatguard'),agentUI.live?.turn?agentUI.live:null)}
function guardInto(box,v){
 let g=v?.guard,at=g?.where?'in '+g.where:'there',on=!!v&&AWAY.includes(v.mode);box.hidden=!on;if(!on){box.replaceChildren();box.dataset.is='';return}
 let says=!v.paused?(g?g.engine+(g.where?' · '+g.where:'')+' · '+g.used+' of at most '+g.of+' actions':'No app or site is in use yet'):(v.byhand?'Paused, because you used '+(g?.where||'the window')+' yourself.':'Paused. You can work '+at+' yourself.')+' Nothing is done until you press Continue. Then the agent goes on '+at+' and asks again.',is=v.paused?'paused':'on'
 // Only the words change while it runs: a button that is replaced loses the keyboard.
 if(box.dataset.is===is){let t=box.querySelector('.grow');if(t.textContent!==says)t.textContent=says;return}
 let had=box.contains(document.activeElement);box.dataset.is=is;box.replaceChildren();icon(box,v.paused?'circle-pause':'shield-check');el(box,'span',says,'grow');let b=btn(box,v.paused?'play':'pause',v.paused?'Continue':'Pause',()=>agentTry('pause',{on:is==='on'}));icons();if(had)b.focus({preventScroll:true})
}
function agentKeep(box){
 let k=agentUI.keep;btn(box,'bookmark-plus','Keep these steps',()=>{modalStart('Keep these steps?');el(modal,'p','They can then be repeated without an AI model. You are asked about the same things again each time. Text you see here is stored on this Mac.');let l=el(modal,'ol','','keptsteps');for(let s of k.steps)el(l,'li',s);let i=el(modal,'input');i.placeholder='Name';i.maxLength=80;i.setAttribute('aria-label','Name for these steps');let r=el(modal,'div','','row acts');btn(r,'check','Keep',async()=>{let v=await agentTry('keep',{run:k.run,name:i.value});if(v){modal.close();agentTake(v)}}).className='primary';btn(r,'x','Cancel',()=>modal.close());icons();i.focus()})
}
function agentRepeats(log){
 if(!agentUI.repeats.length)return;let d=el(log,'details','','agentsteps repeats');d.open=!agentUI.runs.length;el(d,'summary','Kept steps · '+agentUI.repeats.length)
 for(let r of agentUI.repeats){let a=el(d,'div','','row');let t=el(a,'div','','grow');el(t,'b',r.name);el(t,'small',r.mode+' · '+r.steps.length+' steps · works without an AI model');btn(a,'play','Repeat',async()=>{let v=await agentTry('repeat',{kept:r.id});if(v)agentTake(v)}).disabled=!!agentUI.live;btn(a,'trash-2','',()=>confirmBox('Delete “'+r.name+'”?','The kept steps are erased.','Delete',async()=>{let v=await agentTry('drop',{kept:r.id});if(v)agentTake(v)}),'Delete kept steps')}
}
function diffInto(box,text){for(let l of text.split('\n'))el(box,'div',l||' ',l.startsWith('@@')?'hunk':l[0]==='+'?'add':l[0]==='-'?'del':'')}
// The steps as a list. One that did not change stays as it is, with the keyboard in it and open if it was opened.
function agentSteps(box,steps,over){
 let l=box.querySelector(':scope>.steplist');if(!l){l=el(box,'div','','steplist');l.setAttribute('role','list');l.setAttribute('aria-label','Steps of the agent')}
 steps.forEach((s,i)=>{let key=JSON.stringify([s,!over&&agentUI.live?.waiting?.step===s.n,!over&&s.state==='working'&&agentUI.live?.paused]),was=l.children[i];if(was?.dataset.key===key)return
  let n=document.createElement('div');n.setAttribute('role','listitem');n.dataset.key=key;agentStep(n,s,over);let d=n.querySelector('details.agentstep');if(was){d.open||=was.querySelector('details.agentstep').open;let had=was.contains(document.activeElement);was.replaceWith(n);if(had)d.firstChild.focus({preventScroll:true})}else l.append(n)})
 while(l.children.length>steps.length)l.lastChild.remove()
}
// What the owner decides about, with every invisible character written out: some make a text show in another order than it is, others hide a part. As clear() in agent.py.
const clearText=s=>s.replace(/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\u034f\u115f\u1160\u2800\u3164\uffa0\u{e0100}-\u{e01ef}]|(?<!\p{Extended_Pictographic})[\ufe0e\ufe0f]|[\ufe00-\ufe0d]/gu,c=>c==='\n'||c==='\t'?c:'\\u'+c.codePointAt(0).toString(16).padStart(4,'0'))
// ---- every question of the app has this form: our own words, then each name or address from outside in a field of its own, then the text it is about.
// One line. A long gap is counted, so that nothing stands far behind it unseen.
function askedLine(d,text){for(let t of text.split(/([^\S\n]{40,})/))if(t)/^[^\S\n]{40,}$/.test(t)?el(d,'i',t.length+' spaces','gap'):d.append(t)}
// The text a question is about. More than three empty lines in a row are drawn together and counted; diff: each line begins with its sign.
function askedText(parent,text,name,diff){
 let box=el(parent,'div','','asked'+(diff?' diff':'')),lines=clearText(text).split('\n'),sign=l=>diff?l[0]||' ':'';box.tabIndex=0;box.setAttribute('role','group');box.setAttribute('aria-label',name)
 for(let i=0;i<lines.length;i++){
  let l=lines[i],n=i;while(n<lines.length&&sign(lines[n])===sign(l)&&!lines[n].slice(+!!diff).trim())n++
  let d=el(box,'div','',!diff?'':l.startsWith('@@')?'hunk':l[0]==='+'?'add':l[0]==='-'?'del':'');if(n-i>3){d.append(sign(l));el(d,'i',n-i+' empty lines','gap');i=n-1}else if(l)askedLine(d,l);else d.append(' ')
 }
 return box
}
// Names and addresses from outside. None of them can end our sentence or begin a new one.
function askedFacts(parent,facts){
 facts=facts.filter(f=>f[1]);if(!facts.length)return;let box=el(parent,'div','','facts')
 for(let [what,text] of facts){let f=el(box,'div','','fact');el(f,'small',clearText(String(what)));askedLine(el(f,'span'),clearText(String(text)).replace(/\n/g,'\\n').replace(/\t/g,'\\t'))}
}
// Yes waits until the end of every text was in sight, or all of it is shown. The words say so, whatever macOS does with scroll bars. change(ready) switches the buttons.
function askedGate(parent,boxes,change){
 let seen=new Set(),line=el(parent,'div','','askedmore'),words=el(line,'span'),was=null,shut=b=>b.closest('details:not([open])')
 let all=btn(line,'unfold-vertical','Show all of it',()=>{for(let b of boxes){b.style.maxHeight='none';let d=shut(b);if(d)d.open=true;seen.add(b)}look();boxes[0].focus()})
 function look(){
  let below=0,open=boxes.filter(b=>{
   if(seen.has(b))return false;let hidden=shut(b);if(!hidden&&b.clientHeight&&b.scrollTop+b.clientHeight>=b.scrollHeight-4){seen.add(b);return false}
   let end=b.scrollTop+b.clientHeight;below+=hidden?b.children.length:[...b.children].filter(l=>l.offsetTop+l.offsetHeight>end+4).length;return true})
  line.hidden=!open.length;let t=open.length?(below===1?'1 more line':below.toLocaleString()+' more lines')+(open.some(shut)?' in the closed parts or below':', scroll to see '+(below===1?'it':'them'))+'. You can agree when you have seen the end.':'';if(words.textContent!==t)words.textContent=t
  if(was!==!open.length){if(was===false)announceText('Everything was shown. You can answer now.');was=!open.length;change(was)}
 }
 let size=new ResizeObserver(look);for(let b of boxes){b.onscroll=look;size.observe(b);b.closest('details')?.addEventListener('toggle',look)}look()
}
function agentStep(box,s,over){
 s={...s,title:clearText(s.title||''),target:clearText(s.target||'')}
 let never=s.undone||s.unused||s.receipt?.state==='canceled'
 if(s.said)el(box,'p',s.said,'agentsaid');let [n,did,doing]=s.outside?['plug','Used '+s.outside+':','Using '+s.outside+':']:STEP[s.name]||['circle-help','Asked for '+s.name+':','Asking for '+s.name+':'],a=el(box,'details','','agentstep '+s.state),h=el(a,'summary');icon(h,never||['declined','skipped'].includes(s.state)?'ban':s.state==='failed'?'circle-alert':over&&s.state==='working'?'circle-help':n)
 if(s.title)el(h,'span',({working:over?'Under way at the end: ':agentUI.live?.paused?'On hold: ':agentUI.live?.waiting?.step===s.n?'Asks: ':'Doing: ',declined:'Declined: ',skipped:'Not run: ',failed:never?'Not done: ':'Could not finish: '}[s.state]||'')+s.title);else el(h,'span',(s.state==='working'?(over?'Under way at the end:':agentUI.live?.paused?'On hold:':agentUI.live?.waiting?.step===s.n?(s.name==='run_command'?'Wants to run':agentUI.live.waiting.kind==='step'?'Asks:':s.outside?'Wants to use '+s.outside+':':'Wants to change'):doing):s.state==='declined'?'Declined:':s.state==='skipped'?'Not run:':s.state==='failed'&&s.name!=='run_command'?(never?'Not done:':'Could not finish:'):did)+' '+(s.target==='.'?'the project folder':s.target));if(s.state==='done'&&s.name!=='run_command'&&!s.outside)el(h,'small',s.detail)
 if(s.diff){let d=el(a,'div','','difftext');diffInto(d,s.diff)}else{if(s.sent){el(a,'small','Sent');el(a,'pre',s.sent);el(a,'small','Came back')}if(s.detail)el(a,'pre',s.detail)}if(s.receipt)receipt(s.receipt.state==='verified'?a:box,s.receipt);else if(s.undone)receipt(box,{state:'canceled',evidence:s.detail});if(s.name==='run_command'&&s.state==='failed')a.open=true
}
function agentFiles(box,saved,run){
 if(!saved.length)return;let a=el(box,'div','','agentfiles');el(a,'b',saved.length===1?'1 file changed':saved.length+' files changed')
 for(let [p,existed,undone] of saved)btn(a,undone?'undo-2':existed?'file-pen-line':'file-plus',p+(undone?' · undone':''),()=>openFile(p)).disabled=undone&&!existed
 if(run&&saved.some(s=>!s[2]))btn(a,'undo-2','Undo these changes',()=>confirmBox('Undo this task’s changes?','Edited files return to how they were before the task. New files go to the Trash. Files you changed since then are left alone. Changes made by commands are not covered.','Undo changes',async()=>{if(unsaved().some(t=>saved.some(s=>s[0]===t.path)))return message('Save or close those files first','OK',()=>{});let v=await agentTry('undo',{run});if(!v)return;agentTake(v);await recheck();refreshAll();message(v.kept.length?'Undone, except files changed since: '+v.kept.join(', '):'Changes undone',v.kept.length?'OK':null,()=>{})}))
}
// What DENBOX recorded, under the report. The words come from agent.py (noted); what the model named itself, such as a command, stands apart from
// them in the part that opens. The report has its own name above it, so the same words written by the model are still seen and heard as the model's.
const NOTED=['Recorded by DENBOX AI, not written by the AI model:','The imported file says that DENBOX AI recorded this:'],CLAIM='The AI model wrote:',NO_RECORD=[{text:'The record of the steps is missing, so it is not known what was done',names:[]}]
function agentReport(box,reply,facts,own,imported){
 if(own){let c=document.createElement('small');c.className='reportby';c.textContent=CLAIM;reply.before(c);reply.setAttribute('role','group');reply.setAttribute('aria-label','Report written by the AI model')}
 let head=NOTED[+!!imported],a=document.createElement('section');reply.after(a);a.className='recorded';a.setAttribute('role','group');a.setAttribute('aria-label',head.slice(0,-1));let h=el(a,'div');icon(h,'clipboard-list');el(h,'b',head)
 el(a,'p',(facts||NO_RECORD).map(f=>f.text).join('. ')+'.');let named=(facts||[]).filter(f=>f.names.length);if(!named.length)return
 let d=el(a,'details');el(d,'summary','Files, commands and steps');for(let f of named){el(d,'small',f.text);for(let [n,note] of f.names){let l=el(d,'div');el(l,'code',n);if(note)el(l,'span',' '+note)}}
}
// To copy, save or read aloud: the record first, because then everything after CLAIM is the model's, whatever it says.
const recordFirst=(report,facts,imported)=>[NOTED[+!!imported],...(facts||NO_RECORD).map(f=>'- '+f.text+(f.names.length?': '+f.names.slice(0,20).map(([n,note])=>'“'+n+'”'+(note?' ('+note+')':'')).join(', '):''))].join('\n')+'\n\n'+CLAIM+'\n\n'+report
function agentTold(b,kind,stats){let v=stats?JSON.parse(stats):{};return kind==='agent'||v.imported&&v.noted?recordFirst(b,v.noted,v.imported):b}
function agentApproval(box,w){
 let boxes=[],answered=false,yes=[],asks=(t,name,diff)=>boxes.push(askedText(a,t,name,diff))
 w=Object.fromEntries(Object.entries(w).map(([k,v])=>[k,typeof v==='string'&&['title','note','yes','always'].includes(k)?clearText(v):v]))
 let a=el(box,'div','','approval');a.setAttribute('role','group');a.setAttribute('aria-label','The agent asks')
 if(w.kind==='command'){el(a,'b','Run this command?');asks(w.command,'The command');if(w.again)el(a,'small','This command was started before and nobody knows how it ended. Look at the files it works on before you allow it again.','warn');el(a,'small','Runs in the project folder with no network. It cannot read the rest of your home folder, except a few folders of programming tools; other disks, shared and temporary folders and some files with keys in the project can be read. Undo does not cover files it changes.')}
 else if(w.kind==='tool'){el(a,'b','Use this tool?');askedFacts(a,[['Tool',w.tool],['From',w.label],['Sends to',w.where],['It describes itself as',w.about]]);asks(w.sent,'What is sent');if(w.again)el(a,'small','DENBOX sent something to this tool before and got no answer, so it may have been done already. Check there before you allow it again.','warn');el(a,'small','This is everything that will be sent. Undo does not cover what the tool does.')}
 else if(w.kind==='step'){el(a,'b',w.title);askedFacts(a,w.facts||[]);if(w.picture){let i=el(a,'img','','aimed');i.src=w.picture;i.alt='Part of the window, with a red ring around the place that would be pressed'}if(w.sent)asks(w.sent,'What is sent');if(w.note)el(a,'small',w.note);el(a,'small','If you decline without saying what to change, this is not asked again in this task.')}
 else{el(a,'b',w.new?'Create this file?':'Change this file?');askedFacts(a,[['File',w.path]]);asks(w.diff,'The change',true)}
 let note=el(a,'input');note.placeholder=w.kind==='step'?'What should change? (optional)':'If you decline, say why (optional)';note.setAttribute('aria-label','Reason for declining')
 const reply=(ok,always)=>{if(answered)return;answered=true;if(a.contains(document.activeElement)){a.tabIndex=-1;a.focus({preventScroll:true})}for(let b of a.querySelectorAll('button'))b.disabled=true;askAgent('decide',{ask:w.ask,ok,always,typed:typedHere(note),note:note.value})}
 let gate=el(a,'div'),r=el(a,'div','','row');yes[0]=btn(r,'check',w.kind==='command'?'Run once':w.kind==='tool'?'Use once':w.kind==='step'?w.yes:'Apply',()=>reply(true,false));yes[0].className='primary';btn(r,'x','Decline',()=>reply(false,false));if(w.kind==='step'?w.always:w.kind!=='edit'){yes[1]=btn(a,'repeat',w.kind==='step'?w.always:w.kind==='tool'?'Allow this tool for the rest of this task, whatever it sends':'Allow this exact command for the rest of this task',()=>reply(true,true));yes[1].className='always'}
 if(boxes.length)askedGate(gate,boxes,ready=>{for(let b of yes)b.disabled=!ready||answered});else gate.remove()
}
function drawAgent(){
 let log=$('agentlog'),live=!!$('agentlive')?.contains(document.activeElement),had=log.contains(document.activeElement),back=keepFocus(log),stick=log.scrollTop+log.clientHeight>=log.scrollHeight-40||!log.children.length;log.replaceChildren();agentBar();agentRepeats(log)
 if(!agentUI.runs.length&&!agentUI.live){let a=el(log,'div','','welcome');el(a,'h1','Agent');el(a,'p',dev.folder?'Give it a task in this project. The AI model does the work. You choose how much it may do, and every command waits for your approval.':'Open a folder to work on a project. Browse and Computer work without one.');icons();if(had)$('agenttask').focus({preventScroll:true});return}
 for(let r of agentUI.runs){let box=el(log,'section','','agentrun');box.dataset.key='run'+r.id;el(box,'div',r.task,'bubble');if(r.steps.length){let d=el(box,'details','','agentsteps');el(d,'summary',r.mode+' · '+r.steps.length+(r.steps.length===1?' step':' steps')+({stopped:' · stopped',failed:' · failed',interrupted:' · interrupted'}[r.state]||''));agentSteps(d,r.steps,true)}let said=el(box,'div','','assistant');renderText(said,r.answer);agentReport(box,said,r.noted,r.state==='done'&&!r.task.startsWith('Repeat “'));agentFiles(box,r.saved,r.id);let t=el(box,'div','','tools');if(agentUI.keep?.run===r.id)agentKeep(t);btn(t,'copy','',()=>post('copy',{text:recordFirst(r.answer,r.noted)}),'Copy result');btn(t,'redo-2','',()=>{$('agenttask').value=r.task;$('agenttask').focus()},'Use this task again');btn(t,'trash-2','',()=>confirmBox('Remove this task from the list?','Its record and its undo copies are erased. Your project files stay as they are.','Remove',async()=>{let v=await agentTry('forget',{run:r.id});if(v)agentTake(v)}),'Remove from list')}
 if(agentUI.live)el(log,'section','','agentrun').id='agentlive';drawLive();icons()
 // The keyboard was in the task that runs: it goes on there, or to the report when the task has ended.
 if(live){let t=agentUI.live?$('agentlive').querySelector('.liveend')?.lastChild:log.querySelector('.agentrun:last-child>.assistant');if(t){t.tabIndex=-1;t.focus({preventScroll:true})}}else back()
 if(stick)log.scrollTop=log.scrollHeight
}
// Said once by a screen reader, wherever the keyboard is: a question, a pause and going on. The steps are read in the list.
let agentSaid=''
function agentSay(){
 let v=agentUI.live,far=v&&AWAY.includes(v.mode),w=v?.waiting,now=!v?'':w?'ask'+w.ask:v.paused?'paused':'on';if(now===agentSaid)return;let was=agentSaid;agentSaid=now
 if(v?.mode==='Chat'&&$('agentchat')?.parentElement.id==='t'+v.turn)return   // a message says it itself (chatLive in turn.js)
 if(w)announceText('The agent asks: '+(w.title||{command:'Run this command?',tool:'Use this tool? '+w.tool+', from '+w.label}[w.kind]||(w.new?'Create this file? ':'Change this file? ')+w.path)+(w.facts||[]).map(f=>' '+f.join(': ')+'.').join(''));else if(far&&v.paused)announceText((v.byhand?'You used the window yourself. ':'')+'The agent is paused.');else if(far&&was==='paused')announceText('The agent goes on.')
}
function drawLive(){agentGuard();agentSay();liveInto($('agentlive'),$('agentlog'));chatLive();agentBar()}
function liveInto(box,log){
 let v=agentUI.live;if(!box||!v)return;let mine=log.id==='chat',stick=mine?followLatest:log.scrollTop+log.clientHeight>=log.scrollHeight-60,open=box.querySelector('.approval');if(open&&v.waiting&&+box.dataset.asked===v.waiting.ask)return
 // The keyboard goes with the task only if it was in its question or on its line of status already.
 let end=box.querySelector(':scope>.liveend'),with_=!!end?.contains(document.activeElement);box.dataset.asked=v.waiting?.ask||0
 if(!end){box.replaceChildren();if(v.task&&box.id!=='agentchat')el(box,'div',v.task,'bubble');if(v.folder&&v.folder!==dev.folder?.path)el(box,'p','Working in '+v.folder,'muted');agentSteps(box,v.steps);end=el(box,'div','','liveend')}else agentSteps(box,v.steps)
 // While nothing is asked only the words change: a line that is made anew takes the keyboard and VoiceOver with it each time.
 let line=v.waiting?null:end.querySelector(':scope>.agentnow'),said=line&&end.querySelector(':scope>.agentsaid'),now=v.paused?'Paused':v.status+'…'
 if(line){if(!v.stream)said?.remove();else{if(!said){said=document.createElement('p');said.className='agentsaid';line.before(said)}if(said.textContent!==v.stream)said.textContent=v.stream}if(line.textContent!==now)line.textContent=now;if(stick)log.scrollTop=log.scrollHeight;return}
 end.replaceChildren();if(v.stream&&!v.waiting)el(end,'p',v.stream,'agentsaid');if(v.waiting)agentApproval(end,v.waiting);else el(end,'p',now,'muted agentnow');if(with_){let t=end.lastChild;t.tabIndex=-1;t.focus({preventScroll:true})}icons();if(stick||v.waiting&&!mine)log.scrollTop=log.scrollHeight   // whoever reads further up in the chat stays there (turnBelow in turn.js)
}
// ---- a task that is started in a chat: one message only, chosen by the owner each time
let agentFor=''
const AGENT_FOR={Computer:['app-window','Task for the agent in Mac apps','What should it do in an app?','It asks before each app, press and text.'],Browse:['globe','Task for the agent on the web','What should it do on the web?','It uses its own browser window and asks before each new site, typing and buttons.']},CHAT_HINT=$('q').placeholder
function pickAgent(mode){
 if(mode&&busy)return message('Finish or stop the current task first');if(mode&&editing)return message('Finish or cancel the edit first')
 if(mode)pickSkill('');agentFor=mode;routeShow();setupBar();let a=$('agentfor');a.hidden=!mode;a.replaceChildren();$('q').placeholder=mode?AGENT_FOR[mode][2]:CHAT_HINT;$('agentuse').setAttribute('aria-pressed',!!mode);if(!mode)return
 icon(a,AGENT_FOR[mode][0]);let t=el(a,'span');el(t,'b',AGENT_FOR[mode][1]+'. ');t.append(AGENT_FOR[mode][3]);let r=route?.coding,note=r?.why||r?.outside?r.name+' cannot do this now: '+(r.why||r.outside):farNote(r);if(note)el(t,'span',' '+note,'farnote');if(r?.unproven&&!r.why)controlTest(a,r.key,()=>agentLoad().then(()=>agentFor&&pickAgent(agentFor)));btn(a,'x','Remove',()=>{pickAgent('');$('q').focus()});icons();$('q').focus()
}
function agentMenu(e){menu(e,[['message-square','Normal message',()=>{pickAgent('');$('q').focus()}],['app-window','Task in Mac apps',()=>pickAgent('Computer')],['globe','Task on the web',()=>pickAgent('Browse')],...(agentUI.repeats.length?['-',...agentUI.repeats.map(r=>['play','Repeat “'+r.name+'”, no AI model needed',()=>agentStart('repeat',{kept:r.id})])]:[])])}
// A task with a “not” in it that the app could not place: it begins only with this button. Closing the question is a no; the text stays where it was written.
const askedStart=(why,task)=>new Promise(ok=>{let yes=false;modalStart('Start this task?');el(modal,'p',why);el(modal,'blockquote',task);command('play','Start it as written',()=>{yes=true;ok(true)});command('x','Do not start',()=>{}).focus();icons();modal.addEventListener('close',()=>setTimeout(()=>yes||ok(false)),{once:true})})
async function agentStart(op,args){
 if(busy||submitting)return message('Finish or stop the current task first');submitting=true;composer();let room=current
 try{let all={...args,...(op==='start'&&route?.coding.key?{shown:route.coding.key}:{}),room},v=await askAgent(op,all);if(v?.asks){if(!await askedStart(v.asks,args.task))return false;v=await askAgent(op,{...all,sure:true})}agentTake(v);return true}catch(e){failure(e);hubRefresh().catch(()=>{});return false}finally{submitting=false;composer()}
}
async function agentSend(){
 if(staged.length)return message('The agent cannot use attached files. Remove them, or send this as a normal message.')
 let text=q.value.trim(),mode=agentFor;if(text&&await workModel(false))return
 if(await agentStart('start',{task:text,typed:typedHere(q),mode,think:prefs.depth==='Deep'})){clearTimeout(draftTimer);draftSave=null;pickAgent('');if(q.value.trim()===text){q.value='';q.style.height='auto'}composer()}
}
function chatLive(){let box=$('agentchat'),v=agentUI.live;if(!box||!v?.turn||box.parentElement.id!=='t'+v.turn)return;liveInto(box,$('chat'));$('statusText').textContent=v.paused?'Paused':v.status}
function chatKeep(){let k=agentUI.keep;for(let a of document.querySelectorAll('#thread .tools[data-run]'))if(k&&+a.dataset.run===k.run&&!a.querySelector('.keepsteps')){agentKeep(a);a.lastChild.classList.add('keepsteps');icons()}else if(!k||+a.dataset.run!==k.run)a.querySelector('.keepsteps')?.remove()}
// What the agent did for a message. Fetched when it is opened.
function agentTurn(section,answer,stats){
 if(answer===null||!stats)return;let info=JSON.parse(stats);if(!info.state)return
 let d=el(section,'details','','agentsteps');el(d,'summary',(info.mode==='Browse'?'On the web':'In Mac apps')+' · '+info.steps+(info.steps===1?' step':' steps')+({stopped:' · stopped',failed:' · failed',interrupted:' · interrupted'}[info.state]||''))
 d.ontoggle=async()=>{if(!d.open||d.dataset.done)return;d.dataset.done=1;let r=await agentTry('run',{run:info.run});if(!r)return void el(d,'p','The steps were removed in the Agent panel.','muted');agentSteps(d,r.steps,true);icons()}
}
// What scrolls inside an opened step or made file is reached with the keyboard too.
document.addEventListener('toggle',e=>{let d=e.target;if(!d.open||!d.matches('.agentstep,.workresult>details'))return;for(let p of d.querySelectorAll('pre'))if(p.scrollHeight>p.clientHeight+1){p.tabIndex=0;p.setAttribute('role','group');p.setAttribute('aria-label',(d.matches('.agentstep')?'Text of this step':'Text of '+d.querySelector('summary b').textContent)+', scrolls')}},true)
function agentData(v){
 if(v.done){let was=agentUI.live;if(was?.guided)compDone(v.done,v.met);agentUI.live=null;agentGuard();agentSay();agentLoad().then(r=>{let run=r?.runs.find(x=>x.id===v.done);if(run&&was&&!was.turn)announceText({stopped:'The task was stopped.',failed:'The task has failed.',interrupted:'The task was interrupted.'}[run.state]||'The task is finished.')});if(v.changed||dev.on){recheck();refreshAll()}return}
 if(!v.live)return;let fresh=!agentUI.live;v.live.task=agentUI.live?.task||agentUI.task;let steps=agentUI.live?.steps.length;agentUI.live=v.live;if(fresh)drawAgent();else drawLive();if(steps!==v.live.steps.length&&v.live.saved.length)recheck()
}
$('agentgo').onclick=async()=>{if(agentUI.live)return agentTry('stop');let box=$('agenttask'),task=box.value.trim();if(!task)return;if(task.length>12000)return message('This task is '+task.length.toLocaleString()+' characters long. Shorten it to 12,000, or put the text into a file of the folder.');if(!dev.folder&&!AWAY.includes(agentUI.mode))return message('Open a folder first');if(['Edit','Agent'].includes(agentUI.mode)&&!dev.folder.trusted)return trustBox(()=>$('agentgo').click());agentUI.task=task;let v=await agentTry('start',{task,mode:agentUI.mode,shown:agentRoute()?.key||'',think:prefs.depth==='Deep'});if(v){box.value='';agentTake(v);if(agentUI.live)agentUI.live.task=task;drawAgent()}}
$('agenttask').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&(e.metaKey||prefs.send!=='Command Enter')){e.preventDefault();if(!agentUI.live)$('agentgo').click()}}
post('load')
askAgent('view').then(agentTake,()=>{})
