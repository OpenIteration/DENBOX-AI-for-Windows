// The robot, alive in this app: the thin layer between the page and the shared part in alive/. That part knows nothing about DENBOX; this file knows when
// he may move, where he stands, what the message box and the download are doing, and it draws his bubble. bundle.py puts both into the page.
// The drawing of characters.js is always there first. He takes its place only after his first picture, and it comes back when he may not move or WebGL2 is missing or lost.
const DENBO=/*DENBO*/null
const alive={denbo:null,canvas:null,spot:null,say:null,off:null,seen:false,broken:false,lost:0,first:true,left:0,after:0,wake:0,set:'',job:'idle',sounds:null,told:new Set()}
const aliveWay=who=>who==='mascot'?charPref(who,'alive'):'Still'
// Reduce motion, Battery saver, every choice but Full and the choice Still leave the drawing as it is.
const aliveMay=who=>!!DENBO&&!alive.broken&&aliveWay(who)!=='Still'&&charPref(who,'figure')==='Full'&&!calm()&&prefs.power!=='Battery saver'
const aliveSize=who=>({Small:150,Medium:220,Large:250}[charPref(who,'size')])
const aliveDark=()=>{let c=getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g)?.map(Number)||[255,255,255];return .2126*c[0]+.7152*c[1]+.0722*c[2]<140}
// He is drawn only while somebody can look at him: the window is in front, nothing lies over it, and he is not scrolled away.
const aliveShown=()=>!!alive.spot?.isConnected&&alive.seen&&!document.hidden&&document.hasFocus()&&!modal.open

