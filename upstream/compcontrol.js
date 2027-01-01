// Work in apps from an ordinary message: what the message still needs before it can begin, and “Do the rest” inside its message. It shows and asks; agent.py, gate.py and control.py decide what is done.
const comp={on:false,turn:0,hear:'',words:'',busy:0,error:''}
const compEl=Object.assign(document.createElement('div'),{id:'comp',hidden:true});compEl.setAttribute('role','region');compEl.setAttribute('aria-label','Do the rest')
const compBox=()=>compEl,compLive=()=>agentUI.live?.guided?agentUI.live:null
const handsAsk=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('hands',{op,id,args})})
const compInfo=s=>{try{let v=JSON.parse(s||'{}');return v.comp||v.rest?v:null}catch(e){return null}}
workAround('agentTurn',was=>(section,answer,stats)=>{let v=compInfo(stats);if(!v)return was(section,answer,stats);section.dataset.comp=stats})
workAround('agentReport',was=>(section,...more)=>{
 let v=compInfo(section.dataset.comp),id=+section.id?.slice(1);if(!v)return was(section,...more)
 if(v.rest){if(!v.rest.over){comp.on=true;comp.turn=id;compEl.hidden=false;section.append(compEl);restOpen()}return}
 if(section===thread.lastElementChild)compCard(el(section,'div','','approval compask'),v.comp,id)
})
// What a message needs before it can begin. Each button does exactly that and then goes on with the same message.
function compCard(box,c,turn){
 let row=el(box,'div','','row'),go=(more={})=>compGo(turn,more),said=el(box,'p',comp.error,'toolerror');said.setAttribute('role','alert');said.hidden=!comp.error;comp.error=''
 const busy=(on,t)=>{for(let b of row.querySelectorAll('button'))b.disabled=on;said.hidden=!t;said.textContent=t||''}
 if(c.needs==='access'){btn(row,'shield-check','Ask macOS',async()=>{busy(true);try{let v=await handsAsk('ask',{what:'access'});if(v.access)return go();busy(false,'Switch DENBOX Control on in the window of macOS, then press Go on.')}catch(e){busy(false,e.message)}}).className='primary';btn(row,'play','Go on',()=>go())}
 else if(c.needs==='app'){for(let a of c.apps||[])btn(row,'app-window',a.name,()=>go({app:a.bundle}));let b=btn(row,'ellipsis','Another app…',e=>menu(e,(c.others||[]).map(a=>['app-window',a.name,()=>go({app:a.bundle})])));if(!c.others?.length)b.remove()}
 else if(c.needs==='test')btn(row,'flask-conical','Test it now',async()=>{busy(true,'Testing '+c.name+' with twelve small made-up tasks on this Mac…');try{let v=await hubAsk('controls',{key:c.key,what:'commands'});hubState=v;announceText(v.notice||'');if(/^Passed/.test(v.notice||''))return go();busy(false,v.notice)}catch(e){busy(false,e.message)}}).className='primary',btn(row,'cpu','Choose another model…',()=>settings('Model'))
 else if(c.needs==='model')btn(row,'cpu','Choose a model…',()=>settings('Model')).className='primary',btn(row,'play','Go on',()=>go())
 else btn(row,'play','Go on',()=>go()).className='primary'
 btn(row,'message-square','Answer as a message',()=>compPlain(turn,c.said))
 icons()
}
function compGo(turn,more={}){return askAgent('compgo',{turn,...more}).then(()=>{},e=>{comp.error=e.message;draw()})}
// The words were meant as a message: the model answers them as one, in the same place.
function compPlain(turn,said){if(compLive())return;submitting=true;composer();post('ask',routeSend({q:said,room:current,files:[],plain:1,replace:turn}))}
// While it works: the steps stand in the message; Pause and Take over stand above the message box.
workAround('guardInto',was=>(box,v)=>{
 was(box,v);let have=box.querySelector('#comptake'),want=v?.guided&&!v.paused;if(!want)return void have?.remove();if(have)return
 let b=btn(box,'hand','Take over',compTakeOver);b.id='comptake';b.title='Pauses, and brings the window to the front for you';icons()
})
function compTakeOver(){agentTry('takeover').then(()=>announceText('Paused. The window is yours.'))}
function compDone(id,met){agentTry('run',{run:id}).then(r=>{if(r)announceText(({done:met==='yes'?'The task is finished.':'The task has ended.',stopped:'The task was stopped.',failed:'The task has failed.'}[r.state]||'The task has ended.')+' '+r.answer.split('\n')[0])})}
// ---- “Do the rest”: its box stands in the message that asked for it
async function compShut(){
 comp.shut=true;if(comp.hear)post('talk',{op:'stop'});let t=comp.turn
 try{await askAgent('restover',{turn:t})}catch(e){comp.shut=false;rest.error=e.message;return restDraw()}
 comp.shut=false;comp.on=false;comp.hear='';comp.turn=0;compEl.hidden=true;compEl.remove();q.focus()
}
function compHead(box,state){let h=el(box,'div','','comphead');icon(h,'files');el(h,'b','Do the rest');let st=el(h,'span',state,'compstate');st.dataset.is=state;el(h,'span','','grow');let x=btn(h,'x','',compShut,'Close');x.id='compclose'}
// Why listening ended, where the words of voice.js would speak of a voice chat.
const DICTEND={changed:'The microphone changed. Press Speak again.',broken:'Writing down stopped because of an error. Press Speak again.',lost:'The microphone helper stopped. Press Speak again.',nohelper:'The microphone helper did not start. Press Speak again.',left:'I stopped listening, because you opened another chat.'}
function compDictate(){if(comp.hear==='writing')return;if(comp.hear)return post('talk',{op:comp.hear==='hearing'?'done':'stop'});rest.error='';post('talk',{op:'dictate'})}
// Words from the microphone for “Do the rest”. They are written down first; copies always need the button.
function compHeard(v){
 if(v.compdraft!==undefined){comp.hear=comp.words='';if(comp.on&&!comp.shut)restHeard(v.compdraft);else giveBack(v.compdraft);return true}
 if(v.to!=='comp')return false
 if(v.canwrite!==undefined){if(comp.on&&rest.v){rest.dictate=v.canwrite;restDraw()}return true}
 if(v.level!==undefined)return true
 if(v.partial!==undefined){comp.words=v.partial;let n=$('compwords');if(n)n.textContent=v.partial;return true}
 if(v.state==='starting')comp.words='';if(v.ended){comp.hear=comp.words='';let why=DICTEND[v.ended]||typeof TALKEND!=='undefined'&&TALKEND[v.ended]||'',w=(v.words||'').trim(),here=comp.on&&!comp.shut
  if(w){if(here)restKeep(w);else giveBack(w);why=(why||'I stopped listening.')+' What you had said so far stands in '+(here?'the field of “Do the rest”':'the message box')+'. Nothing was done with it.'}   // half a sentence is no order
  if(why){rest.error=why;if(v.ended==='left'||w)message(why,'OK',()=>{})}}else if(v.missed)rest.error='I could not make that out. Please say it again.';else if(v.state)comp.hear=v.state
 restDraw();return true
}
compEl.addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.isComposing&&!document.getElementById('menu')){e.stopPropagation();compShut()}})
