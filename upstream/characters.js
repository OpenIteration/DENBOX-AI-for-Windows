// Characters: a companion with a look, moods and settings of its own. characters.py holds what he is and how he answers;
// bundle.py puts its public part into CHARS. store.py links a chat to a character (rooms.character, all[i][13]).
// This file draws him and his settings. It decides nothing about permissions, and nothing here listens or watches.
const CHARS=/*CHARACTERS*/null
const charNow={mood:'idle',mode:'',at:Date.now(),speaking:false,small:false,sound:null}
const charPref=(who,k)=>{let v=prefs[who+'.'+k];return k in CHARS.free?(v||''):CHARS.choices[k].of.includes(v)?v:CHARS.choices[k].usual}
const charAll=()=>Object.keys(CHARS.list).filter(w=>charPref(w,'on')==='On')
const charOf=id=>{let r=all.find(r=>r[0]===id),w=r?.[13];return w&&!r[2].startsWith('Case: ')&&CHARS.list[w]&&charPref(w,'on')==='On'?w:''}

// His portrait. The drawings come from his model sheet, version 2.1.0; {names} are his colours from characters.py.
// The drawings in CHAR_ART are not under the MIT License: Copyright (c) 2026 Lochan Pokharel. All rights reserved. See docs/ARTWORK-LICENSE.md.
const CHAR_ART={
 full:'<g data-part="figure"><g data-part="fin-c"><path d="M57.6 36.8L58.4 35.4L63.2 32.4L66.6 32L69 40.3L65.5 41.5L60.2 41.9L58.8 41Z" fill="#6B717B"/><path d="M66.1 30.2L80.9 25.1L82.2 25.2L84.7 26.7L84.8 27.2L81.8 36.5L70.2 40.3L69 40.3L65.5 38.2L64.8 35.7Z" fill="{enamel}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/><path d="M74.4 33.1L77.6 32" stroke="{ivory}" stroke-width="1.7" stroke-linecap="round"/></g><g data-part="fin-b"><path d="M45.8 37.4L48.2 32.7L50.5 30.1L57.2 35.4L54.9 38.4L50.7 41.8L49.1 41.9L46.1 39.5Z" fill="#6B717B"/><path d="M50.3 29.2L50.9 27.9L62.6 13L63.3 12.6L66.4 12.3L66.8 12.6L69 22L59.5 34.2L57.9 35.3L53.1 35.7L51.2 34.1Z" fill="{enamel}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/><path d="M58.5 26.8L63.4 20.6" stroke="{ivory}" stroke-width="1.7" stroke-linecap="round"/></g><g data-part="fin-a"><path d="M31 33.8L32 30.7L40.5 31.9L40.5 35.5L38.2 40.6L36.9 41.6L32.8 41L31.8 39.8Z" fill="#6B717B"/><path d="M32.7 5.8L36.1 2.7L36.6 2.7L45.9 11L46 11.3L43.6 28.3L42.1 31.5L37.1 34.2L34.6 33.8L30.3 29.7L29.8 26.7Z" fill="{enamel}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/><path d="M37.3 23.7L39 11.3" stroke="{ivory}" stroke-width="1.7" stroke-linecap="round"/></g><g data-part="arm-l"><path d="M18.9 59.2L23.4 57.8L31.4 57.8L31.4 63.3L23.4 63.3L18.9 61.7Z" fill="{titanium}"/><path d="M16.6 81.5L18.7 58.1L19.2 57.1L21.6 57.1L22.1 58.5L20.1 83.4L19.6 84.8L17.1 84.7Z" fill="{ivory}" stroke="#8A7A5A" stroke-width=".7" stroke-linejoin="round"/><path d="M11.2 72.4L14.9 72.4L17.3 77.7L17 86.4L16.5 88L12.8 87.9L10.4 82.2Z" fill="{enamel}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/><path d="M8.9 71.4L14.1 71.5L14.9 72.3L14.2 82.1L10.4 82L8.6 78Z" fill="{ivory}" stroke="#8A7A5A" stroke-width=".7" stroke-linejoin="round"/><path d="M8.8 74.3L9.1 73.6L10.1 73.3L11.6 74.4L11.6 75.2L11 75.8L10.3 75.9L9.2 75.3Z" fill="{titanium}"/></g><g data-part="arm-r"><path d="M64.6 57.8L72.6 57.8L77.1 59.2L77.1 61.7L72.6 63.3L64.6 63.3Z" fill="{titanium}"/><path d="M74.3 57.2L76.8 57.1L79.9 77.7L79.5 82.2L77 82.3L73.9 61.8Z" fill="{ivory}" stroke="#8A7A5A" stroke-width=".7" stroke-linejoin="round"/><path d="M79.2 75.7L79.5 73.4L85.6 73.5L85.8 84.5L79.7 84.2Z" fill="{enamel}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/><path d="M82.2 73.9L86 73.8L87.7 75.2L87.9 81.5L86.1 84.2L82.4 84.2Z" fill="{ivory}" stroke="#8A7A5A" stroke-width=".7" stroke-linejoin="round"/><path d="M84.3 79.6L88.1 79.5L88.7 80.7L88.5 83.4L84.7 83.4Z" fill="{ivory}" stroke="#8A7A5A" stroke-width=".7" stroke-linejoin="round"/><path d="M84.3 72.4L88 72.3L88.5 72.8L88 76.6L86.4 77.7L85 77.7L84.2 76.7Z" fill="{ivory}" stroke="#8A7A5A" stroke-width=".7" stroke-linejoin="round"/></g><g data-part="weight"><path d="M43.5 70.5L45.5 70.5L45.8 87.7L43.2 87.7Z" fill="#6B717B"/><path d="M39.8 88.7L40.5 87.9L44 86.2L45.1 86.2L48.5 87.9L49.3 88.7L49.3 93L48.5 93.9L40.5 93.9L39.8 93Z" fill="{titanium}" stroke="#6B717B" stroke-width=".6"/></g><path d="M25.4 34.7H70.6V81.5H25.4Z" fill="{graphite}"/><g data-part="pan"><path d="M23.4 79.7L72.6 79.7L72.6 81.6L72.3 82.8L69 86.1L67.8 86.4L28.2 86.4L27 86.1L23.7 82.8L23.4 81.6Z" fill="{ivory}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/></g><g data-part="lid-l"><path d="M23.7 32.4L26.2 28.5L27.2 27.7L42.1 25.3L42.8 28.9L42.8 34.8L27.2 37.2L23.7 37.3Z" fill="{light}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/></g><g data-part="lid-r"><path d="M44 28.4L44.5 24.8L68.1 27.4L69.3 27.9L72.4 32.1L72.4 37L68.9 37.1L44 34.3Z" fill="{light}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/></g><path d="M23.4 38.9L25.9 37.7L70.1 37.7L72.6 38.9L72.6 75.9L69 76.5L27 76.5L23.4 75.9Z" fill="{enamel}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/><g data-part="eye"><path d="M28.2 49.6L28.8 48.9L61.8 48.9L62.4 49.6L62.5 61.9L62.3 62.4L51.8 72.6L32.7 72.8L32.3 72.6L28.4 68.8L28.1 68.2Z" fill="{ivory}" stroke="#7A5400" stroke-width=".7" stroke-linejoin="round"/><path d="M29.5 50.9L29.6 50.6L29.9 50.4L60.7 50.4L61 50.6L61.1 50.9L61.1 61.5L51.1 71.4L32.9 71.3L29.5 67.8Z" fill="{glass}"/><g data-part="iris"><path d="M38 56.9A3.8 3.8 0 0 1 45.7 56.9V64.6A3.8 3.8 0 0 1 38 64.6Z" fill="{iris}"/><circle cx="43.4" cy="56.8" r="0.8" fill="#C9FAFF"/></g></g><circle cx="62.2" cy="72.1" r="1.2" fill="{titanium}" stroke="#7A5400" stroke-width=".5"/><circle cx="66.5" cy="72.1" r="1.2" fill="{titanium}" stroke="#7A5400" stroke-width=".5"/><g data-part="brow"><path d="M28.4 35.6L28.9 35L61.9 37.3L62.5 37.8L62.4 40.8L59.2 43.4L29 41.3L28 40.4Z" fill="{graphite}"/></g></g>',
 folded:'<path d="M23.4 49.4L23.7 48.2L24.1 47.7L27 44.9L28.2 44.6L67.8 44.6L69 44.9L71.9 47.7L72.3 48.2L72.6 49.4L72.6 89L72.3 90.2L69.5 93.1L69 93.5L67.8 93.8L28.2 93.8L27 93.5L26.5 93.1L23.7 90.2L23.4 89Z" fill="{enamel}" stroke="#7A5400" stroke-width=".9" stroke-linejoin="round"/><path d="M27.2 45H68.8L72.2 48.5V49H23.8V48.5Z" fill="{light}"/><path d="M23.4 49L72.6 49" stroke="{graphite}" stroke-width=".7" fill="none"/><path d="M23.8 86.7H72.2V89.9L68.8 93.4H27.2L23.8 89.9Z" fill="{ivory}"/><path d="M23.4 86.7L72.6 86.7" stroke="{graphite}" stroke-width=".7" fill="none"/><path d="M43.4 44.6L43.4 49" stroke="{graphite}" stroke-width="1.3" fill="none"/><g data-part="eye"><path d="M28.2 59.7L28.8 59.1L61.8 59.1L62.4 59.7L62.5 71.8L62.3 72.3L51.9 82.6L51.4 82.7L32.7 82.7L32.2 82.5L28.4 78.7L28.1 78.2Z" fill="{ivory}" stroke="#7A5400" stroke-width=".7" stroke-linejoin="round"/><path d="M29.5 60.8L29.6 60.5L29.9 60.4L60.7 60.4L61 60.5L61.1 60.8L61.1 71.5L51.1 81.4L33.1 81.4L29.5 77.8Z" fill="{glass}"/><path d="M49.1 62.4L56.1 71.9" stroke="#5B636D" stroke-width="1" fill="none" stroke-linecap="round"/></g><circle cx="62.2" cy="82.1" r="1.2" fill="{titanium}" stroke="#7A5400" stroke-width=".5"/><circle cx="66.5" cy="82.1" r="1.2" fill="{titanium}" stroke="#7A5400" stroke-width=".5"/><g data-part="brow"><path d="M28.2 50.5L28.8 50L61.8 50L62.4 50.5L62.5 53.2L59.5 56.1L29.1 56.1L28.1 55.2Z" fill="{graphite}"/></g>',
 small:'<g stroke="#7A5400" stroke-width=".6" stroke-linejoin="round" fill="{enamel}"><path d="M8.6 10 9.8 2 12.2.7 14.8 3.6 13.7 10Z"/><path d="M16.5 10 20.2 4.2 23.2 4.4 23.8 7.4 20.5 11Z"/><path d="M22 11 27.8 8.3 30.6 9.7 29 13 23 14.5Z"/></g><path d="M6.5 18.5H5L3.5 26M25.5 18.5H27L28.5 26" fill="none" stroke="#8A7A5A" stroke-width="1.8" stroke-linejoin="round"/><path d="M2 24.5H5V28H2ZM27 24.5H30V28H27Z" fill="{enamel}" stroke="#7A5400" stroke-width=".6"/><path d="M8.5 9.5H23.5L25.5 11.5V28.5L23.5 30.5H8.5L6.5 28.5V11.5Z" fill="{enamel}" stroke="#7A5400" stroke-width=".8" stroke-linejoin="round"/><path d="M7 27.5H25V28.3L23.3 30H8.7L7 28.3Z" fill="{ivory}"/><path d="M8 14.5H22.5V20.5L18 25.5H9.5L8 24Z" fill="{glass}" stroke="{ivory}" stroke-width=".9" stroke-linejoin="round"/><path data-part="iris" d="M11 17.5A2 2 0 0 1 15 17.5V22A2 2 0 0 1 11 22Z" fill="{iris}"/><path data-part="brow" d="M7.5 11 22.5 11.7V13.2L21.5 13.7 7.5 13Z" fill="{graphite}"/>'}
