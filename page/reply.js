// Reliable replies (docs/REPLIES.md, replies.py): every message gets a number at Send and a receipt from the app, and one line above the message box says what is known of the answer. Nothing here asks a model again.
// The line, the answers to “Why aren’t you answering?” and “What happened?” are no part of the chat: they are never copied, read aloud or sent to a model.
const REPLY_POLICY={receipt:2,draft:8},REPLY_KEPT=['accepted_saved','accepted_in_memory','waiting_for_model','awaiting_consent']
const REPLY_SAY={checking:'I’m checking whether your message arrived. Your draft is still here.',unknown:'I can’t confirm that your message arrived. Your text is still here.',not_arrived:'Your message did not arrive. Your text is still here.'}
// page() of replies.py, word for word: tests/test_replypage.py compares the two
function replyPage(state,e,now,p=REPLY_POLICY){
 let s=state?{...state}:{mid:null,room:null,at:null,step:'idle',empty:true,asked:0,asked_at:null},open=['sending','checking','offering'].includes(s.step)
 if(e.kind==='send'){if(open)return[s,[]];Object.assign(s,{mid:e.mid,room:e.room??null,at:now,step:'sending',empty:true,asked:0,asked_at:null});return[s,[{do:'post',mid:s.mid}]]}
 if(e.kind==='typed'){s.empty=!!e.empty;return[s,[]]}
 if(!open)return[s,[]]
 if(e.kind==='receipt'&&e.mid===s.mid){
  if(REPLY_KEPT.includes(e.status)){s.step='accepted';return[s,[{do:'line',code:''},{do:'clear'}]]}
  if(e.status==='rejected'||e.status==='unknown'){s.step='idle';return[s,[{do:'line',code:e.status==='unknown'?'not_arrived':''},{do:'restore',beside:!s.empty}]]}
  return[s,[]]
 }
 if(e.kind==='back'){s.step='checking';s.asked=1;s.asked_at=now;return[s,[{do:'ask',mid:s.mid},{do:'line',code:'checking'}]]}
 if(e.kind==='tick'){
  let gone=now-s.at
  if(s.step==='sending'&&gone>=p.receipt){s.step='checking';s.asked=1;s.asked_at=now;return[s,[{do:'ask',mid:s.mid},{do:'line',code:'checking'}]]}
  if(s.step==='checking'&&gone>=p.draft){s.step='offering';let out=[{do:'line',code:'unknown'},{do:'offer'}];if(now-s.asked_at>=p.receipt){s.asked++;s.asked_at=now;out.unshift({do:'ask',mid:s.mid})}return[s,out]}
 }
 return[s,[]]
}
const replyMid=()=>'m'+[...crypto.getRandomValues(new Uint8Array(16))].map(n=>n.toString(16).padStart(2,'0')).join('')
const reply={state:null,sent:null,timer:0,host:null,own:'',offer:false,told:null,plain:new Set,passing:0}
const replyNow=()=>performance.now()/1000
// Called by post() for every message: v gets its number. What was in the box is kept until the receipt.
function replySend(v){
 if(v.mid||!v.made&&v.q===undefined)return v
 let mine={...v,mid:replyMid()};if(['sending','checking','offering'].includes(reply.state?.step))return mine
 reply.sent={text:typeof v.q==='string'&&!v.made&&(!v.replace||v.edit)?v.q:'',room:v.room??current,skill:v.skill,edit:v.edit?v.replace:0,compute:v.compute}
 reply.told=null;replyStep({kind:'send',mid:mine.mid,room:reply.sent.room});return mine
}
// The person has agreed to the question about this message: it is on its way once more, with the same number
function replyYes(v){let mid=reply.state?.mid;if(!mid)return;reply.yes=mid;reply.sent={text:v.keep,room:v.retryRoom??current,skill:v.skill,edit:v.retryEdit||0,compute:v.retryCompute};replyStep({kind:'send',mid,room:reply.sent.room})}
function replyStep(e){
 let out;[reply.state,out]=replyPage(reply.state,e,replyNow())
 for(let c of out){
  if(c.do==='ask')toApp('askStatus',{mid:c.mid})
  else if(c.do==='line'){reply.own=c.code;if(!c.code)reply.offer=false}
  else if(c.do==='offer')reply.offer=!!reply.sent?.text
  else if(c.do==='clear')reply.sent=null
  else if(c.do==='restore')replyBack()
 }
 clearTimeout(reply.timer);let s=reply.state,left=s.step==='sending'?REPLY_POLICY.receipt:s.step==='checking'?REPLY_POLICY.draft:0
 if(left)reply.timer=setTimeout(()=>replyStep({kind:'tick'}),Math.max(20,(s.at+left-replyNow())*1000+20))
 submitting=['sending','checking','offering'].includes(s.step)&&!busy;replyShow();composer()
}
// The words go back into the box, above what was typed since. In another chat they become its draft.
function replyBack(){
 let s=reply.sent;reply.sent=null;reply.offer=false;submitting=false;if(!s?.text)return
 if(s.room===current){if(s.edit&&!editing&&rows.some(r=>r[0]===s.edit))setEditing(s.edit,s.text);else giveBack(s.text,s.skill);if(s.compute!==undefined)computeBack(s.compute,s.room);toApp('snapshot')}
 else{let at=all.find(r=>r[0]===s.room),there=at?.[10]||'';if(at&&!there.includes(s.text)){at[10]=there?s.text+'\n\n'+there:s.text;toApp('draft',{id:s.room,text:at[10]})}}
}
function replyKept(){if(reply.sent)reply.sent.text=''}   // the app has given the words back itself, with its reason
// How many letters of the saved answer stand there, or -1. For a window that cannot be seen, where nothing is painted
function replyStands(turn){let r=rows.find(r=>r[0]===turn),box=r&&r[2]!==null&&document.querySelector('#thread>#t'+turn+'>.assistant');return box&&box.stands===r[2]&&(!r[2].trim()||box.textContent.trim())?[...r[2]].length:-1}
function replyRender(box,text,id){   // an answer that cannot be drawn is there as plain text
 if(!reply.plain.has(id))try{renderText(box,text);return}catch(e){reply.plain.add(id);toApp('undrawn',{turn:id})}
 box.replaceChildren();box.textContent=text;box.style.whiteSpace='pre-wrap'
}
function replyReceive(v){
 if(v.receipt){let r=v.receipt,yes=reply.yes===r.mid;if(yes)reply.yes='';return replyStep({kind:'receipt',mid:r.mid,status:yes&&r.status==='awaiting_consent'?'unknown':r.status})}   // still waiting for the yes: the yes was lost
 if(v.line){if(v.line.room===current)replyLine(v.line);return}
 if(v.told){
  let mine=queued?.mid&&queued.mid===v.told.mid;if(mine)setQueue(null)
  if(mine||reply.asked?.mid===v.told.mid&&q.value.trim()===reply.asked.text){if(!mine)q.value='';toApp('draft',{id:current,text:q.value});composer()}
  if(v.told.stop&&queued)unqueue()   // “Stop” as a message, while another one waits
  if(v.told.text&&v.told.room===current){reply.told=v.told;announceText(v.told.text)}return replyShow()
 }
 if(v.timeline)return replyStory(v.timeline)
}
function replyLine(v){
 clearTimeout(reply.passing);reply.host=v?.text?v:null
 if(v?.text&&v.fresh&&!reply.own)announceText(v.text)
 if(v?.passing)reply.passing=setTimeout(()=>{if(reply.host===v){reply.host=null;replyShow()}},12000)
 replyShow()
}
function replyShow(){
 let box=$('replyLine'),host=reply.host?.room===current?reply.host:null,text=reply.own?REPLY_SAY[reply.own]:host?.text||'';if(!box)return
 let does=reply.own?reply.offer?[{do:'restore',label:'Put the text back'}]:[]:host?.actions||[],key=JSON.stringify([text,does,host?.turn,host?.gen])
 if(box.dataset.key!==key){
  let at=box.contains(document.activeElement)?document.activeElement.dataset.do:'';box.dataset.key=key;box.replaceChildren();box.hidden=!text
  if(text){el(box,'span',text);for(let a of does)btn(box,null,a.label,()=>replyPress(a.do,host)).dataset.do=a.do;if(at)box.querySelector('[data-do="'+at+'"]')?.focus()}
 }
 document.body.classList.toggle('replysays',!!text)
 let told=$('replyTold'),t=reply.told?.room===current?reply.told:null;told.hidden=!t;if(t&&told.told===t)return;told.told=t;told.replaceChildren()
 if(t){el(told,'span',t.text);if(t.happened)btn(told,null,t.happened.label,()=>toApp('replyDo',{do:'happened',turn:t.turn}));btn(told,'x','',()=>{reply.told=null;replyShow();q.focus()},'Close');icons()}
}
function replyPress(what,line){
 if(what==='restore'){let text=reply.sent;reply.state={...reply.state,step:'idle'};reply.own='';reply.offer=false;reply.sent=text;replyBack();return replyShow()}
 let row=rows.find(r=>r[0]===line?.turn)
 if(what==='copy')return row&&post('copy',{text:agentTold(row[2],row[7],row[8])})
 if(what==='other_model')return $('modelChip').hidden?post('models'):$('modelChip').click()
 if(what==='again')return row&&free(()=>goBack(row[0],()=>post('ask',routeSend({q:row[1],replace:row[0]},row))))()
 if(what==='continue')return row&&free(()=>post('ask',routeSend({made:1,q:'Continue exactly where your last answer stopped. Do not repeat what you already wrote.'},row,true)))()
 if(what==='stop'){if(queued)unqueue();stopping=true;composer()}   // what waits goes back into the message box, as with the button beside it
 toApp('replyDo',{do:what,turn:line?.turn,room:current,gen:line?.gen})
}
function replyStory(v){
 if(v.mid&&queued?.mid===v.mid){setQueue(null);toApp('draft',{id:current,text:q.value})}
 if(v.gone){modal.close();return message('This record was deleted.')}
 modalStart('What happened?');let list=el(modal,'ol','','replystory')
 for(let [at,text] of v.rows){let li=el(list,'li');if(at!==null)el(li,'small',at<60?at+' s':Math.floor(at/60)+' min '+at%60+' s');el(li,'span',text)}
 el(modal,'p','This record holds no words of the chat. It stays on this Mac.','muted')
 if(v.can_forget)command('trash-2','Delete this record',()=>toApp('replyDo',{do:'forget',turn:v.turn}));icons()
}
q.addEventListener('input',()=>{if(reply.state)reply.state=replyPage(reply.state,{kind:'typed',empty:!q.value.trim()},replyNow())[0]})
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&(busy||drawnWait.size||submitting))toApp('snapshot')})
