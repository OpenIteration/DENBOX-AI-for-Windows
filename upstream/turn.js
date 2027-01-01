// Ordinary messages that need something current (turnroom.py). They stay one message with one answer: what is being looked at, a question or Stop stand in that message, and the finished
// answer looks like any other, with a small number at each sentence for the page it stands on. This file goes around functions of agent.js, like work.js.
const turnInfo=stats=>{try{let v=JSON.parse(stats);return v.mode==='Chat'?v:null}catch{return null}}
const TURN_PHASE={planning:'Thinking',observing:'Looking',waiting:'Asking you',awaiting:'Waiting for you',verifying:'Checking the answer'}
const turnHost=u=>{try{return new URL(u).host.replace(/^www\./,'')}catch{return ''}}
AWAY.push('Chat')
// ---- while it works
function turnPlan(box,plan){
 let list=box.querySelector(':scope>.turnplan');if(!plan.length)return void list?.remove()
 if(!list){list=document.createElement('ol');list.className='turnplan';list.setAttribute('aria-label','What I will do');box.prepend(list)}
 let key=JSON.stringify(plan);if(list.dataset.key===key)return;list.dataset.key=key;list.replaceChildren();for(let p of plan)el(list,'li',p)
}
function turnFound(box,found){
 let list=box.querySelector(':scope>.turnfound');if(!found.length)return void list?.remove()
 if(!list){list=document.createElement('ul');list.className='turnfound';list.setAttribute('aria-label','Found so far');box.prepend(list)}
 let key=JSON.stringify(found);if(list.dataset.key===key)return;list.dataset.key=key;let back=keepFocus(list);list.replaceChildren()
 for(let f of found){let li=el(list,'li');el(li,'b',f.what==='other'?f.value:(f.name?f.name+': ':'')+f.value);el(li,'small',' '+(f.url?turnHost(f.url)||f.title:f.title)+', '+f.at);if(f.url)btn(li,'eye','',()=>agentTry('turnshow',{id:f.id}),'Show this page: '+f.title).className='ghost'}
 back();icons()
}
function turnAsk(end,w){
 let key=JSON.stringify(w),kept=turnAsk.kept;if(kept?.key===key&&!kept.over()&&!kept.a.isConnected)return void (end.append(kept.a),kept.a.turnLook?.())   // the chat was drawn anew: the same question, with what has been typed into it
 let a=el(end,'div','','approval turnask');a.setAttribute('role','group');a.setAttribute('aria-label',w.kind==='chatline'?'No connection':'DENBOX asks');let done=false;turnAsk.kept={key,a,over:()=>done}
 const reply=(ok,always,note='')=>{if(done)return;done=true;if(a.closest('#chat'))followLatest=true;if(a.contains(document.activeElement)){a.tabIndex=-1;a.focus({preventScroll:true})}for(let b of a.querySelectorAll('button'))b.disabled=true;askAgent('decide',{ask:w.ask,ok,always,note})}
 if(w.kind==='chatline'){let h=el(a,'b');icon(h,'wifi-off');h.append(' '+w.title);if(w.note)el(a,'small',w.note);let r=el(a,'div','','row');btn(r,'message-square','Answer without the internet',()=>reply(true,false,'offline'));return}
 el(a,'b',w.title);let column=a.closest('main');if(column)column.scrollTop=0   // in a very low window the whole column scrolls (flow.css)
 if(w.kind==='chatweb'){let t=el(a,'div',w.sent,'turnsent');t.setAttribute('aria-label','What is sent');if(w.note)el(a,'small',w.note);let own;if(w.wish){let l=el(a,'label','','turnwish');el(l,'small',w.wish.line);own=el(l,'textarea');own.value=w.wish.text;own.maxLength=400;own.rows=Math.min(4,Math.ceil(w.wish.text.length/48)||1);own.setAttribute('aria-label',w.wish.line+' – change it here')}
  let r=el(a,'div','','row');btn(r,'check',w.yes,()=>own&&own.value.trim()&&own.value.trim()!==w.wish.text?reply(true,false,'change:'+own.value.trim()):reply(true,false)).className='primary';btn(r,'x',w.no,()=>reply(false,false));if(w.always){let b=btn(a,'repeat',w.always,()=>reply(true,true));b.className='always'}return}
 if(w.kind==='chattab')return turnTab(a,w,reply)
 if(w.kind==='chatorder')return turnOrder(a,w,reply)
 if(w.kind==='chatform')return turnForm(a,w,reply)
 if(w.kind==='chatsend')return turnSend(a,w,reply)
 if(w.kind==='chatyours'){el(a,'small',w.note);let r=el(a,'div','','row');btn(r,'check',w.yes,()=>reply(true,false)).className='primary';btn(r,'x',w.no,()=>reply(false,false));return}
 if(w.note)el(a,'small',w.note);let r=el(a,'div','','row');for(let c of w.choices||[])btn(r,'check',c,()=>reply(true,false,c))
 let line=el(a,'div','','row'),i=el(line,'input');i.placeholder='Your answer';i.maxLength=600;i.setAttribute('aria-label',w.title);let go=()=>{if(i.value.trim())reply(true,false,i.value.trim())};btn(line,'arrow-up','Answer',go).className='primary';i.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();go()}};btn(line,'x','Skip',()=>reply(false,false))
}
// ---- a form on a page (webforms.py): the draft, where each answer comes from, and one more look before it is sent
const TURN_FROM={said:'from your message',saved:'from your Secure Folder',found:'from what I looked up',page:'was there already',guess:'my guess, please check',you:'from you'}
const TURN_ONLY={secret:'Only you fill this in, on the page itself.',file:'Only you choose a file, on the page itself.',consent:'Yours to decide.',identity:'Only you can say this.'}
let turnIds=0   // a question can be drawn in two places at a time
let turnTyped={}   // what was typed into the draft of a form that is still open: after a pause the same draft is asked about once more
function turnForm(a,w,reply){
 let same=w.host+' '+w.fields.map(f=>f.id+f.label).join('|');if(turnTyped.same!==same)turnTyped={same,v:{}};let typed=turnTyped.v,send=reply;reply=(...x)=>{turnTyped={};send(...x)}
 a.classList.add('turnform');if(w.note){let n=el(a,'p',w.note,'turnnote');n.setAttribute('role','status')}el(a,'small','For '+w.host+'. Nothing has been typed there or sent yet.');if(w.fields.some(f=>f.origin==='page'))a.lastChild.textContent='For '+w.host+'. Nothing has been sent yet.'
 let list=el(a,'div','','turnfields'),take={},group=''
 for(let f of w.fields){
  if(f.group&&f.group!==group&&f.kind!=='choice')el(list,'b',f.group);group=f.group
  let r=el(list,'div','','turnfield'),id='tf'+ ++turnIds,only=f.role==='secret'||f.role==='file',tick=f.kind==='tick box',i
  let l=el(r,'label',f.label+(f.required?' (needed)':''));l.htmlFor=id
  if(only){el(r,'small',TURN_ONLY[f.role]);continue}
  if(f.options?.length){i=el(r,'select');i.add(new Option(f.required?'Choose':'No answer',''));for(let o of f.options)i.add(new Option(o,o));i.value=f.options.includes(f.value)?f.value:''}
  else if(tick){i=el(r,'input');i.type='checkbox';i.checked=f.value==='on';r.prepend(i);r.classList.add('tick')}
  else{i=el(r,f.long?'textarea':'input');i.value=f.value;if(f.max)i.maxLength=f.max;if(f.long)i.rows=3}
  if(f.id in typed){if(tick)i.checked=typed[f.id]==='on';else i.value=typed[f.id]}
  i.id=id;i.dataset.form=f.id;take[f.id]=()=>tick?(i.checked?'on':'off'):i.value
  let s=el(r,'small',f.why||(f.id in typed?TURN_FROM.you:f.value&&f.origin?TURN_FROM[f.origin]:TURN_ONLY[f.role]||(f.required?'I do not know this.':'')));s.id=id+'s';i.setAttribute('aria-describedby',s.id);if(f.why||f.required&&!f.value&&!tick||f.origin==='guess')s.className='turnopen';if(f.why)i.setAttribute('aria-invalid','true')
  i.addEventListener('input',()=>{typed[f.id]=take[f.id]();if(!f.why&&!tick)s.textContent=TURN_FROM.you;s.className='';i.removeAttribute('aria-invalid')})
 }
 let keep=null;if(w.keeps){let l=el(a,'label','','tick');keep=el(l,'input');keep.type='checkbox';l.append(' Keep my details in the Secure Folder for next time')}
 el(a,'small','When you go on, the answers are typed into the page. From then on '+w.host+' can see them. Before anything is sent I ask you again.')
 let r=el(a,'div','','row');btn(r,'pencil-line','Fill in the page',()=>reply(true,false,JSON.stringify({values:Object.fromEntries(Object.entries(take).map(([k,v])=>[k,v()])),keep:!!keep?.checked}))).className='primary';btn(r,'x','Do not fill it in',()=>reply(false,false))
 let first=list.querySelector('[aria-invalid],.turnopen');if(first)first.closest('.turnfield').scrollIntoView?.({block:'nearest'})
}
// A yes counts for what has been in sight. With large text or in a small window rows can stand above or below the view: then the first press shows them instead.
function turnSeen(a,what){
 let left=null,look=()=>{
  if(!a.isConnected)return stop();left??=new Set(a.querySelectorAll('.turnreview>*,.turnopen'))   // the rows and the warnings
  for(let r of left){let b=r.getBoundingClientRect(),top=0,end=innerHeight;for(let p=r.parentElement;p&&p!==document.body;p=p.parentElement)if(getComputedStyle(p).overflowY!=='visible'){let c=p.getBoundingClientRect();top=Math.max(top,c.top);end=Math.min(end,c.bottom)}
   if(Math.min(b.bottom,end)-Math.max(b.top,top)>=Math.min(b.height,Math.max(14,(end-top)*.6))-1)left.delete(r)}
 },stop=()=>{removeEventListener('scroll',look,true);removeEventListener('resize',look)}
 a.turnLook=()=>{addEventListener('scroll',look,true);addEventListener('resize',look);setTimeout(look)};a.turnLook()   // once the card stands in its place; again if the chat was drawn anew around it
 return ()=>{look();if(!left.size){stop();return true}let m=a.closest('main');if(m)m.scrollTop=0;[...left][0].scrollIntoView({block:'start'});look();message(left.size?'Read '+what+' to the end first. Make the window larger or the text smaller if there is no room for it.':'A part of '+what+' was out of sight. It is shown now: read it, then press again.');return false}
}
function turnSend(a,w,reply){
 a.classList.add('turnform');let d=el(a,'dl','','turnreview');for(let [k,v] of w.fields){el(d,'dt',k);el(d,'dd',v)}let seen=turnSeen(a,'what is sent');if(!w.fields.length)el(a,'small','Nothing is filled in.')
 if(w.empty.length)el(a,'small','Still empty, though the page needs it: '+w.empty.join(', '),'turnopen')
 el(a,'small',w.note);let r=el(a,'div','','row');btn(r,'send','Press “'+w.yes+'”',()=>seen()&&reply(true,false)).className='primary';btn(r,'pencil-line','Change something',()=>reply(true,false,'change'));btn(r,'x','Do not send',()=>reply(false,false))
}
// ---- something to buy (buying.py): sharing one tab, and the one look at an order before it is paid
function turnTab(a,w,reply){
 if(w.note)el(a,'p',w.note,'turnnote');if(w.steps?.length){let l=el(a,'ol','','turnsteps');for(let s of w.steps)el(l,'li',s)}
 if(w.small)el(a,'small',w.small);let r=el(a,'div','','row');if(w.setup)btn(r,'settings-2','Set up',()=>settings('Privacy')).className='primary';if(w.address)btn(r,'external-link','Open the shop’s page',()=>agentTry('tabvisit',{}),'Open in your browser: '+w.address);for(let c of w.choices||[])btn(r,'x',c,()=>reply(true,false,c))
}
function turnOrder(a,w,reply){
 a.classList.add('turnform','turnorder');let d=el(a,'dl','','turnreview');for(let [k,v] of w.rows){el(d,'dt',k);el(d,'dd',v,k==='Total'?'total':'')}let seen=turnSeen(a,'the order')
 for(let x of w.flags||[]){let p=el(a,'p','','turnopen');icon(p,'triangle-alert');p.append(' '+x)}
 if(w.note)el(a,'small',w.note);let r=el(a,'div','','row');btn(r,w.hand?'external-link':'lock',w.yes,()=>seen()&&reply(true,false,w.digest)).className='primary';btn(r,'x',w.no||'Not now',()=>reply(false,false))
}
workAround('agentApproval',was=>(box,w)=>/^chat(web|line|ask|form|send|yours|tab|order)$/.test(w.kind)?turnAsk(box,w):was(box,w))
workAround('agentData',was=>v=>{if(v.tab)return turnShared(v.tab);if(!v.watch)return was(v);let w=v.watch,r=rows.find(r=>r[0]===w.turn);if(r)try{r[8]=JSON.stringify({...JSON.parse(r[8]||'{}'),watch:w})}catch{}let box=document.querySelector('#t'+w.turn+' .turnwatch');if(box)turnWatch(box,w,w.turn);if(v.news)announceText(v.news)})
// A question that comes while somebody reads further up does not move the view. A notice says that it is there, and leads to it.
function turnBelow(ask){
 if(turnUI.below===ask)return;turnUI.below=ask;if(ask)return noticeKeep('asks','DENBOX asks you something at the end of this chat.','Show',()=>jumpEdge(true));if(noticeKept.delete('asks'))noticeRest()
}
$('chat').addEventListener('scroll',()=>{if(turnUI.below&&followLatest)turnBelow(0)})
workAround('chatLive',was=>()=>{
 let v=agentUI.live,box=$('agentchat'),ours=box&&v?.turn&&box.parentElement.id==='t'+v.turn;if(!ours)turnUI.seen=0;if(!ours||!v.waiting)turnBelow(0);if(!ours)return
 let asked=box.dataset.asked,here=followLatest||$('chat').scrollTop===turnUI.led,first=()=>{let old=turnUI.seen===v.waiting.ask;turnUI.seen=v.waiting.ask;if(!here&&!old)turnBelow(v.waiting.ask);return here}
 if(v.mode!=='Chat'){was();if(v.waiting&&box.dataset.asked!==asked&&first())followLatest=true;return chatEnd()}
 v={...v,steps:[],stream:'',status:v.status||TURN_PHASE[v.chat?.phase]||'Thinking'};let live=agentUI.live;agentUI.live=v;box.classList.add('turnlive');try{liveInto(box,$('chat'))}finally{agentUI.live=live}
 turnFound(box,v.waiting?.kind==='chatline'?[]:v.chat?.found||[]);turnPlan(box,v.waiting?[]:v.chat?.plan||[]);let says=v.paused?'Paused':v.waiting?'Waiting for you':v.status;$('statusText').textContent=says;if(turnUI.said!==says){turnUI.said=says;announceText(v.waiting?v.waiting.title:says)}
 let card=box.querySelector('.approval');if(!card||box.dataset.asked===asked)return chatEnd()
 if(!first())return
 if(card.offsetHeight>$('chat').clientHeight-8){followLatest=false;card.scrollIntoView({block:'start'});chatNow();turnUI.led=$('chat').scrollTop}else followLatest=true;chatEnd()   // a question that is higher than the chat is read from its beginning. led: where DENBOX put the view itself
})
const turnUI={said:'',section:null,below:0,seen:0,led:-1}
workAround('guardInto',was=>(box,v)=>{was(box,v);if(v?.mode==='Chat'&&!v.paused){let t=box.querySelector('.grow');if(t)t.textContent='Working on your message'}})
// ---- the finished answer
workAround('agentTurn',was=>(section,answer,stats)=>{let info=turnInfo(stats);if(!info)return was(section,answer,stats);section.dataset.chat=stats})
workAround('agentReport',was=>(box,reply,facts,own,imported)=>{let info=!imported&&turnInfo(box.dataset?.chat||'');if(!info)return was(box,reply,facts,own,imported);if(info.chat)turnDraw(box,reply,info)})
workAround('agentTold',was=>(b,kind,stats)=>{let info=turnInfo(stats||'');if(!info)return was(b,kind,stats);let s=info.chat?.places||[];return b+(s.length?'\n\nSources:\n'+s.map(x=>x.n+'. '+(x.title||x.url)+(x.url?', '+x.url:'')+' (checked at '+x.at+')').join('\n'):'')})
// What is looked at again later: until when, the last look, times in which nobody looked, and its own Stop.
function turnWatch(box,w,turn){
 let on=w.state==='on'&&w.turn===turn,back=keepFocus(box);box.replaceChildren();box.dataset.is=on?w.note?'waits':'on':w.state;icon(box,on?w.note?'clock-alert':'eye':w.state==='met'?'bell-ring':'eye-off');let t=el(box,'div','','grow');el(t,'span',w.state==='on'&&!on?'This is watched in the chat it was asked in.':w.said);if(w.gap)el(t,'small',w.gap)
 if(on)btn(box,'square','Stop watching',()=>agentTry('watchstop',{turn})).className='ghost';back();icons()
}
function turnDraw(section,reply,info){
 let v=info.chat;reply.replaceChildren();reply.classList.add('turnanswer');const open=n=>{d.open=true;let row=d.querySelectorAll('li')[n-1];row?.scrollIntoView({block:'nearest'});row?.focus({preventScroll:true})}
 for(let c of v.clauses){let p=el(reply,'div','','turnclause'+(c.changed?' changed':''));renderText(p,c.text);if(!c.places.length)continue;let last=p.lastElementChild||p;for(let n of c.places){let s=v.places[n-1],b=document.createElement('button');b.type='button';b.className='turnmark';b.textContent=n;b.setAttribute('aria-label','Source '+n+': '+(s.title||s.url));b.title=(s.title||s.url)+'\n“'+(s.quotes[0]||'')+'”\nChecked at '+s.at;b.onclick=()=>open(n);last.append(b)}}
 if(info.watch){let w=document.createElement('div');w.className='turnwatch';reply.append(w);turnWatch(w,info.watch,+section.id.slice(1))}
 if(v.open.length)el(reply,'p',(v.de?'Nicht geklärt: ':'Not settled: ')+v.open.map(o=>o.replace(/\.$/,'')).join('; ')+'.','turnopen')
 let d=document.createElement('details');d.className='turnsources';if(!v.places.length&&!v.remarks.length)return;reply.after(d);let latest=v.places.map(s=>s.at).at(-1)
 el(d,'summary',v.places.length?(v.places.length===1?'1 source':v.places.length+' sources')+' · checked at '+latest:'Notes');let list=el(d,'ol')
 for(let s of v.places){let li=el(list,'li');li.tabIndex=-1;let h=el(li,'div','','row'),t=el(h,'span','','grow');el(t,'b',s.title||s.url);el(t,'small',' '+(s.url?turnHost(s.url):s.private?'stays on this Mac':'')+' · '+s.at+(s.url&&!s.rendered?' · plain text only':''));if(s.url)btn(h,'external-link','Open',()=>agentTry('turnopen',{run:info.run,n:s.n}),'Open this page in your browser: '+s.url);for(let q of s.quotes)el(li,'small','“'+q+'”','quote')}
 for(let r of v.remarks)el(d,'small',r,'quote')
}
// ---- the one tab that is shared (tabdesk.py): a line above the message box as long as it lasts, with its own Stop
function turnShared(v){
 let box=$('tabline'),on=v.state==='on'||v.state==='suspended';if(!on){box?.remove();return}
 if(!box){box=document.createElement('div');box.id='tabline';box.setAttribute('role','status');$('composerBox').before(box)}
 let back=keepFocus(box);box.replaceChildren();box.dataset.is=v.state;icon(box,'app-window');el(box,'span',v.state==='on'?'Your tab at '+v.site+' is shared with DENBOX until '+v.until+'.':v.why||'Your tab at '+v.site+' is not looked at now.','grow');box.title=box.textContent;btn(box,'square','Stop sharing',()=>agentTry('tabset',{do:'stop'})).className='ghost';back();icons()
}
async function turnBrowsers(box){
 let v;try{v=await askAgent('tabset')}catch(e){return void el(box,'p',e.message,'toolerror')}if(!box.isConnected||!v?.browsers)return;let back=keepFocus(box);box.replaceChildren();el(box,'h3','One tab of your own browser')
 el(box,'p','For a message about buying, DENBOX can look at your orders, your member price and your cart in one tab that you share. You press the DENBOX button in your browser each time. It never sees your other tabs, passwords, cookies or cards, and it never pays.')
 if(!v.browsers.length)el(box,'p','Chrome or Edge was not found here. Safari and Firefox cannot do this yet.')
 for(let b of v.browsers){let r=el(box,'div','','row');el(r,'span',b.name+(b.on?': allowed':''),'grow');btn(r,b.on?'x':'check',b.on?'Take back':'Allow '+b.name,async()=>{try{await askAgent('tabset',{do:b.on?'forbid':'allow',browser:b.id});await turnBrowsers(box);message(b.on?b.name+' cannot share a tab any more':'Now add the extension once in '+b.name)}catch(e){message(e.message)}})}
 if(v.why)el(box,'p',v.why,'toolerror')
 if(v.folder){let l=el(box,'ol','','turnsteps');for(let s of ['Open the page for extensions in your browser: chrome://extensions or edge://extensions.','Switch on “Developer mode”.','Press “Load unpacked” and choose the folder below.','Pin “DENBOX Tab”, so that its button stands beside the address bar.'])el(l,'li',s)
  let r=el(box,'div','','row');btn(r,'folder-open','Show the folder',()=>agentTry('tabset',{do:'show'}));el(r,'small',v.joined?'The extension is connected.':'The extension connects only while its window is open or a tab is shared. To see whether it is there, press the DENBOX button beside the address bar of your browser.','grow')}
 back();icons()
}
// ---- Preferences, Privacy
const turnPrivacy=PAGES.Privacy;PAGES.Privacy=()=>{turnPrivacy();let box=el(pane,'section','','linkcard turnweb');pane.insertBefore(box,pane.querySelector('.websearch'));turnSetting(box);let tab=el(pane,'section','','linkcard turnweb');box.after(tab);turnBrowsers(tab)}
SETTINGS_INDEX.Privacy+=' look up messages current prices news web ask always never share tab browser extension chrome edge shop orders member price'
async function turnSetting(box){
 let v;try{v=await askAgent('turnweb')}catch(e){return void el(box,'p',e.message,'toolerror')}if(!box.isConnected)return;let back=keepFocus(box);box.replaceChildren();el(box,'h3','Looking things up for a message')
 el(box,'p','When a message needs something current, such as a price or opening hours, the chosen AI model can look it up in a separate browser that is signed in nowhere. DENBOX asks first when a search holds words from your files, your windows or earlier messages. Known kinds of keys and long random words are not searched for.')
 let r=el(box,'div','','row');r.setAttribute('role','group');r.setAttribute('aria-label','Looking things up for a message');for(let o of ['Ask first','Always','Never']){let b=btn(r,'',o,async()=>{try{await askAgent('turnweb',{to:o});await turnSetting(box);message(o==='Never'?'Messages are answered without the web':o==='Always'?'Messages may use the web':'DENBOX asks before it uses the web')}catch(e){message(e.message)}});b.setAttribute('aria-pressed',v.now===o)}
 back()
}