// A pose is set in one step and then stands still: brow height and roll, height of the eye bar, light, sideways and up or down, and how far the fins are open.
// The bar gets a little narrower when it gets shorter. The first seven are the states of moving-parts.json; tilt, soft and level stay inside its ranges. Folded has nothing that moves.
const CHAR_POSES={
 awake:[0,0,1,1,0,0,1],
 listening:[-.8,0,1.12,1,0,0,1],
 thinking:[.6,-4,.72,.9,2.6,-1,.85],
 waiting:[-.5,7,.9,1,0,1,1],
 done:[-.3,0,1,1,0,0,1],
 problem:[1.4,-9,.8,.8,0,1.2,0],
 offline:[.8,0,.85,.45,0,0,.45],
 tilt:[-.6,-6,1.06,1,1.5,-.6,1],
 soft:[.8,5,.88,.9,0,.8,.6],
 level:[1,0,.76,1,0,0,1],
 asleep:[]}
// Folded, from moving-parts.json: sideways, down, turn, height, light; the pivot; when the part moves while he unfolds (0 to 1), and when its light changes.
const CHAR_FOLD={
  'closed':[0,0,0,1,1,0,0,.02,.04,.02,.04],
  'figure':[0,10.1,0,1,0,48,48,.3,.93,0,.02],
  'brow':[0,3.8,-4,1,1,45.3,39.2,.02,.42,.02,.42],
  'lid-l':[0,7.2,9,1,1,30.3,32.7,.04,.32,.04,.32],
  'lid-r':[0,7.3,-6.5,1,1,65.7,32.7,.04,.32,.04,.32],
  'fin-a':[0,0,-188,1,1,35.3,37.8,.17,.44,.17,.44],
  'fin-b':[0,0,141,1,1,49.7,37.9,.22,.46,.22,.46],
  'fin-c':[0,0,106,1,1,61.5,38,.53,.76,.53,.76],
  'pan':[0,-3.2,0,1,1,48,86,.22,.36,.22,.36],
  'weight':[0,-14.2,0,1,1,44.5,88,.36,.54,.36,.54],
  'arm-l':[15,0,0,.35,1,23.4,60.5,.4,.9,.4,.9],
  'arm-r':[-16,0,0,.35,1,72.6,60.5,.4,.9,.4,.9],
  'iris':[0,0,0,.05,0,41.8,60.8,.94,1,.94,1]}
