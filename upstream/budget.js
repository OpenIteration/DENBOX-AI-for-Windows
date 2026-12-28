// Memory for answers: how long a conversation the chosen model may hold, and with it how much memory it may take (budget.py). Every amount and
// every verdict comes from there. It is read again while the dialog is open, and for the button when the message box is used; never otherwise.
let memNow=null,memSent=0,memMark='',memKey,memDraw=()=>{}
const memNum=n=>n<9.95?n.toFixed(1).replace('.0',''):String(Math.round(n)),memGB=n=>memNum(n)+' GB',memNeeds=n=>n.toFixed(1)+' GB',memBytes=b=>b===null?'not known':memGB(b/2**30)
const MEM_SAY={fits:'this model fits',short:'more than is free now',over:'this model does not fit',unknown:'not known'},MEM_CHIP={short:['short',' of memory'],over:['too big','']}
// The model that answers the message in the box: the one for this message, project or task, or the usual one (routing.js).
const memRoute=()=>routeNow(),memFor=()=>memRoute()?.key||hubState?.active?.key||''
const memSees=()=>staged.filter(c=>c.kind==='image').length
const memUsual=()=>!memRoute()||memRoute().source==='app'   // no model of its own for this message, project or task
const memTotal=()=>memNow.now.total===null?'':' of '+memGB(memNow.now.total/2**30)
const memAge=()=>{let s=Math.max(0,Math.round(Date.now()/1000-memNow.now.at));return s<2?'read just now':s<90?'read '+s+' s ago':'read '+Math.round(s/60)+' min ago'}
async function memAsk(){
 if(Date.now()-memSent<15000)return;let mine=memSent=Date.now()
 try{let v=await healthAsk('budget',{key:memFor(),pictures:memSees()});if(mine===memSent)memNow=v}catch{if(mine===memSent&&memNow)memNow={...memNow,now:{memory:null,spare:null,total:memNow.now.total,pressure:null,at:Date.now()/1000}}}
 finally{if(mine===memSent)memSent=0}
 memChip();memDraw()
}
// Asks again only when something it depends on is different.
function memLook(){let mark=JSON.stringify([memFor(),memSees(),prefs['memory.tokens'],prefs.power,prefs.adaptive]);if(hubState&&mark!==memMark){let other=memFor();if(memNow&&memKey!==other)memNow=null;memKey=other;memMark=mark;memSent=0;memAsk()}else memChip()}
function memChip(){
 let b=$('memButton'),s=memNow?.steps[memNow.at];b.hidden=!s||!memNow.own||!!caseOf(current)||!!agentFor||!!memRoute()?.why;if(b.hidden)return
 let state=memNow.known?s.state:'unknown',text=memNow.known?memNeeds(s.gb):'Memory',bad=MEM_CHIP[state]
 let mark=JSON.stringify([state,text,memNow.now.total]);if(b.mark===mark)return;b.mark=mark
 b.dataset.state=state;b.replaceChildren();icon(b,bad?'triangle-alert':'memory-stick');el(b,'span',text);if(bad)el(el(b,'span','· '+bad[0],'memword'),'i',bad[1])
 b.title='Memory for answers: '+(memNow.known?'up to '+memNeeds(s.gb)+memTotal()+', '+MEM_SAY[state]:'not known for this model');b.setAttribute('aria-label',b.title);icons()
}
q.addEventListener('focus',()=>{if(memNow&&Date.now()/1000-memNow.now.at>10)memAsk()})
function memOpen(){
 modalStart('Memory for answers');const body=el(modal,'div','','membody');let at=null,shape='',said='',age=null,parts=null
 const width=(n,share)=>{let w=Math.round(Math.max(0,Math.min(1,share))*200)/2+'%';if(n.style.width!==w)n.style.width=w},say=(n,t)=>{if(n.textContent!==t)n.textContent=t}
 const usual=()=>memNow.steps.length-1
 function build(){
  body.replaceChildren();parts=null;let v=memNow,name=v.model||'The model',s=v.steps[v.at]
  if(memRoute()?.why)el(body,'p',memRoute().name+' was chosen but cannot answer now, so there is nothing to set.')
  else if(!v.model)el(body,'p','No AI model is chosen, so there is nothing to set.')
  else if(!v.own)el(body,'p',name+' does not run inside DENBOX AI, so its memory cannot be counted or limited here.')
  else if(!v.known)el(body,'p','How much memory '+name+' needs is not known. DENBOX asks for '+memNeeds(s.gb)+' of free memory before it answers. There is nothing to set.')
  else if(v.steps.length<2)el(body,'p',name+' needs up to '+memNeeds(s.gb)+' for a conversation of any length, so there is nothing to set.')
  else{
   el(body,'p','Longer conversations with '+name+' need more memory.','muted')
   let label=el(body,'label','Longest conversation'),r=el(body,'input');r.type='range';r.id='memRange';label.htmlFor='memRange';r.min=0;r.max=v.steps.length-1;r.step=1;r.value=at
   let marks=el(body,'div','','memmarks');marks.setAttribute('aria-hidden','true');v.steps.forEach((x,i)=>el(marks,'span',x.tokens?x.tokens/1024+'k':'No limit').style.left=100*i/(v.steps.length-1)+'%')
   r.oninput=()=>{at=+r.value;show()};r.onchange=()=>{at=+r.value;setPref('memory.tokens',String(memNow.steps[at].tokens));show()}
   parts={r,head:el(body,'p','','memhead'),long:el(body,'p','','memlong')}
  }
  let bar=el(body,'div','','membar');bar.setAttribute('aria-hidden','true');const used=el(bar,'i','','used'),mine=el(bar,'i','','mine')
  parts={...parts,bar,used,mine,now:el(body,'p','','memnow'),room:el(body,'p','','muted'),help:el(body,'div','','row')}
  if(v.steps.length>1&&v.own&&v.known)el(body,'p','An answer uses at most the last 8 questions and answers, so longer steps matter for files and long thinking. The oldest are left out first, but stay in the chat. Attached pictures count; videos need more. Not for legal cases, live voice or agent tasks.','muted')
  let end=el(body,'div','','row');btn(end,'box','Models',()=>{modal.close();settings('Model')});btn(end,'check','Done',()=>modal.close()).className='primary';icons()
 }
 function show(){
  let v=memNow,s=v.steps[at],total=v.now.total,known=!!s&&v.own&&v.known,p=parts
  if(p.r){
   let text='Up to '+memNeeds(s.gb)+memTotal()+', '+MEM_SAY[s.state]
   p.r.setAttribute('aria-valuetext',text.slice(6)+'. '+(s.tokens?s.tokens.toLocaleString('en-US')+' tokens':'No limit'));say(p.head,text+'.');p.head.dataset.state=s.state
   say(p.long,s.tokens?'Conversation and answer together: '+s.tokens.toLocaleString('en-US')+' tokens, about '+(Math.floor(s.tokens*.75/1000)*1000).toLocaleString('en-US')+' words.'+(at===0&&s.tokens===4096?' Answers come without long thinking first, unless you choose Deep.':''):'No limit from you: as long as DENBOX and the model allow.')
   if(said&&said!==s.state)announceText(text);said=s.state
  }
  p.bar.hidden=total===null
  if(total){let used=v.now.memory===null?0:Math.round(v.now.memory/2**29)/2*2**30;width(p.used,used/total);width(p.mine,known?s.gb*2**30/total:0);p.mine.dataset.state=known?s.state:'unknown';let from=(v.loaded?Math.max(0,used-(known?s.gb*2**30:0)):used)/total*100+'%';if(p.mine.style.left!==from)p.mine.style.left=from}
  ages();say(p.room,'DENBOX plans with '+memBytes(v.room)+' for a model, '+(v.linked?'the limit read from PerfLimiter.':'80% of this Mac’s memory.'))
  let low=v.smaller&&known&&at===v.at&&s.state!=='fits'?v.smaller:null,mark=low?low.key+low.gb:'';if(p.help.mark!==mark){p.help.mark=mark;p.help.replaceChildren();if(low){btn(p.help,'arrow-right-left','Use '+low.name+(memUsual()?' instead':' for this message')+', up to '+memNeeds(low.gb),async()=>{try{if(memUsual())await hubAsk('use',{key:low.key});else{routeOnce=low.key;routeShow()}await hubRefresh();shape='';memSent=0;await memAsk();(body.querySelector('input')||body.querySelector('button')).focus()}catch(e){message(e.message)}});icons()}}
 }
 const ages=()=>{let v=memNow;say(parts.now,v.now.memory===null?'In use on this Mac now: not known · '+memAge():'In use on this Mac now: '+memBytes(v.now.memory)+' · free: '+memBytes(v.now.spare)+' · '+memAge()+(v.loaded?' · the model is loaded and counts as in use':''))}
 const mine=memDraw=()=>{if(!body.isConnected||!modal.open||!memNow)return;let now=JSON.stringify([memNow.model,memNow.own,memNow.known,memNow.steps.map(s=>s.tokens)]);if(now!==shape){let had=body.contains(document.activeElement);shape=now;at=memNow.at;said='';build();if(had||!modal.contains(document.activeElement)||document.activeElement===modal)(parts.r||body.querySelector('button')).focus()}show()}
 if(memNow)memDraw();else el(body,'p','Reading the memory of this Mac…','muted');memAsk()
 let n=0;age=setInterval(()=>{if(!body.isConnected||!modal.open){clearInterval(age);if(memDraw===mine)memDraw=()=>{};return}if(document.hidden)return;if(++n%5===0)memAsk();else if(parts)ages()},1000)
}
