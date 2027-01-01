// Help from outside for a reply that did not come (replyonline.py, docs/REPLY_ONLINE.md): one quiet line under the message, the card with the exact text, and what came back with its source. Nothing here decides what may
// go out: the app looks at every rule itself, before the card and again right before sending. What comes back is shown as plain text; it is no part of the chat and starts nothing.
const replyAsk=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('replyonline',{op,id,args})})
const replyLines=new Map,replyUI={set:null}
const REPLY_WAY={research:['search','Look up the problem…'],diagnosis:['message-circle-question','Ask an online model about this error…'],answer:['shuffle','Let another model answer this message…']}
function replyTake(v){
 if(v.line){let had=replyLines.get(v.line.turn);had?.box?.remove();replyLines.set(v.line.turn,{...v.line});replyDraw(v.line.turn);return}
 if(v.calm!==undefined){replyLines.get(v.calm)?.box?.remove();replyLines.delete(v.calm);return}
 if(v.gone){for(let l of replyLines.values())if(l.card?.id===v.gone){l.card=null;replyDraw(l.turn)}return}
 let x=v.card||v.result,l=x&&replyLines.get(x.turn);if(!l)return
 l.wait='';l.error='';if(v.card){l.card=x;l.result=null}else{l.card=null;l.result=x}
 replyDraw(l.turn,true);if(l.room===current)announceText(v.card?x.title+' Nothing has been sent. The question stands under your message.':x.state==='seen'?'An answer from outside is there, under your message.':x.says)
}
// The line keeps its place in the page when the chat is drawn again, so that nobody loses what they are writing in it.
function replyPlace(){for(let l of replyLines.values()){let s=l.room===current&&document.querySelector('#thread>#t'+l.turn);if(s&&l.box&&l.box.parentNode!==s)s.append(l.box)}}
function replyDraw(turn,focus){
 let l=replyLines.get(turn);if(!l)return;let had=l.box?.contains(document.activeElement)||focus&&document.activeElement===document.body
 let a=l.box||(l.box=document.createElement('div'));a.className='replyline';a.tabIndex=-1;a.setAttribute('role','group');a.setAttribute('aria-label','Help from outside');a.replaceChildren()
 if(l.card)replyCard(a,l);else{
  if(l.result)replyResult(a,l.result)
  if(l.wait){el(a,'p',l.wait,'muted').setAttribute('role','status');btn(el(a,'div','','row'),'square','Stop',()=>replyDo(l,'halt',{turn},v=>{l.wait='';l.result={state:'refused',says:v.said,text:'',source:''}}))}
  else if(l.result?.state!=='seen'){
   if(!l.result)el(a,'p','This answer did not come. You allowed help from outside, and it can be asked for here. Nothing is sent before you have seen the exact text and said yes.','muted')
   let r=el(a,'div','','row');for(let w of l.ways){let [i,t]=REPLY_WAY[w];btn(r,i,t,()=>replyDo(l,'ask',{turn,what:w},v=>{l.result=null;l.wait=v.said}))}
   btn(r,'lock','Keep local',()=>replyDo(l,'local',{turn},v=>message(v.said)))
  }
 }
 if(l.error)el(a,'p',l.error,'toolerror').setAttribute('role','alert')
 replyPlace();icons();if(had&&a.isConnected)a.focus({preventScroll:true});if(l.room===current&&followLatest)chatEnd()
}
async function replyDo(l,op,args,then){
 for(let b of l.box.querySelectorAll('button,input,textarea'))b.disabled=true;l.error=''
 try{let v=await replyAsk(op,args);then?.(v)}catch(e){l.error=e.message;if(op==='say')l.card=null}
 if(replyLines.has(l.turn))replyDraw(l.turn)
}
function replyCard(a,l){
 let c=l.card,ask=c.what==='diagnosis',boxes=[];el(a,'b',c.title);el(a,'p',c.says)
 if(l.edit!==undefined&&ask){
  let t=el(a,'textarea');t.maxLength=600;t.value=l.edit;t.setAttribute('aria-label','The description');t.oninput=()=>l.edit=t.value
  el(a,'p','Only what kind of problem it is. No names, files, addresses, times or words of your chat. It is checked again, and you see it once more before it is sent.','muted')
  let r=el(a,'div','','row');btn(r,'check','Use this text',()=>{let text=t.value;replyDo(l,'edit',{id:c.id,text},v=>{delete l.edit;l.card=v})});btn(r,'x','Cancel',()=>{delete l.edit;l.error='';replyDraw(l.turn)});setTimeout(()=>t.isConnected&&t.focus({preventScroll:true}));return
 }
 for(let p of c.parts){if(c.parts.length>1)el(a,'p',p.title,'muted');boxes.push(askedText(a,p.text,p.title))}
 for(let x of c.choices){let r=el(a,'label','','consentline'),i=el(r,'input');i.type='checkbox';i.checked=x.on;el(r,'span','Also send this earlier message and its answer: “'+x.text+'”');i.onchange=()=>replyDo(l,'include',{id:c.id,n:x.n,on:i.checked},v=>l.card=v)}
 el(a,'p',c.stays);for(let t of c.left)el(a,'p',t);el(a,'p',c.free,'muted');el(a,'p',c.told,'muted');let k=el(a,'div','','row');for(let t of c.terms)btn(k,'external-link',t.name,()=>replyLink(t.id),t.name+', in your browser').classList.add('ghost')
 let gate=el(a,'div'),r=el(a,'div','','row'),yes=btn(r,'send',ask?'Send this description once':'Send this text once',()=>replyDo(l,'say',{id:c.id,mark:c.mark,ok:true},v=>{l.card=null;l.wait=v.said}));yes.className='primary';askedGate(gate,boxes,ready=>{yes.disabled=!ready})
 if(ask)btn(r,'pencil','Edit description',()=>{l.edit=c.text;l.error='';replyDraw(l.turn)})
 btn(r,'lock','Keep local',()=>replyDo(l,'say',{id:c.id,mark:c.mark,ok:false},v=>{l.box.remove();replyLines.delete(l.turn);message(v.said)}))
}
function replyResult(a,x){
 if(x.state!=='seen')return void el(a,'p',x.says)
 el(a,'b',x.what==='answer'?'Answer from another model':x.what==='research'?'Found on the web':'Advice from an online model');if(x.source)el(a,'p','From '+clearText(x.source),'muted');el(a,'div',clearText(x.text),'replytext');for(let t of [x.says,x.went])if(t)el(a,'p',t,'muted')
}
const replyLink=name=>replyAsk('link',{name}).catch(e=>message(e.message))
workAround('draw',was=>()=>{was();replyPlace()})
// ---- Preferences, DENBOX engine: the two switches that belong to this alone, and the key. “Looking things up” and “Asking an outside AI” above are the other two, and each is a permission of its own.
workAround('engineAllow',was=>(box,v)=>{
 was(box,v);let mine=replyUI.set,typing=mine?.contains(document.activeElement);if(!mine){mine=replyUI.set=document.createElement('section');mine.id='replyset';mine.className='linkcard replyset'}
 box.append(mine);if(typing||mine.querySelector('input[type=password]')?.value)return;replyAsk('view').then(replySet,e=>replySet(null,e.message))
})
function replySet(v,error){
 let c=replyUI.set;if(!c)return;let back=keepFocus(c);c.replaceChildren();el(c,'b','When an answer does not come')
 el(c,'p','If your model cannot finish an answer, DENBOX AI can offer help from outside under that message. An online model gets a technical description without a word of your chat, if “Asking an outside AI” is on. Each time you see the exact text first.','muted')
 const say=(t)=>{let e=c.querySelector('.toolerror')||el(c,'p','','toolerror');e.setAttribute('role','alert');e.textContent=t};if(error)say(error);if(!v)return
 const tick=(what,title,on,off)=>{let l=el(c,'label','','consentline'),i=el(l,'input');i.type='checkbox';i.checked=v.allowed[what];let s=el(l,'span');el(s,'b',title);let t=el(c,'small',i.checked?on:off);t.id='reply'+what+'say';i.id='reply'+what;i.setAttribute('aria-describedby',t.id);i.onchange=()=>replyAsk('allow',{what,on:i.checked}).then(n=>{replySet(n);announceText(title+': '+(n.allowed[what]?'on':'off'))},e=>{replySet(v,e.message)})}
 tick('answer','Letting another model answer one message','Allowed. Then your own words of that message go out, not a description. You see them first, and your model stays as it is.','Off. No other model gets a message of yours this way.')
 tick('openrouter','Using OpenRouter for it','Allowed. Only a model that costs nothing, at one company that keeps nothing. If that cannot be verified, nothing is sent.','Off. OpenRouter is asked for nothing, not even for its list of models.')
 el(c,'small',v.key===null?'The key store of this computer did not answer.':v.key?'A key for OpenRouter is saved.':'OpenRouter needs an account of your own and a key from it. DENBOX AI makes neither. Use a key that cannot spend money: from an account that never bought credit, or with a credit limit of 0.')
 let r=el(c,'div','','row'),k=el(r,'input');k.type='password';k.maxLength=400;k.autocomplete='off';k.placeholder=v.key?'Another key':'Your key';k.setAttribute('aria-label','Key for OpenRouter')
 const put=text=>replyAsk('key',{text}).then(n=>{k.value='';replySet(n);announceText(n.key?'The key is saved':'The key is removed')},e=>say(e.message));btn(r,'key-round','Save the key',()=>k.value.trim()?put(k.value):k.focus());if(v.key)btn(r,'trash-2','Remove the key',()=>put(''))
 let m=el(c,'div','','row');for(let [n,t] of [['keys','Keys at OpenRouter'],['logs','Privacy settings there'],['terms','Terms'],['privacy','Privacy policy']])btn(m,'external-link',t,()=>replyLink(n),t+', in your browser').classList.add('ghost')
 if(v.trouble)el(c,'p',v.trouble,'toolerror');icons();back()
}
replyAsk('open').then(v=>{for(let l of v.lines)replyTake({line:l})},()=>{})   // what was open before the page was loaded again