const CHAR_DROOP={'fin-a':18,'fin-c':22},CHAR_TIME={open:900,close:520}
// How he appears: Full glides from one pose to the next, Still changes in one step, Small is the simple drawing, Hidden leaves only the words.
const charAsleep=mood=>!CHAR_POSES[(CHARS.moods[mood]||CHARS.moods.idle).pose].length
function charFace(p,who,mood,px,how=charPref(who,'figure')){
 let c=CHARS.list[who];if(how==='Hidden')return null
 if(how==='Small')px=Math.min(px,36)
 let kind=px>36?'full':charAsleep(mood)?'folded':'small',b=el(p,'span','','charface')
 b.style.width=px+'px';b.dataset.kind=kind;b.dataset.px=px;b.setAttribute('role','img')
 b.innerHTML='<svg aria-hidden="true" viewBox="'+(kind==='small'?'0 0 32 32':'0 0 96 96')+'" xmlns="http://www.w3.org/2000/svg">'+(CHAR_ART[kind]+(kind==='full'?'<g data-part="closed">'+CHAR_ART.folded+'</g>':'')).replace(/{(\w+)}/g,(_,n)=>c.look[n])+'</svg>'
 charPose(b,who,mood);return b
}
// Sets the pose of a drawing that is there. The style sheet moves the parts, from where they are now: 'glides' takes them all at once, 'unfolds' one after
// the other, as his joints allow, and the same way back. Without a way they are there at once. late: how long ago the unfolding began, in ms.
function charPose(b,who,mood,way='',late=0){
 let m=CHARS.moods[mood]||CHARS.moods.idle,shut=charAsleep(mood),[by,roll,size,light,x,y,fan]=shut?CHAR_POSES.awake:CHAR_POSES[m.pose];b.classList.toggle('glides',way==='glides');b.classList.toggle('unfolds',way==='unfolds')
 b.dataset.pose=m.pose;b.setAttribute('aria-label',CHARS.list[who].full+', '+m.says.toLowerCase());if(b.dataset.kind!=='full')return
 let open={brow:[0,by,roll,1,1],iris:[x,y,0,size,light],closed:[0,0,0,1,0]},{open:up,close:down}=CHAR_TIME,when=(from,to)=>shut?[(1-to)*down,(to-from)*down]:[from*up-late,(to-from)*up]
 for(let [n,droop] of Object.entries(CHAR_DROOP))open[n]=[0,0,droop*(1-fan),1,1]
 for(let [n,[sx,sy,st,sh,sl,px,py,...times]] of Object.entries(CHAR_FOLD)){
  let [ax,ay,turn,high,lit]=shut?[sx,sy,st,sh,sl]:open[n]||[0,0,0,1,1],wide=n==='iris'?1+.35*(high-1):1,s=b.querySelector('[data-part="'+n+'"]').style
  ;[...when(times[0],times[1]),...when(times[2],times[3])].forEach((v,i)=>s.setProperty(['--move-at','--move-for','--light-at','--light-for'][i],Math.round(v)+'ms'))
  s.transform='translate('+ax+'px,'+ay+'px) translate('+px+'px,'+py+'px) rotate('+turn+'deg) scale('+wide+','+high+') translate(-'+px+'px,-'+py+'px)';s.opacity=lit
 }
}
// He unfolds once after the app was opened, the first time he is shown large. A page drawn again meanwhile goes on from the same moment.
let charBegan=0
function charArrive(b,who,mood){
 let late=charBegan?Date.now()-charBegan:0;if(!b||b.dataset.kind!=='full'||document.hidden||late>=CHAR_TIME.open)return
 if(!charGlides(who)){charBegan=1;return}
 charBegan=charBegan||Date.now();charPose(b,who,'sleepy');b.getBoundingClientRect();charPose(b,who,mood,'unfolds',late)
}
// He keeps still while the owner types, with Reduce motion, and in Battery saver. DENBOX cannot see whether the screen is being shared; Still is there for that.
let charTyped=0;addEventListener('input',()=>{charTyped=Date.now()},true)
const charGlides=who=>charPref(who,'figure')==='Full'&&!calm()&&prefs.power!=='Battery saver'&&Date.now()-charTyped>1000
const charWord=v=>CHARS.shown[v]||v   // some choices are stored with older words