/** Puts him in place of a drawing that charFace made. false: the drawing stays. */
function aliveIn(spot,who){
 if(!spot||spot.dataset.kind!=='full'||!aliveMay(who))return false
 if(alive.spot!==spot){aliveQuiet();alive.spot=spot;alive.seen=!!alive.denbo&&alive.seen;alive.view?.disconnect();alive.view=new IntersectionObserver(l=>{alive.seen=l.at(-1).isIntersecting;aliveCheck()});alive.view.observe(spot)}
 spot.dataset.who=who;spot.classList.add('alive');spot.style.setProperty('--figure',aliveSize(who)+'px');spot.style.width=''
 if(alive.first)charPose(spot,who,'sleepy')   // the first time after the app was opened he comes out of his cube
 clearTimeout(alive.wake);alive.denbo?queueMicrotask(aliveWake):alive.wake=setTimeout(aliveWake,60);return true   // a page drawn again: he is there again before the next picture
}
function aliveWake(){
 alive.wake=0;let spot=alive.spot,who=spot?.dataset.who;if(!spot?.isConnected||!aliveMay(who))return
 if(!alive.denbo){
  let c=alive.canvas=document.createElement('canvas'),never=false;spot.append(c);aliveFit()
  try{
   alive.denbo=DENBO.createDenbo(c,aliveBytes('denboModel'),{lines:DENBO.lines,told:alive.told,place:'app',eyelid:true,onAct:aliveSound,onEvent:(n,asked)=>aliveSound(n,1,asked),onLine:aliveSay,onLost:()=>aliveLost()});never=!alive.denbo
  }catch(e){console.warn('He stays a drawing: '+e.message)}
  if(!alive.denbo){aliveLost(never);return}
  alive.denbo.hello(alive.first);alive.first=false
 }
 if(alive.canvas.parentNode!==spot)spot.append(alive.canvas)
 aliveSet();aliveFit();alive.denbo.frame(0);spot.classList.add('drawn');aliveCheck()
}
function aliveSet(){
 let d=alive.denbo,who=alive.spot?.dataset.who;if(!d||!who)return
 let want={night:aliveDark(),lively:aliveWay(who)==='Calm'?.5:1,talk:charPref(who,'chatter')==='On',busy:!!busy},key=JSON.stringify(want);if(alive.set!==key){alive.set=key;d.set(want)}
}
function aliveFit(){
 let c=alive.canvas,b=c?.parentNode?.getBoundingClientRect();if(!b?.width)return;let dots=Math.min(2,devicePixelRatio||1),w=Math.round(b.width*1.7*dots),h=Math.round(b.width*1.36*dots)
 if(c.width!==w||c.height!==h){c.width=w;c.height=h;if(alive.denbo&&!alive.denbo.running())alive.denbo.frame(0)}
}
// What bundle.py put into the page as text; it is read only when he is really shown, or his sounds are really played.
const aliveBytes=id=>{let data=atob($(id).textContent),bytes=new Uint8Array(data.length);for(let i=0;i<data.length;i++)bytes[i]=data.charCodeAt(i);return bytes.buffer}
// His sounds: off until somebody switches them on, and only for what a click, a stroke or a key just caused.
async function aliveSound(act,speed,asked){
 if(!asked||charPref(alive.spot?.dataset.who||'mascot','sounds')!=='On')return
 try{let a=charNow.sound||(charNow.sound=new AudioContext());await a.resume();alive.sounds||=DENBO.createSounds(a,aliveBytes('denboSounds'));(await alive.sounds).play(act,speed);charSoundRests()}catch(e){console.warn('No sound: '+e.message)}
}
// An open sound device keeps the Mac from going to sleep. It is let go a few seconds after the last sound, but not while he is carried: his hum goes on.
function charSoundRests(){clearTimeout(charNow.rests);charNow.rests=setTimeout(()=>{if(alive.denbo?.state().carried)return charSoundRests();charNow.sound?.suspend()},6000)}
// Goes on or stops. Called whenever something changes; while he stands, no timer and no listener of his runs.
function aliveCheck(){
 let d=alive.denbo
 if(!d){if(!alive.wake&&aliveShown())aliveIn(alive.spot,alive.spot.dataset.who);return}   // he was put away, or may move again: made anew when somebody looks
 if(alive.spot?.isConnected&&!aliveMay(alive.spot.dataset.who)){let spot=alive.spot;aliveEnd();aliveBack(spot);return}
 if(alive.spot?.isConnected&&alive.canvas.parentNode!==alive.spot){aliveWake();return}
 aliveSet();let go=aliveShown();if(go===d.running())return
 if(!go){d.pause();alive.sounds?.then(s=>s.quiet(),()=>{});alive.off?.();alive.off=null;alive.left=Date.now();aliveQuiet();clearTimeout(alive.after);alive.after=setTimeout(()=>{if(!alive.denbo?.running())aliveEnd()},120000);return}   // away for long: his memory goes back to the Mac
 clearTimeout(alive.after);d.start();alive.off=DENBO.giveHands(d,alive.canvas,{inside:{contains:n=>alive.spot.contains(n)&&!n.closest('.denbosay')},moves:e=>{let over=alive.spot?.contains(e.target)&&!!d.touches(...aliveAt(e.clientX,e.clientY));if(over!==alive.over){alive.over=over;alive.spot.style.cursor=over?'grab':''}}})
 aliveText();d.does(alive.job);if(alive.left&&Date.now()-alive.left>20000)d.back();alive.left=0
}
function aliveEnd(){
 let d=alive.denbo,spot=alive.spot;clearTimeout(alive.after);aliveQuiet();alive.off?.();alive.off=null;alive.denbo=null;alive.set='';alive.left=0;d?.stop();alive.canvas?.remove();alive.canvas=null
 if(spot?.classList.contains('drawn')){spot.classList.remove('drawn');spot.style.cursor='';charPose(spot,spot.dataset.who,'idle')}   // never an empty place: the drawing is there at once
}
// WebGL2 is missing (never), or macOS took it away. The drawing stands there; two more tries follow, then it stays a drawing until DENBOX is opened again.
function aliveLost(never=false){
 let spot=alive.spot;aliveEnd();if(never||++alive.lost>2){alive.broken=true;if(spot)aliveBack(spot);return}
 clearTimeout(alive.wake);alive.wake=setTimeout(()=>{alive.wake=0;aliveCheck()},3000)
}
// The drawing again, in its own size.
function aliveBack(spot){let who=spot.dataset.who;spot.classList.remove('alive','drawn');spot.style.cursor='';spot.style.width=spot.dataset.px+'px';if(who)charPose(spot,who,'idle')}

