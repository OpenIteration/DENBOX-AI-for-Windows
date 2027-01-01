// The first start: one button that gets a model, the line above the message box that leads to the first answer, and "More choices".
// What is suggested, and why, comes from firstrun.py. Opening the app or typing asks nobody and downloads nothing. A press of the button does, and so does a
// message that no model can answer: the line above the message box says so before it is sent (autoSay).
let firstKey=null,firstReady=null,firstLook='',firstPick=false,firstStop=null   // firstStop: Cancel was pressed for this one, and it has not stopped yet; '…' while huggingface.co is asked
const firstNow=()=>{let f=hubState?.first;return f?{...f,...hubProgress[f.key]}:null}
const sentence=s=>s.trim().replace(/^[a-z](?=[a-z]* )/,c=>c.toUpperCase()).replace(/[^.!?]$/,'$&.')
// The way from one press to the first answer, in words for everybody. Paused, failed and interrupted keep what was written and offer the way on.
function setupLook(v){
 let here=v.installed||v.imported,why=sentence((v.message||v.error||'').replace(/^\w+Error: /,'')),far=v.total>0&&Number.isFinite(v.done)?Math.floor(100*v.done/v.total)+'% of '+gb(v.total):'',then=waits?' Your question is answered as soon as it is ready.':' You can write your question now.'
 if(v.state==='CANCELED'||firstStop===v.key&&(v.state==='DOWNLOADING'||v.state==='VERIFYING'))return{id:'stop',icon:'loader',text:'Canceling the download. As soon as it has stopped, you can begin again here.'}
 if(v.state==='BUSY')return{id:'fail',icon:'pause',text:'The AI model is not here yet. Another download is running: wait for it, then press Go on.',go:['resume','Go on']}
 if(v.state==='DOWNLOADING'&&v.lost)return{id:'lost',icon:'wifi-off',text:(v.lost===true?'No connection at the moment. The download goes on by itself as soon as there is one.':v.lost+' The download goes on by itself as soon as that works.')+(far?' '+far+' is here.':''),bar:v,pause:true}
 if(v.state==='DOWNLOADING')return{id:'load',icon:'download',text:'Downloading your AI model'+(far?': '+far:'')+(v.eta?', about '+(v.eta<90?'a minute':Math.ceil(v.eta/60)+' minutes')+' left.':'.')+then,bar:v,pause:true}
 if(v.state==='VERIFYING')return{id:'check',icon:'loader',text:'Checking that the download is complete and unchanged.'+then}
 if(v.state==='INSTALLED'&&(v.tight||v.error&&!hubProgress[v.key])){let o=hubState.easy;return{id:'tight',icon:'pause',text:'Your AI model is on this Mac, but there is not enough room to start it. '+why.replace(/ (Close other apps|Choose a smaller|Free some space).*$/,'').replace(/^\S+ needs/,'It needs')+(/disk space/.test(why)?' Free some space':' Close other apps')+(v.goes?', and it goes on by itself.':' and press Try again.')+(o&&!o.short?' Or take a smaller model.':''),go:['check','Try again'],easy:o&&!o.short?o:null}}
 if(v.state==='LOADING'||v.state==='SMOKE TEST'||v.state==='READY'||v.state==='INSTALLED'&&hubProgress[v.key])return{id:'test',icon:'loader',text:'Almost ready: the model is trying a test answer on this Mac.'+then}
 if(v.state==='PAUSED'&&v.dear)return{id:'dear',icon:'pause',text:v.dear+' The download waits'+(far?' at '+far:'')+' and goes on by itself on another network.',go:['resume','Go on anyway']}
 if((v.state==='PAUSED'||v.state==='INSTALLED')&&v.goes&&!hubProgress[v.key])return{id:'soon',icon:'loader',text:'Getting your AI model ready goes on in a moment.'+then}
 if(v.state==='INSTALLED')return{id:'cut',icon:'pause',text:'The AI model is on this Mac. Its test answer was interrupted.',go:['check','Go on']}
 if(v.state==='PAUSED')return{id:'pause',icon:'pause',text:'The download is paused'+(far?' at '+far:'')+'. What was received is kept.',go:['resume','Go on']}
 if(v.state==='FAILED'&&here){let o=hubState.easy;return{id:'bad',icon:'triangle-alert',text:'This AI model did not pass its test on this Mac. '+why+(o&&!o.short?' A smaller one may work here.':' Close other apps and try again.'),go:['check','Try again'],easy:o&&!o.short?o:null}}
 // models.py names the buttons of Preferences, Models. Here others stand below the text.
 if(v.state==='FAILED'&&/ Discard it and download the model again\.$/.test(why))return{id:'fail',icon:'triangle-alert',text:'The AI model is not here yet. '+why.replace(/ Discard it and .*$/,' What was received is of no use any more.'),go:['anew','Discard and begin again']}
 if(v.state==='FAILED')return{id:'fail',icon:'triangle-alert',text:'The AI model is not here yet. '+why.replace(/, then resume\.$/,', then press Go on.'),go:['resume','Go on']}
 return null
}
// The same in a few words, for the line below the message box and for the chip in it. Null when nothing is on its way.
function setupWords(){
 if(hubState?.auto?.lost&&waits)return['Getting your AI model, waiting for the internet','Model waits']
 if(hubState?.auto?.busy)return['Getting your AI model','Getting ready']
 let v=hubState?.active?null:firstNow(),s=v&&setupLook(v),p=v?.total>0&&Number.isFinite(v.done)?Math.floor(100*v.done/v.total)+'%':'';if(!s)return null
 return{load:['Getting your AI model'+(p?', '+p:''),p?'Model '+p:'Getting ready'],lost:['Getting your AI model, waiting for the internet','Model waits'],soon:['Getting your AI model','Getting ready'],check:['Almost ready, checking the download','Almost ready'],test:['Almost ready, trying a test answer','Almost ready'],tight:['Your AI model waits for free '+(/disk space/.test(v.error||v.message||'')?'disk space':'memory'),'Model waits'],dear:['Your AI model waits for another network','Model waits'],stop:['Canceling the download','Canceling'],pause:['Your AI model is paused'+(p?' at '+p:''),'Paused']}[s.id]||['Your AI model is not ready yet','Not ready']
}
// To the button that goes on, wherever it stands now: on the start page or above the message box.
function easyShow(){
 let s=easyNow();if(s&&['use','coming'].includes(s.id))return settings('Model')
 let b=document.querySelector('.easyget:enabled')||$('easypage')?.querySelector('button')||setupLine.querySelector('.primary:enabled,button');if(!b)return settings('Model')
 b.scrollIntoView({block:'nearest'});b.focus()
}
// What a message does while no model can answer, said before it is sent (refrain() in studio.py gives the word). It always names model, size and place.
// A temporary chat keeps no question (studio.py), and a task in Mac apps or on the web starts no download (agent.js). A task that DENBOX does alone does (work.js).
const tempChat=()=>!!all.find(r=>r[0]===current)?.[7],noStart=()=>waits?'':['Browse','Computer'].includes(agentFor)?'A task like this does not start a download: only the button does.':tempChat()&&!agentFor?'A message in a temporary chat does not wait for an AI model and does not start a download: only the button does.':''
// The same while the storage is short. The question waits, and the download begins by itself once there is room (autostart() in studio.py), so that is said before.
function roomSay(o,a){
 if(!o.soon||a.why!=='room'||a.error||!waits&&(agentFor||tempChat()))return''
 let what=o.say+', '+gb(o.about)+(o.larger?', or '+o.larger.say+', '+gb(o.larger.about)+', if there is room for it':'')
 if(!waits&&innerHeight<=420)return'A message waits here. With enough free space, '+what+', is downloaded from Hugging Face by itself.'
 return(waits?'':'A message you send now waits here. ')+'As soon as there is enough free space'+(hubState.dear?' and another network':'')+', DENBOX downloads '+what+', from Hugging Face by itself. Then your question is answered.'
}
function autoSay(){
 let o=hubState.easy,a=hubState.auto||{},what=o&&o.say+', '+gb(o.about);if(!o)return'';if(firstStop==='…')return'Canceling. Then you can begin again here.'
 if(a.lost&&waits)return(a.lost===true?'No internet at the moment.':a.lost)+' '+what+', is downloaded from Hugging Face by itself as soon as '+(a.lost===true?'there is a connection':'that works')+'. Then your question is answered.'
 if(a.busy)return'Asking huggingface.co for '+what+'.'   // after the line above: without a connection it is tried again and again, and the line stays
 if(o.short)return roomSay(o,a)
 if(noStart()&&['','dear'].includes(a.why||''))return(a.why?hubState.dear+' ':'')+noStart()
 return{'':!waits&&innerHeight<=420?'Sending a message downloads '+what+', from Hugging Face.':(waits?'Your question starts':'Sending a message starts')+' the download of '+what+', from Hugging Face. It is free. Then DENBOX answers.',
  off:'You canceled the download. Nothing is downloaded by itself any more, also not for your next questions: only the button starts it.',
  dear:hubState.dear+' So a message does not start the download of '+what+', by itself: press the button, or wait for another network.',
  flight:'Flight mode is on, so a message does not start a download. Turn it off and press the button when you want one.',stopped:'“Models from Hugging Face” is switched off in Preferences, Privacy, so a message does not start a download.',flown:'Going online was switched off, so nothing was downloaded. Only the button starts it now.',
  engine:waits?'Your question waits here. Press the button to get this model, or choose another one under More choices.':'A message does not start a download: only the button does.',
  safe:'Safe mode: a message does not start a download.',away:(hubState.trouble?'So':'You had chosen a model that is not there now, so')+' a message does not start a download: only the button does.',deleted:'DENBOX AI has no AI model now, because you deleted it or removed it from the list. A folder of your own that you removed from the list is still on this Mac: add it again in Preferences, Models. A message does not bring one back by itself: only the button starts a download.',
  larger:'The download is '+gb(o.about)+', more than expected. So it waits for your press.',error:'The download could not start: '+sentence(a.error||''),room:o.doubt||o.careful||''}[a.why||'']||''
}
// No model can answer here: one sentence and one button. The model is picked by firstrun.py from the memory and the disk of this Mac.
let easySaid='',easySkip=[],easyBig=null,easyAsks=false   // easyBig: the button names the real size, because it is more than was expected
function easyNow(){
 if(!hubState||hubState.active||hubState.first||busy)return null
 let r=routeNow();if(r?.key&&!r.why)return null   // a model chosen for this project or message answers
 let why=hubState.trouble?hubState.trouble.replace(/ Open Preferences, Models and choose a model\.$/,''):'',have=hubState.installed.find(m=>m.state==='READY'&&m.runtime!=='omlx')||hubState.installed.find(m=>m.state==='READY'),raw=hubState.installed.find(m=>m.state==='INSTALLED'),o=hubState.easy
 if(have)return{id:'use',text:sentence(why||'No AI model is chosen')+' '+modelName(have)+' is ready on this Mac.',use:have}
 if(raw)return{id:'use',text:(why?sentence(why)+' ':'')+modelName(raw)+' is on this Mac and was not tried yet.',test:raw}
 if(hubState.downloads.length)return{id:'coming',text:'An AI model is being downloaded. Choose it in Preferences, Models when it is ready.'}
 let ask='To chat, DENBOX needs an AI model on this Mac. It is free, and works without internet afterwards.'
 if(!o)return{id:'none',text:[why,easySaid||hubState.auto?.error||'None of the suggested models works on this Mac.'].filter(Boolean).join(' ')}
 if(o.short)return{id:'full',text:[why,ask,o.doubt].filter(Boolean).join(' '),line:[why,o.doubt].filter(Boolean).join(' '),auto:autoSay()}
 return{id:'need',text:[why,easySaid,ask].filter(Boolean).join(' '),get:o,auto:autoSay(),lost:!!hubState.auto?.lost&&!!waits}
}
async function easyGo(o,about=o.about,more={}){   // more: {task:true} when nobody pressed the button but sent a task (work.js): it then waits for another network over a phone
 if(easyAsks)return;easyAsks=true;setPref('setup.done','1');setupBar()
 try{let r=await hubAsk('download',{repo:o.repo,about,first:true,skip:easySkip,...more})
  if(r.larger){easyBig={repo:o.repo,size:r.larger};easySaid='The download is '+gb(r.larger)+', more than the '+gb(about)+' expected. Nothing was downloaded yet.'}
  else if(r.refused){easySkip.push(o.repo);easySaid=(r.gone?'':o.say+' cannot be used on this Mac. ')+sentence(r.refused)+(r.easy?' This is the next smaller one.':'');hubState.easy=r.easy}
  else{easySaid='';easyBig=null;hubProgress[r.key]={key:r.key,state:'DOWNLOADING',done:0,total:r.size};await hubRefresh()}
 }catch(e){easySaid=sentence(e.message)+' Nothing was downloaded.'}
 easyAsks=false;setupBar();q.focus()
}
// The files changed on the site: what was received is thrown away, and the same model is asked for again as it is now. One press for both.
async function easyAnew(v){
 try{await hubAsk('discard',{key:v.key});delete hubProgress[v.key];await hubRefresh()}catch(e){return message(e.message)}
 await easyGo({repo:v.repo,say:hubState.short?.[(v.repo||'').split('/').pop()]||modelName(v),about:v.size})
}
// The button with its size, and the quiet way to everything else. The same on the start page and above the message box.
function easyButtons(r,o,first=true){
 let size=easyBig?.repo===o.repo?easyBig.size:o.about,b=btn(r,easyAsks?'loader':'download',easyAsks?'Asking huggingface.co…':(first?'Download and start chatting':'Download the smaller one')+', '+gb(size),()=>easyGo(o,size));b.className='primary easyget';b.disabled=easyAsks;return b
}
const easySource=o=>o.say+' comes from huggingface.co (licence: '+o.licence+'). That site sees your internet address, not what you write.'+(o.because&&!o.smaller?' It was '+o.because+'.':'')
function easyPage(){
 let s=easyNow(),old=$('easypage'),show=s&&s.id!=='coming'&&!rows.length&&!waits&&!caseOf(current)
 if(!show){if(old){old.removeAttribute('id');if(!rows.length&&!waits)draw()}return false}
 let page=old||thread.querySelector('.empty');if(!page)return false
 let temp=tempChat(),look=JSON.stringify([s.id,s.text,s.get,s.use,s.test,easyAsks,temp]);page.id='easypage';if(page.dataset.look===look)return true
 let had=page.contains(document.activeElement);page.dataset.look=look;page.replaceChildren();if(!charStart(page)){page.append(logo.cloneNode());page.firstChild.removeAttribute('id')}
 if(temp){el(page,'h1',TEMP_CHAT[0]);el(page,'p',TEMP_CHAT[1])}else el(page,'h1',hubState.bare&&all.length<2?'Welcome to DENBOX AI':'An AI model is needed');el(page,'p',s.text);easyActs(el(page,'div','','easyacts'),s)
 if(s.get)el(page,'small',easySource(s.get),'muted');icons();chat.scrollTop=0;if(had)(page.querySelector('.primary:enabled')||q).focus();return true
}
function easyActs(r,s){
 if(s.get&&!s.lost)easyButtons(r,s.get)   // without internet a press would change nothing
 if(s.use)btn(r,'check','Use it',async()=>{try{await hubAsk('use',{key:s.use.key});await hubRefresh()}catch(e){message(e.message)}q.focus()}).className='primary'
 if(s.test)btn(r,'check','Test and use it',()=>hubAsk('check',{key:s.test.key,first:true}).catch(e=>message(e.message)).then(()=>hubRefresh())).className='primary'
 if(s.id==='full')btn(r,'refresh-cw','Check the disk again',()=>hubRefresh()).className='primary'
 btn(r,'',s.id==='coming'?'Open Preferences, Models':'More choices',()=>s.id==='coming'||s.use||s.test?settings('Model'):getStarted()).className='quiet'
}
// The line stands above the message box; once a question waits in the open chat, it stands under that question. denboDoes: a place for the character to join in.
const setupLine=$('setupBar'),setupHome=setupLine.nextElementSibling
function setupPlace(){
 let to=$('waitbox'),f=document.activeElement,had=setupLine.contains(f);if(to?to===setupLine.parentElement:setupLine.nextElementSibling===setupHome)return
 to?to.append(setupLine):setupHome.before(setupLine);if(had)f.focus()
}
function setupDoes(s){window.denboDoes?.(s?.bar?'progress':s?.id==='ready'?'done':s&&(waits||!['need','before'].includes(s.id))?'waiting':'',s?.bar?.total>0?s.bar.done/s.bar.total:null)}
function setupBar(){
 setupPlace();let b=setupLine,v=firstNow(),here=routeNow(),end=followLatest||chat.scrollHeight-chat.clientHeight-chat.scrollTop<4;if(!b)return
 // Once another model answers, a first download that stopped or failed has nothing left to say above the message box; one that goes on still does.
 if(hubState?.active&&!['DOWNLOADING','VERIFYING','LOADING','SMOKE TEST'].includes(v?.state))v=null
 waitPaint();let page=easyPage()
 if(firstStop!=='…'&&!(v&&['DOWNLOADING','VERIFYING','CANCELED'].includes(v.state)))firstStop=null
 if(v)firstKey=v.key
 else if(firstKey){if(hubProgress[firstKey]?.state==='CANCELED')delete hubProgress[firstKey];if(hubState?.active?.key===firstKey&&!waits&&!busy)firstReady=modelName(hubState.active);firstKey=null}
 let need=easyNow(),s=v?setupLook(v):firstReady?{id:'ready',icon:'circle-check',text:'Ready. The AI model passed its test answer on this Mac and works without internet. '+(here&&here.source!=='app'?'In this chat '+here.name+' answers, '+here.about+'.':q.value.trim()?'Your question is in the message box: press Send.':'Write your first question.')}:need&&!page?{...need,text:need.auto?[need.line||need.text.split(/ ?To chat, /)[0],need.auto].filter(Boolean).join(' '):need.text,icon:need.lost?'wifi-off':'cpu'}:need?.auto&&!easyAsks?{id:'before',icon:'info',text:need.auto}:null
 setupDoes(s)
 modelLine();b.hidden=!s;if(!s){b.replaceChildren();firstLook='';return}
 let asks=!!need&&!need.lost&&!!hubState?.auto?.busy   // huggingface.co is being asked: nothing to press but Cancel
 let look=[s.id,v?.key,v?.because,s.easy?.repo,s.get?.repo,s.get?.about,s.use?.key,s.test?.key,s.lost,asks,easyAsks,easyBig?.size,firstStop].join();if(look!==firstLook){   // drawn anew only when something else is shown, so that a focused button stays
  let had=b.contains(document.activeElement);firstLook=look;b.replaceChildren();b.dataset.step=s.id;icon(b,s.icon);let t=el(b,'div');el(t,'span');if(s.bar)el(t,'progress').setAttribute('aria-label','Download progress')
  if(s.get||s.easy)el(t,'small',easySource(s.get||s.easy),'muted');else if(v?.because&&(s.bar||s.pause||['check','test','soon','pause','dear'].includes(s.id)))el(t,'small',(hubState.short?.[(v.repo||'').split('/').pop()]||modelName(v))+', '+gb(v.size)+', '+v.because+'.','muted')
  let r=el(b,'div','','row'),run=(op,first)=>{hubProgress[v.key]={key:v.key,state:first,done:0,total:0};setupBar();hubAsk(op,{key:v.key}).catch(e=>{hubProgress[v.key]={key:v.key,state:'FAILED',message:e.message}}).then(()=>hubRefresh())}
  if(need&&s.id!=='before')asks?0:easyActs(r,s)
  if((s.lost||asks&&waits)&&!firstStop)btn(r,'x','Cancel',()=>{firstStop='…';setupBar();hubAsk('autooff').then(()=>hubRefresh()).catch(e=>message(e.message)).then(()=>{firstStop=null;setupBar()})})
  if(s.easy)easyButtons(r,s.easy,false)
  if(s.go)btn(r,'refresh-cw',s.go[1],()=>s.go[0]==='anew'?easyAnew(v):run(s.go[0],s.go[0]==='check'?'LOADING':'DOWNLOADING')).className=s.easy?'':'primary'
  if(s.pause){btn(r,'pause','Pause',()=>hubAsk('pause',{key:v.key}));btn(r,'x','Cancel',()=>{firstStop=v.key;setupBar();hubAsk('cancel',{key:v.key}).then(l=>l.first||hubRefresh()).catch(e=>{firstStop=null;setupBar();message(e.message)})})}
  if(['pause','dear','tight','bad','fail','cut'].includes(s.id))btn(r,'','More choices',()=>getStarted()).className='quiet'
  if(s.id==='ready')btn(r,'x','',()=>{firstReady=null;setupBar();q.focus()},'Close')
  icons();announceText(s.text);if(!modal.open&&(had||s.id==='ready'))(r.querySelector('.primary:enabled')||q).focus()
 }
 b.querySelector('span').textContent=s.text;if(s.bar)updateTransferBar(b.querySelector('progress'),s.bar)
 if(end&&!page)chat.scrollTo({top:chat.scrollHeight,behavior:'instant'})   // the line takes room from the chat: its end stays in view
}
go.addEventListener('click',()=>{if(firstReady&&!q.value){firstReady=null;setupBar()}})   // the first question is on its way
// A question that was sent before a model could answer stands in its chat (store.py, waits). It is asked once, by itself, when there is a model on this Mac.
const waitText=()=>waits.why?'Not answered yet. '+waits.why:waits.lost||hubState?.trouble&&!hubState.active?'Not answered yet. '+(waits.lost||hubState.trouble):hubState?.active?'Will be answered in a moment.':firstNow()&&setupLook(firstNow())?.id!=='stop'?setupLook(firstNow())?.go?'Waits: the AI model is not ready yet. The line below says why, and how to go on.':'Will be answered as soon as the model is ready.':'Will be answered as soon as there is an AI model. The line below shows the way to one.'
function waitDraw(parent){
 let s=el(parent,'section','','waits');el(s,'div',waits.q||'Attached files','bubble');if(waits.urgent)el(s,'p',HELP_NOW,'waithelp').setAttribute('role','alert');let l=el(s,'div','','waitline');icon(l,'clock');el(l,'span').id='waittext';if(waits.files.length)el(l,'span','· '+waits.files.length+(waits.files.length===1?' file':' files'))
 let r=el(s,'div','','row');if(waits.why)btn(r,'arrow-up','Send now',()=>post('ask',{waited:1,room:current})).className='primary'
 btn(r,'pencil','Edit',()=>post('unwait',{room:current,edit:true}),'Edit the waiting question');btn(r,'undo-2','Take back',()=>post('unwait',{room:current}),'Take back the waiting question');el(s,'div').id='waitbox';waitPaint();if(!waits.urgent)window.charWaits?.(s)
}
function waitPaint(){let n=$('waittext');if(n&&waits){let t=waitText();if(n.textContent!==t){n.textContent=t;announceText('Your question: '+t)}}}
function waitBack(w){let put=()=>{q.value=[w.q,q.value.trim()].filter(Boolean).join('\n\n');q.oninput();q.focus();if(w.skill)pickSkill(w.skill)};w.edit||!w.q?put():message('Taken back','Put it into the message box',put)}
// Progress that comes in while "More choices" waits for a folder: the files are fine, the rest is shown above the message box.
function firstProgress(v){if(firstPick&&v.state==='LOADING'){firstPick=false;setPref('setup.done','1');if(modal.open)modal.close();hubRefresh()}else setupBar()}
// Something was asked that needs a model, and none can answer: the line above the message box offers one. With a cloud model or another program, its page.
function noModel(){hubState&&!hubState.active&&!hubState.installed.length?setupBar():settings('Model')}
function getStarted(){
 modalStart('More choices');firstPick=false
 el(modal,'p','DENBOX AI answers with an AI model that runs on this Mac. What do you want to use it for first?','muted')
 let mine=el(modal,'div','','firststart'),about=el(mine,'p','Looking at this Mac…','muted'),tabs=el(mine,'div','','purposes'),card=el(mine,'section','','linkcard perm'),own=el(mine,'section','','linkcard perm'),v=null,purpose='everyday',picked=null,tried=false
 tabs.setAttribute('role','group');tabs.setAttribute('aria-label','What for');card.setAttribute('aria-live','polite');card.id='firstcard'
 let open=()=>modal.open&&modal.contains(mine)
 const keys=e=>{   // Tab goes round the buttons of this dialog
  if(!modal.contains(mine)||e.key!=='Tab'||e.altKey||e.ctrlKey||e.metaKey)return
  let all=[...modal.querySelectorAll('button:enabled')].filter(b=>b.getClientRects().length),i=all.indexOf(document.activeElement);if(!all.length)return
  e.preventDefault();all[i<0?(e.shiftKey?all.length-1:0):(i+(e.shiftKey?-1:1)+all.length)%all.length].focus()}
 modal.addEventListener('keydown',keys);modal.addEventListener('close',()=>{modal.removeEventListener('keydown',keys);if(!modal.open&&modal.contains(mine))q.focus()},{once:true})
 const problem=(box,text)=>{let p=el(box,'p',text,'toolerror');p.setAttribute('role','alert');return p}
 const folder=box=>{let r=el(box,'div','','row'),b=btn(r,'folder-input','Choose a model folder…',async()=>{
   box.querySelector('.toolerror')?.remove();$('doctor')?.remove();firstPick=true;b.disabled=true;let s=el(box,'small','Checking the files on this Mac…')
   try{let r=await hubAsk('import',{first:true});if(!open())return hubRefresh();firstPick=false;if(r.doctor){doctorReport=r.doctor;drawDoctor(box,r.doctor,(op,args)=>hubAsk(op,args).then(x=>x?.notice&&message(x.notice)).catch(e=>message(e.message)));doctorShown()}}catch(e){firstPick=false;if(open())problem(box,e.message)}finally{b.disabled=false;s.remove()}});return b}
 const start=async(o,about,line)=>{
  let b=line.querySelector('button');tried=true;card.querySelector('.toolerror')?.remove();line.nextSibling.textContent=line.nextSibling.textContent.replace('Nothing has been asked or downloaded yet. ','');b.disabled=true;let s=el(card,'small','Asking huggingface.co for '+o.name+'…')
  try{let r=await hubAsk('download',{repo:o.repo,about,first:true})
   if(r.larger){if(!open())return;b.remove();problem(card,'The download is '+gb(r.larger)+', more than the '+gb(o.about)+' expected here. Nothing was downloaded yet.');btn(line,'download','Download '+gb(r.larger),()=>start(o,r.larger,line)).className='primary';icons();line.querySelector('button').focus();return}
   if(r.refused){let t=sentence(r.refused)+' Nothing was downloaded.';if(!open())return message(t);problem(card,t);b.disabled=false;b.focus();return}
   hubProgress[r.key]={key:r.key,state:'DOWNLOADING',done:0,total:r.size};setPref('setup.done','1');if(open())modal.close();await hubRefresh();q.focus()
  }catch(e){if(open()){problem(card,e.message+' Nothing was downloaded. You can also use a model folder from a disk, below.');b.disabled=false;b.focus()}else message(e.message)}finally{s.remove()}}
 const use=async m=>{   // a model that is here: chosen, or tested first and then chosen
  if(m.state!=='READY')hubAsk('check',{key:m.key,first:true}).catch(e=>message(e.message)).then(()=>hubRefresh())
  else try{await hubAsk('use',{key:m.key})}catch(e){return problem(card,e.message)}
  setPref('setup.done','1');modal.close();await hubRefresh();q.focus()}
 const draw=()=>{
  for(let b of tabs.children)b.setAttribute('aria-pressed',b.dataset.purpose===purpose)
  card.replaceChildren();own.replaceChildren();let p=v.purposes.find(p=>p.id===purpose)
  if(purpose==='own'){
   own.hidden=true;let ready=v.installed.filter(m=>m.state==='READY')
   for(let m of ready){let r=el(card,'div','','row');el(r,'b',modelName(m));btn(r,'check','Use this model',()=>use(m))}
   el(card,'b','Use a model that is on this Mac or on a disk');el(card,'small','A folder with an MLX model, or a GGUF file (Llama, Qwen, Gemma and others). The files are checked, then a test answer is tried. They stay where they are, and no internet is needed.');folder(card).className='primary'
   el(card,'small','Do you use Ollama or LM Studio? Connect it in Preferences, Models, and one of its models can answer.');btn(el(card,'div','','row'),'plug','Open Preferences, Models',()=>{setPref('setup.done','1');settings('Model')})
  }else{
   own.hidden=false;let o=picked||p.options[0],here=v.installed.find(m=>m.repo===o.repo&&!m.variant&&m.state!=='FAILED')
   el(card,'small',(o===p.options[0]?'Suggested for: ':'Your choice for: ')+p.label);el(card,'b',o.name);el(card,'span',o.why);el(card,'small',o.memory+(here?' It is on this Mac already.':' Download about '+gb(o.about)+(o.short?'.':'; '+gb(v.available)+' are free.')));el(card,'small',o.tested+' Licence: '+o.licence+'.')
   if(o.doubt)problem(card,o.doubt)
   let line=el(card,'div','','row')
   if(here)btn(line,'check',here.state==='READY'?'Use this model':'Test and use it',()=>use(here)).className='primary'
   else if(o.short)btn(line,'refresh-cw','Check the disk again',()=>load(true));else btn(line,'download','Download and set up',()=>start(o,o.about,line)).className='primary'
   el(card,'small',here?'Nothing is downloaded for this.':o.short?'Free some space, then press this button. It only looks at this Mac again: nothing is asked or downloaded.':(tried?'':'Nothing has been asked or downloaded yet. ')+'This button asks huggingface.co for this model, downloads it and tries a test answer on this Mac. After that it works without internet.')
   el(card,'b','Or');for(let x of p.options)if(x!==o){let r=el(card,'div','','firstother'),t=el(r,'div');el(t,'span',x.name+' · about '+gb(x.about));el(t,'small',x.why+(x.doubt?' '+x.doubt:''));btn(r,'','Choose this one',()=>{picked=x;draw();card.querySelector('button').focus()},'Choose '+x.name)}
   el(own,'b','No internet, or a model on a disk');el(own,'small','Copy a model folder from another Mac, for example on a USB disk, and choose it here. Nothing is downloaded.');folder(own)
  }
  icons()}
 const load=async again=>{
  try{let r=await hubAsk('firstrun');if(!open())return;v=r;hubState=r}catch(e){if(open())problem(card,e.message);return}
  about.textContent=[v.chip||'This Mac',v.memory+' GB memory',gb(Math.floor(v.available/1e8)*1e8)+' free storage'].join(' · ')
  if(!tabs.children.length)for(let p of v.purposes){let b=btn(tabs,'',p.label,()=>{purpose=p.id;picked=null;draw()});b.dataset.purpose=p.id}
  let old=picked&&v.purposes.find(p=>p.id===purpose).options.find(o=>o.repo===picked.repo);picked=old||null;draw();if(again)card.querySelector('button').focus();else if(!modal.contains(document.activeElement)||document.activeElement===modal||document.activeElement.dataset.first)tabs.querySelector('[aria-pressed=true]').focus()}
 let end=el(mine,'div','','row firstend')
 btn(end,'search','Browse AI models',()=>{hubOpen=true;setPref('setup.done','1');settings('Model')},'Browse AI models on huggingface.co')
 btn(end,'cloud','Set up cloud',()=>{setPref('setup.done','1');settings('Model')},'Use a cloud model, no download')
 btn(end,'circle-help','Help me choose',()=>helpOpen('no-model'))
 el(mine,'small','Browse asks huggingface.co. A cloud model gets your messages, each time only after your yes, and can cost money.','muted')
 command('x','Close',()=>{}).dataset.first=1;icons();modal.querySelector('[data-first]').focus();load()
}