// His tones are made here from sine waves; there are no recordings. Nothing sounds unless the owner chose them.
function charBell(who,mood,quietly){
 let way=CHARS.talk[charPref(who,'talk')],notes=CHARS.moods[mood]?.bells||[];if(!way.bells||!notes.length)return false
 try{
  let a=charNow.sound||(charNow.sound=new AudioContext()),v=parseInt(charPref(who,'bellvolume'))/100*(quietly?.5:1);a.resume()
  notes.forEach((hz,i)=>{for(let [times,loud,long] of [[1,.22,1.1],[2.01,.08,.6],[2.99,.04,.35]]){let o=a.createOscillator(),g=a.createGain(),t=a.currentTime+.03+i*.17;o.frequency.value=hz*times;g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(Math.max(.0002,loud*v),t+.012);g.gain.exponentialRampToValueAtTime(.0001,t+long);o.connect(g).connect(a.destination);o.start(t);o.stop(t+long+.05)}});charSoundRests()
  return true
 }catch{return false}
}
// What he is doing now. The app's own state comes first, then the mood of the last message, then resting.
function charMood(at=Date.now()){
 if(talk.on)return {hearing:'listening',listening:'listening',mute:'confused',speaking:'speaking',thinking:'thinking',writing:'processing'}[talk.state]||'waiting'
 if(charNow.speaking)return 'speaking'
 if(busy)return stream&&stream.textContent!=='Working…'?'processing':'thinking'
 let rest=(at-charNow.at)/1000
 return rest>900?'sleepy':rest>240?'idle':rest>60&&charNow.mood!=='error'?'waiting':charNow.mood
}
// What he picked up in one chat, a mood or a way of answering, stays with that chat: in another he starts calm.
function charRoom(){if(charNow.room!==current){if(charNow.room!==undefined){charNow.mood='idle';charNow.mode='';charNow.at=Date.now()}charNow.room=current}}
function charShow(){
 charRoom();aliveCheck();let bar=$('charbar'),chip=$('charChip');if(!bar||!CHARS)return
 let who=charOf(current);chip.hidden=!who;bar.hidden=!who||charPref(who,'place')==='Hidden'||!rows.length
 if(!who)return
 let c=CHARS.list[who],mood=charMood(),m=CHARS.moods[mood],mode=charPref(who,'mode'),shown=mode==='Automatic'&&charNow.mode?'Automatic: '+charWord(charNow.mode):charWord(mode)
 chip.querySelector('span').textContent=c.name;chip.title=c.full+', answers in this chat. Behaviour: '+shown+'. Click to change it.';chip.setAttribute('aria-label',chip.title)
 if(bar.hidden)return
 let key=[who,mood,shown,charPref(who,'size'),charPref(who,'place'),charPref(who,'figure'),busy].join();if(bar.dataset.key===key)return
 let px={Small:36,Medium:52,Large:84}[charPref(who,'size')],face=bar.querySelector(':scope>.charface'),how=charPref(who,'figure'),same=face&&how!=='Hidden'&&bar.dataset.who===who&&+face.dataset.px===(how==='Small'?36:px)&&(face.dataset.kind==='full'||face.dataset.kind===(charAsleep(mood)?'folded':'small'))
 bar.dataset.key=key;bar.dataset.who=who;for(let n of [...bar.children])if(!same||n!==face)n.remove();bar.classList.toggle('right',charPref(who,'place')==='Right')
 if(same)charPose(face,who,mood,charAsleep(mood)||!charGlides(who)?'':face.dataset.pose==='asleep'?'unfolds':'glides');else charFace(bar,who,mood,px)
 let t=el(bar,'div','','charsays');el(t,'b',c.name);let state=el(t,'small');if(m.symbol)icon(state,m.symbol);el(state,'span',m.says+' · '+shown)
 let ideas=el(bar,'div','','charideas');if(!busy&&!talk.on)for(let s of m.ideas)btn(ideas,null,s,()=>fill(s))
 if(m.symbol)icons()
}
// No timer runs for him. Whether he rests is worked out when the window comes back to the front, or when something changes.
addEventListener('focus',charShow);document.addEventListener('visibilitychange',()=>{if(!document.hidden)charShow()})
function charReceive(v){
 if(v.speaking!==undefined)charNow.speaking=!!v.speaking
 if(v.small!==undefined)charNow.small=v.small
 charRoom()
 if(v.mood&&(v.room===undefined||v.room===current)){charNow.mood=v.mood;charNow.at=Date.now();if(v.mode)charNow.mode=v.mode}
 if(v.ready){
  let who=charOf(v.room),tell=who&&charPref(who,'notices'),away=!document.hasFocus()
  if(who&&(tell==='Always'||tell==='When another window is in front'&&away))charBell(who,v.mood==='error'?'error':'done')
  else if(who&&v.room===current&&!away)charBell(who,v.mood,true)
 }
 charShow()
}
function charNew(who){modal.close();newChat('',false,null,who)}
const charSmall=()=>{post('companionWindow',{small:!charNow.small});if(!charNow.small!==focus)focusMode()}
const charSet=(id,who)=>post('character',{id,character:who})
function charMenu(e,who){
 let tick=(k,v)=>[charPref(who,k)===v?'check':k==='mode'?CHARS.modes[v]?.icon||'wand-sparkles':'minus',charWord(v),()=>setPref(who+'.'+k,v),false,charPref(who,k)===v]
 menu(e,[...CHARS.choices.mode.of.map(v=>tick('mode',v)),'-',['message-circle','How he communicates…',()=>charOpen(who)],['picture-in-picture-2',charNow.small?'Back to the usual window':'Small window on top',charSmall],['user-round-x','Answer without '+CHARS.list[who].name+' here',free(()=>charSet(current,''))],['settings-2',CHARS.list[who].name+'’s settings…',()=>charOpen(who)]])
}
// An empty chat with him: his portrait, a greeting and things to start with.
function charEmpty(a,who){
 let c=CHARS.list[who];let b=charFace(a,who,'happy',{Small:96,Medium:132,Large:176}[charPref(who,'size')]);if(!aliveIn(b,who))charArrive(b,who,'happy')
 el(a,'h1',c.name);el(a,'p',charPref(who,'talk')==='Professional'?'How can I help?':c.greetings[current%c.greetings.length])
 let box=el(a,'div','','examples');for(let [n,l,v] of c.examples)btn(box,n,l,()=>fill(v))
}