// Playing with him leaves the keyboard in the message box and marks no words on the page.
document.addEventListener('mousedown',e=>{if(alive.denbo?.running()&&alive.spot?.contains(e.target))e.preventDefault()})
// Space in the empty message box is his hop: there it would write nothing that anybody needs.
q.addEventListener('keydown',e=>{if(e.key===' '&&!q.value&&!e.repeat&&!e.isComposing&&e.keyCode!==229&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&alive.denbo?.running()){e.preventDefault();alive.denbo.key('space',false)}})
// Places in his picture, 0 to 1 from the left and from the top.
const aliveAt=(x,y)=>{let b=alive.canvas.getBoundingClientRect();return[(x-b.left)/b.width,(y-b.top)/b.height]}
const aliveMiddle=n=>{let b=n?.getBoundingClientRect();return b?.width?aliveAt(b.left+b.width/2,b.top+b.height/2):null}
// He looks along while somebody writes: only how far the text goes, never what it says.
let aliveQ=null
function aliveText(){
 let d=alive.denbo;if(!d?.running())return;if(document.activeElement!==q){d.text(null);return}
 aliveQ||=q.getBoundingClientRect();d.text(aliveAt(aliveQ.left+Math.min(aliveQ.width*.9,16+q.value.length*7%(aliveQ.width*.9)),aliveQ.top+aliveQ.height/2))
}
q.addEventListener('input',aliveText,{passive:true})
q.addEventListener('focus',()=>{let d=alive.denbo;if(d?.running()){aliveText();d.elsewhere(...aliveMiddle(q))}});q.addEventListener('blur',aliveText)
const aliveMoved=()=>{aliveQ=null}
addEventListener('scroll',aliveMoved,{capture:true,passive:true});addEventListener('resize',()=>{aliveMoved();aliveFit();aliveQuiet()})
for(const n of ['focus','blur'])addEventListener(n,()=>setTimeout(aliveCheck,0))
document.addEventListener('visibilitychange',aliveCheck)
new MutationObserver(aliveCheck).observe(modal,{attributes:true,attributeFilter:['open']})
new MutationObserver(()=>{if(alive.spot?.isConnected)aliveCheck()}).observe(document.body,{attributes:true,attributeFilter:['class','style']})
matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change',aliveCheck)

// His bubble. It stands beside him, in room that is empty; where there is no room he says nothing. It is part of his picture, so a screen reader does not read it out.
function aliveQuiet(){alive.say?.remove();alive.say=null}
function aliveSay(l){
 aliveQuiet();let spot=alive.spot;if(!l||!spot?.isConnected)return
 let b=alive.say=document.createElement(l.ask?'button':'div');b.className='denbosay';b.textContent=l.text;if(l.ask){b.type='button';b.tabIndex=-1;b.title='Put this question into the message box: '+l.ask}
 b.style.animation='none';spot.append(b);let c=chat.getBoundingClientRect(),room=c.right-8-b.getBoundingClientRect().left;b.style.maxWidth=Math.floor(Math.min(210,innerWidth*.42,room))+'px';if(room<120){aliveQuiet();return}   // measured without its movement, which starts smaller
 let r=b.getBoundingClientRect(),under=spot.nextElementSibling?.getBoundingClientRect()
 if(r.right>c.right-8||r.top<c.top+2||under&&r.bottom>under.top){aliveQuiet();return}
 b.style.animation=''
 b.onpointerdown=e=>e.stopPropagation()
 b.onclick=()=>{let ask=alive.denbo?.clicked();aliveQuiet();if(ask&&!q.value.trim())fill(ask)}   // it is only written there; sending stays with the person
}

/** The model download, told by firstrun.js: 'waiting', 'progress', 'done' or ''; done: how much is here, 0 to 1. He looks along the bar, works with it, and is glad at the end. */
function denboDoes(what,done=null){
 let d=alive.denbo,job=what||'idle',b=$('setupBar')?.querySelector('progress')?.getBoundingClientRect();alive.job=job==='done'?'idle':job;if(!d?.running())return
 d.bar(b?.width?aliveAt(b.left+b.width*(done??.5),b.top+b.height/2):null);d.does(job)
}