// The start page of an ordinary chat shows him too, but only while he is switched on and not hidden. He does not answer there; that is a choice for each chat.
function charStart(a,still){
 let who=charAll().find(w=>charPref(w,'place')!=='Hidden');if(!who)return false
 let b=charFace(a,who,'idle',{Small:72,Medium:104,Large:140}[charPref(who,'size')]);if(!b)return false;if(!still&&!aliveIn(b,who))charArrive(b,who,'idle');b.removeAttribute('role');b.removeAttribute('aria-label');b.setAttribute('aria-hidden','true');return true
}

// While the first question waits for its model he waits with it, below the line that says how far the download is (firstrun.js, waitDraw). He stands still
// and says nothing: a waiting question has not been read by anything yet, and it can be about a life in danger.
function charWaits(a){if(!rows.length&&!caseOf(current)){let b=el(a,'div','','charwait');if(!charStart(b,true))b.remove()}}

let charPage=''
SETTINGS_INDEX.Characters+=' '+Object.values(CHARS.list).map(c=>c.name.toLowerCase()).join(' ')   // his name finds his settings
function charOpen(who=''){charPage=who;settings('Characters')}
PAGES.Characters=()=>{
 if(charPage&&CHARS.list[charPage])return charSettings(charPage)
 el(pane,'p','Choose who answers. A character changes the tone, never what the app may do or what it asks you first. You can change it for each chat.','muted')
 let grid=el(pane,'div','','charcards'),first=Object.keys(CHARS.list).find(w=>charPref(w,'on')==='On'&&charPref(w,'default')==='On')
 let d=el(grid,'section','','charcard'),pic=logo.cloneNode();pic.removeAttribute('id');pic.alt='';d.append(pic);el(d,'b','DENBOX');el(d,'small','The usual assistant: neutral and to the point.')
 let r=el(d,'div','','row');btn(r,'message-square-plus','New chat',()=>{modal.close();newChat('',false,null,'')},'New chat with the usual assistant')
 let use=btn(r,first?'circle':'circle-check',first?'Use for new chats':'Used for new chats',()=>{if(first)setPref(first+'.default','Off');settings('Characters')});use.setAttribute('aria-pressed',!first)
 for(let [w,c] of Object.entries(CHARS.list)){
  let on=charPref(w,'on')==='On',k=el(grid,'section','','charcard');charFace(k,w,on?'happy':'sleepy',88,'Still');el(k,'b',c.name);el(k,'small',c.tagline);let r=el(k,'div','','row')
  if(on){btn(r,'message-square-plus','New chat',()=>charNew(w),'New chat with '+c.name);let u=btn(r,first===w?'circle-check':'circle',first===w?'Used for new chats':'Use for new chats',()=>{setPref(w+'.default',first===w?'Off':'On');settings('Characters')});u.setAttribute('aria-pressed',first===w)}
  else btn(r,'power','Switch on',()=>{setPref(w+'.on','On');draw();settings('Characters')},'Switch '+c.name+' on')
  btn(r,'settings-2','Profile and settings',()=>charOpen(w),c.name+': profile and settings')
 }
 el(pane,'p','Helpers with your own instructions are under Assistants.','muted');btn(pane,'bot','Open Assistants',()=>settings('Assistants'));icons()
}
function charVoices(){
 let a=$('charvoice');if(!a)return;a.replaceChildren();el(a,'option','Same as in Voice').value='';for(let [n,l] of [...talk.voices].sort((x,y)=>x[1].localeCompare(y[1])||x[0].localeCompare(y[0])))el(a,'option',n+' · '+l.replace('_','-')).value=n;a.value=prefs[a.dataset.who+'.voice']||''
}
function charSettings(who){
 let c=CHARS.list[who],again=()=>settings('Characters'),pick=(...names)=>{for(let k of names){let o=CHARS.choices[k],id='char-'+k;el(pane,'label',o.label).htmlFor=id;let a=el(pane,'select');a.id=id;for(let v of o.of)el(a,'option',charWord(v)).value=v;a.value=charPref(who,k);a.onchange=()=>{setPref(who+'.'+k,a.value);if(['on','size','place','figure','alive','chatter'].includes(k))draw();if(['on','talk','mode','default','figure','alive'].includes(k))again()}
  let says=k==='talk'?CHARS.talk[a.value].says:k==='mode'?(CHARS.modes[a.value]?.says||'He picks a behaviour from the words of each message. The bar above the message box shows which.'):k==='figure'?CHARS.figure[a.value]:k==='alive'?CHARS.alive[a.value]:k==='chatter'?'Short fixed sentences on the start page and in an empty chat with him, when nothing happens there. No model writes them, and nothing about you is kept for them.':'';if(says)el(pane,'small',says,'muted')}}
 btn(pane,'arrow-left','All characters',()=>charOpen(''))
 let card=el(pane,'section','','charprofile');let face=charFace(card,who,'happy',128,'Still'),t=el(card,'div');el(t,'h3',c.full);el(t,'small',c.kind+' · made for DENBOX AI');el(t,'p',c.story)
 let facts=el(t,'dl');for(let [k,v] of c.facts){el(facts,'dt',k);el(facts,'dd',v)}el(t,'small','His story is fiction. He is an AI, and he can do only what this app can do.','muted')
 let fold=btn(t,'box','Fold him up',()=>{let shut=face.dataset.pose!=='asleep';charPose(face,who,shut?'sleepy':'happy',calm()||prefs.power==='Battery saver'?'':'unfolds');fold.title=shut?'Unfold him':'Fold him up';fold.lastChild.textContent=fold.title;fold.setAttribute('aria-label',fold.title)})
 pick('on','default')
 if(charPref(who,'on')==='On'){
  el(pane,'h3','Character');pick('mode','personality','humor','energy','formality','length','language')
  el(pane,'label','What he calls you').htmlFor='charcall';let n=el(pane,'input');n.id='charcall';n.maxLength=CHARS.free.callme;n.value=charPref(who,'callme');n.placeholder='Your name or nickname, if you like';n.onchange=()=>setPref(who+'.callme',n.value.trim())
  el(pane,'h3','Talking');pick('talk')
  let way=CHARS.talk[charPref(who,'talk')]
  if(way.voice){el(pane,'label','His voice').htmlFor='charvoice';let a=el(pane,'select');a.id='charvoice';a.dataset.who=who;charVoices();a.onchange=()=>setPref(who+'.voice',a.value);pick('voicevolume');btn(pane,'play','Hear a sample',()=>post('voice',{text:c.greetings[0],who}));el(pane,'small','These are the voices of your Mac. Some of them ignore the volume.','muted');post('talk',{op:'voices'})}
  if(way.bells){pick('bellvolume','notices');btn(pane,'bell','Play his tones',()=>charBell(who,'proud')||message('No sound could be played'))}
  el(pane,'h3','Look');pick('figure');if(charPref(who,'figure')==='Full'&&who==='mascot')pick('alive',...charPref(who,'alive')==='Still'?[]:['chatter','sounds']);if(['Full','Still'].includes(charPref(who,'figure')))pick('size');pick('place');btn(pane,'palette','Use his colours for the app',()=>{setPref('accent','');setPref('theme',LOOKS[0]);message('The app wears his colours now')})
  el(pane,'h3','Window');pick('top','menubar');btn(pane,'picture-in-picture-2',charNow.small?'Back to the usual window':'Small window on top',()=>{modal.close();charSmall()})
  el(pane,'h3','Memory and privacy');pick('memory')
  el(pane,'small','He knows only this chat and the notes you wrote yourself under Memory. Nothing is added without you. This app has no account and does not sync. With a cloud model, or a program on another computer, his tone and what he calls you go along with your question; you see the text before it is sent. Otherwise his settings stay on this Mac. He never listens unless you start voice chat.','muted')
  btn(pane,'notebook-pen','Open Memory',()=>settings('Memory'))
 }
 btn(pane,'rotate-ccw','Reset '+c.name+' to defaults',()=>confirmBox('Reset '+c.name+'?','All his settings go back to the usual ones. Your chats and notes stay.','Reset',()=>{for(let k of Object.keys(prefs))if(k.startsWith(who+'.'))delete prefs[k];for(let k of [...chosen.keys()])if(k.startsWith(who+'.'))chosen.delete(k);post('characterReset',{character:who});applyPrefs();setTimeout(again,150)}));icons()
}
